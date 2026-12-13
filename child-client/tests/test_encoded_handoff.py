"""D10b.3: Freigabe, Rückstau und atomare lokale Ausgabe ohne Hardware."""

from dataclasses import replace
from threading import Event, Thread

import pytest

from babycam.media.component_health import ComponentGeneration
from babycam.media.encoded_handoff import (
    AUDIO_CLOCK,
    MAX_AGE_NS,
    VIDEO_CLOCK,
    EncodedUnit,
    LocalEncodedHandoff,
)

START = 1_000_000_000
STEP = 40_000_000
GEN = ComponentGeneration(1, 1)
IDR = b"\x00\x00\x01\x67\x80\x00\x00\x01\x68\x80\x00\x00\x01\x65\x80"
P = b"\x00\x00\x01\x41\x80"


class Clock:
    now = START

    def __call__(self):
        return self.now


def gate(clock, lease=10_000_000_000, epoch=1):
    return LocalEncodedHandoff(
        epoch=epoch, video_generation=GEN, audio_generation=GEN, lease_ns=lease, clock=clock
    )


def video(sequence=0, *, idr=True, capture=None, data=None):
    if capture is None:
        capture = START + sequence * STEP + 10_000
    return EncodedUnit(
        sequence,
        sequence * STEP,
        STEP,
        capture,
        capture + 10_000,
        VIDEO_CLOCK,
        (IDR if idr else P) if data is None else data,
        idr,
        capture - 1_000,
        capture + 1_000,
    )


def audio(sequence=0):
    capture = START + sequence * 20_000_000 + 5_000_000
    return EncodedUnit(
        sequence, sequence * 20_000_000, 20_000_000, capture, capture + 10_000, AUDIO_CLOCK, b"x"
    )


def offer(handoff, clock, kind, unit):
    clock.now = max(clock.now, unit.received_ns)
    return handoff.offer(handoff.token(kind), unit, source_observed_ns=unit.received_ns)


def test_common_origin_preserves_different_capture_start():
    clock = Clock()
    handoff = gate(clock)
    assert offer(handoff, clock, "video", video())
    assert offer(handoff, clock, "audio", audio())
    receipts = [
        handoff.commit_local(handoff.claim(handoff.token(kind))) for kind in ("video", "audio")
    ]
    assert [r.session_pts_ns for r in receipts] == [10_000, 5_000_000]
    assert [r.codec_pts_ns for r in receipts] == [0, 0]
    assert all(not hasattr(r, "data") for r in receipts)
    assert handoff.report()["video"]["consumed"] == 1


def test_pregrant_and_wait_for_idr_without_caching_payload():
    clock = Clock()
    handoff = gate(clock)
    assert not offer(handoff, clock, "video", video(capture=START - 10_000))
    assert not offer(handoff, clock, "video", video(1, idr=False))
    assert handoff.claim(handoff.token("video")) is None
    assert offer(handoff, clock, "video", video(2))
    assert handoff.commit_local(handoff.claim(handoff.token("video"))).sequence == 2
    report = handoff.report()["video"]
    assert report["pregrant_discarded"] == report["skipped_until_idr"] == 1


def test_invalid_idr_closes_only_video():
    clock = Clock()
    handoff = gate(clock)
    assert not offer(handoff, clock, "video", video(data=b"\x00\x00\x01\x65\x80"))
    assert handoff.report()["video"]["fault"] == "handoff_unit_invalid"
    assert offer(handoff, clock, "audio", audio())
    assert handoff.commit_local(handoff.claim(handoff.token("audio"))) is not None


def test_overflow_discards_entire_path_and_invalidates_claim():
    clock = Clock()
    handoff = gate(clock)
    assert offer(handoff, clock, "video", video())
    claim = handoff.claim(handoff.token("video"))
    for i in range(1, 8):
        assert offer(handoff, clock, "video", video(i, idr=False))
    assert not offer(handoff, clock, "video", video(8, idr=False))
    assert handoff.commit_local(claim) is None
    report = handoff.report()["video"]
    assert report["fault"] == "handoff_overflow"
    assert report["queued"] == report["queued_bytes"] == 0
    assert report["peak_items"] == 8
    assert offer(handoff, clock, "audio", audio(16))


def test_byte_limit_independent_of_count():
    clock = Clock()
    handoff = gate(clock)
    data = IDR + b"\x80" * (2 * 1024**2 - len(IDR))
    assert offer(handoff, clock, "video", video(data=data))
    assert offer(handoff, clock, "video", video(1, data=data))
    assert not offer(handoff, clock, "video", video(2))
    assert handoff.report()["video"]["peak_bytes"] == 4 * 1024**2
    assert handoff.report()["video"]["queued"] == 0


@pytest.mark.parametrize("kind", ["video", "audio"])
def test_sequence_gap_latches_path(kind):
    clock = Clock()
    handoff = gate(clock)
    unit = video if kind == "video" else audio
    assert offer(handoff, clock, kind, unit())
    assert not offer(handoff, clock, kind, unit(2))
    assert handoff.report()[kind]["fault"] == "handoff_sequence_or_pts"
    assert handoff.claim(handoff.token(kind)) is None


def test_stale_claim_and_source_cannot_recover():
    clock = Clock()
    handoff = gate(clock)
    assert offer(handoff, clock, "video", video())
    claim = handoff.claim(handoff.token("video"))
    clock.now += MAX_AGE_NS + 1
    assert handoff.commit_local(claim) is None
    assert not offer(handoff, clock, "video", video(14))
    assert handoff.report()["video"]["fault"] == "handoff_source_stale"


def test_expiry_applies_at_exact_deadline_to_both_paths():
    clock = Clock()
    handoff = gate(clock, lease=100_000_000)
    assert offer(handoff, clock, "video", video())
    assert offer(handoff, clock, "audio", audio())
    claim = handoff.claim(handoff.token("video"))
    clock.now = START + 100_000_000
    assert handoff.commit_local(claim) is None
    assert handoff.claim(handoff.token("audio")) is None
    assert all(p["fault"] == "handoff_lease_expired" for p in handoff.report().values())


def test_wrong_epoch_session_and_generation_do_not_touch_valid_path():
    clock = Clock()
    handoff = gate(clock)
    token = handoff.token("video")
    unit = video()
    clock.now = unit.received_ns
    for wrong in (
        replace(token, epoch=2),
        replace(token, generation=ComponentGeneration(1, 2)),
        gate(clock).token("video"),
    ):
        assert not handoff.offer(wrong, unit, source_observed_ns=clock.now)
        assert handoff.claim(wrong) is None
        handoff.revoke_path(wrong)
    assert handoff.offer(token, unit, source_observed_ns=clock.now)


def test_claim_is_single_use_and_not_forgeable_by_value():
    clock = Clock()
    handoff = gate(clock)
    assert offer(handoff, clock, "video", video())
    claim = handoff.claim(handoff.token("video"))
    assert handoff.claim(handoff.token("video")) is None
    assert handoff.commit_local(replace(claim)) is None
    assert handoff.commit_local(claim) is not None
    assert handoff.commit_local(claim) is None


def test_revoke_between_claim_and_commit_across_threads():
    clock = Clock()
    handoff = gate(clock)
    assert offer(handoff, clock, "video", video())
    claimed, proceed = Event(), Event()
    result = []

    def consumer():
        claim = handoff.claim(handoff.token("video"))
        claimed.set()
        if proceed.wait(2):
            result.append(handoff.commit_local(claim))

    worker = Thread(target=consumer)
    worker.start()
    try:
        assert claimed.wait(2)
        handoff.revoke()
    finally:
        proceed.set()
        worker.join(2)
    assert not worker.is_alive()
    assert result == [None]
    assert all(p["closed"] and not p["queued"] for p in handoff.report().values())


def test_path_revoke_does_not_close_other_path():
    clock = Clock()
    handoff = gate(clock)
    assert offer(handoff, clock, "video", video())
    assert offer(handoff, clock, "audio", audio())
    handoff.revoke_path(handoff.token("video"))
    assert handoff.claim(handoff.token("video")) is None
    assert handoff.commit_local(handoff.claim(handoff.token("audio"))) is not None


def test_audio_clock_estimate_has_no_false_uncertainty_bounds():
    clock = Clock()
    handoff = gate(clock)
    unit = replace(audio(), clock_low_ns=START, clock_high_ns=START + 1)
    assert not offer(handoff, clock, "audio", unit)
    assert handoff.report()["audio"]["fault"] == "handoff_unit_invalid"


def test_clock_regression_closes_both():
    clock = Clock()
    handoff = gate(clock)
    assert offer(handoff, clock, "video", video())
    clock.now -= 1
    assert handoff.claim(handoff.token("video")) is None
    assert all(p["fault"] == "handoff_clock_regression" for p in handoff.report().values())


def test_payload_not_in_repr_or_receipt():
    unit = replace(audio(), data=b"PRIVATE_TEST_DATA")
    assert "PRIVATE_TEST_DATA" not in repr(unit)
    clock = Clock()
    handoff = gate(clock)
    assert offer(handoff, clock, "audio", unit)
    receipt = handoff.commit_local(handoff.claim(handoff.token("audio")))
    assert receipt.size == len(unit.data)
    assert "PRIVATE_TEST_DATA" not in repr(receipt)


def test_dispatch_does_not_call_sink_after_revoke():
    clock = Clock()
    handoff = gate(clock)
    assert offer(handoff, clock, "video", video())
    claim = handoff.claim(handoff.token("video"))
    handoff.revoke()
    calls = []
    assert handoff.dispatch_local(claim, lambda *args: calls.append(args)) is None
    assert calls == []


def test_dispatch_passes_session_pts_and_payload_once():
    clock = Clock()
    handoff = gate(clock)
    assert offer(handoff, clock, "video", video())
    claim = handoff.claim(handoff.token("video"))
    calls = []
    assert handoff.dispatch_local(claim, lambda *args: calls.append(args)) is not None
    assert handoff.dispatch_local(claim, lambda *args: calls.append(args)) is None
    assert len(calls) == 1
    assert calls[0][0].data == IDR
    assert calls[0][1].session_pts_ns == 10_000


def test_eos_requires_empty_open_path():
    clock = Clock()
    handoff = gate(clock)
    token = handoff.token("video")
    calls = []
    assert offer(handoff, clock, "video", video())
    assert not handoff.finish_local(token, lambda: calls.append(1))
    assert handoff.commit_local(handoff.claim(token)) is not None
    assert handoff.finish_local(token, lambda: calls.append(1))
    handoff.revoke()
    assert not handoff.finish_local(token, lambda: calls.append(2))
    assert calls == [1]


def test_renewable_lease_does_not_resurrect_closed_or_expired_paths():
    clock = Clock()
    handoff = LocalEncodedHandoff(
        epoch=1,
        video_generation=GEN,
        audio_generation=GEN,
        lease_ns=100,
        clock=clock,
        renewable=True,
    )
    clock.now = START + 50
    assert handoff.renew(100)
    clock.now = START + 149
    assert handoff.renew(100)
    clock.now = START + 249
    assert not handoff.renew(100)
    assert all(p["closed"] for p in handoff.report().values())
    assert not gate(Clock()).renew(100)
