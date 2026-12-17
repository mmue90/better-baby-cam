"""Gemeinsame D10c-Fragmentdiagnose ohne Hardware oder Netzwerk."""

import json
from time import monotonic_ns
from types import SimpleNamespace

import pytest
from test_runtime_encoded import IDR
from test_runtime_webrtc import Buffer, Src

from babycam.media.encoded_handoff import VIDEO_CLOCK, EncodedUnit, LocalReceipt
from babycam.media.real_media_sources import RealSources, prime_rtp
from babycam.media.real_rtp_gate import RealRtpGate, install_rtp_gate
from babycam.media.rtp_fragment_trace import LIVE_AUS, FragmentTrace


def packet(pts, sequence, *, marker=False, audio=False):
    return (
        pts,
        bytes((128, (97 if audio else 96) | (128 if marker else 0)))
        + sequence.to_bytes(2, "big")
        + bytes(8),
    )


def test_fragment_metadata_wraparound_gap_and_marker():
    clock = SimpleNamespace(now=1000)
    trace = FragmentTrace(clock=lambda: clock.now)
    pts = 87654321
    trace.submit(pts, IDR, keyframe=True, capture_ns=900)
    clock.now += 3
    trace.pushed(pts)
    clock.now += 7
    trace.observe("gate_entry", [packet(pts, 65535), packet(pts, 0)])
    clock.now += 20
    trace.observe("gate_entry", [packet(pts, 2, marker=True)])
    trace.fail("video", "runtime_appsrc_full")
    clock.now += 5
    trace.revoke()
    report = trace.report()
    au = report["aus"][0]
    assert au["bytes"] == len(IDR)
    assert au["nal_types"] == (7, 8, 5)
    assert au["nal_count"] == 3
    assert au["capture_age_ns"] == 100
    assert au["push_ok_after_submit_ns"] == 3
    assert au["pts_offset_ns"] == au["submit_offset_ns"] == 0
    stats = au["stages"]["gate_entry"]
    assert stats["packets"] == 3
    assert stats["events"] == 2
    assert stats["markers"] == 1
    assert stats["first_to_marker_ns"] == stats["first_to_last_ns"] == 20
    assert stats["marker_after_submit_ns"] == 30
    assert stats["max_observed_gap_ns"] == 20
    assert stats["sequence_gaps"] == stats["skipped_sequence_values"] == 1
    assert stats["duplicate_or_backward"] == 0
    assert report["failure"]["after_first_live_submit_ns"] == 30
    assert report["revoked_after_first_live_submit_ns"] == 35
    encoded = json.dumps(report)
    assert "87654321" not in encoded and "65535" not in encoded
    assert "last_sequence" not in encoded
    assert "submitted" not in encoded


def test_window_is_bounded_even_without_markers():
    trace = FragmentTrace()
    trace.submit(0, IDR)
    for index in range(1, LIVE_AUS + 20):
        trace.submit(index * 40_000_000, IDR)
    assert len(trace.records) == LIVE_AUS + 1
    assert not trace.report()["window_complete"]
    for pts in range(1, LIVE_AUS + 1):
        trace.observe("webrtc_sink", [packet(pts * 40_000_000, pts, marker=True)])
    assert trace.report()["window_complete"]
    before = trace.report()
    trace.observe("gate_entry", [packet(40_000_000, 99)])
    trace.submit(999_000_000, IDR)
    assert trace.report() == before


class Pad:
    def __init__(self):
        self.other = None
        self.callback = None

    def get_peer(self):
        return self.other

    def add_probe(self, mask, callback):
        assert mask == 3
        self.callback = callback
        return 1


def make_peer():
    srcs = {kind: Pad() for kind in ("video", "audio")}
    sinks = {kind: Pad() for kind in srcs}
    for kind in srcs:
        srcs[kind].other = sinks[kind]

    def element(kind):
        return SimpleNamespace(get_static_pad=lambda _: srcs[kind])

    peer = SimpleNamespace(
        gst=SimpleNamespace(
            Buffer=Buffer,
            FlowReturn=SimpleNamespace(OK="ok"),
            PadProbeType=SimpleNamespace(BUFFER=1, BUFFER_LIST=2),
            PadProbeReturn=SimpleNamespace(OK="ok", DROP="drop"),
        ),
        pipeline=SimpleNamespace(get_by_name=lambda name: element(name.removesuffix("_rtp"))),
        peer=SimpleNamespace(
            get_static_pad={"sink_0": sinks["video"], "sink_1": sinks["audio"]}.get
        ),
    )
    return peer, srcs, sinks


def deliver(src, sink, packets, *, grouped=False):
    buffers = [
        SimpleNamespace(pts=pts, extract_dup=lambda offset, length, h=header: h)
        for pts, header in packets
    ]
    info = (
        SimpleNamespace(
            type=2,
            get_buffer_list=lambda: SimpleNamespace(
                length=lambda: len(buffers), get=buffers.__getitem__
            ),
        )
        if grouped
        else SimpleNamespace(type=1, get_buffer=lambda: buffers[0])
    )
    result = src.callback(src, info)
    if result == "ok" and sink.callback is not None:
        assert sink.callback(sink, info) == "ok"
    return result


@pytest.mark.parametrize("enabled", [False, True])
def test_probe_contract_prime_group_and_revocation(enabled):
    peer, srcs, sinks = make_peer()
    allowed = SimpleNamespace(value=True)
    gate = RealRtpGate(live_check=lambda kind, pts: allowed.value)
    trace = FragmentTrace() if enabled else None
    gate.fragments = trace
    probes = []
    install_rtp_gate(peer, gate, probes)
    assert len(probes) == (3 if enabled else 2)
    if trace is not None:
        trace.submit(0, IDR)
    assert deliver(srcs["video"], sinks["video"], [packet(0, 1, marker=True)]) == "drop"
    assert deliver(srcs["audio"], sinks["audio"], [packet(0, 2, audio=True)]) == "drop"
    assert gate.primed()
    gate.open(100)
    if trace is not None:
        trace.submit(100, IDR)
    assert (
        deliver(srcs["video"], sinks["video"], [packet(100, 3), packet(100, 4)], grouped=True)
        == "ok"
    )
    allowed.value = False
    assert deliver(srcs["video"], sinks["video"], [packet(100, 5, marker=True)]) == "drop"
    gate.clear()
    assert gate.report()["admitted_buffer_events"]["video"] == 1
    assert gate.report()["live_packets_discarded"]["video"] == 1
    if trace is not None:
        prime, live = trace.report()["aus"]
        assert prime["stages"]["gate_drop"]["markers"] == 1
        assert prime["stages"]["webrtc_sink"]["packets"] == 0
        assert live["stages"]["gate_entry"]["packets"] == 3
        assert live["stages"]["gate_admit"]["packets"] == 2
        assert live["stages"]["webrtc_sink"]["packets"] == 2
        assert live["stages"]["gate_admit"]["markers"] == 0
        assert live["stages"]["gate_drop"]["markers"] == 1


def test_reference_prime_and_live_registration_before_native_push():
    gate = RealRtpGate()
    trace = gate.fragments = FragmentTrace()
    video_pts = []

    def video_push(buffer):
        assert buffer.pts in trace.records
        video_pts.append(buffer.pts)
        gate.admit("video", [packet(buffer.pts, 1, marker=True)])

    video = Src(video_push)
    audio = Src(lambda buffer: gate.admit("audio", [packet(buffer.pts, 2, audio=True)]))
    peer = SimpleNamespace(
        gst=SimpleNamespace(Buffer=Buffer, FlowReturn=SimpleNamespace(OK="ok")),
        pipeline=SimpleNamespace(get_by_name={"video_encoded": video, "audio_encoded": audio}.get),
        wait=lambda predicate, timeout, reason: predicate() or pytest.fail(reason),
    )
    prime_rtp(peer, gate, IDR, b"audio")
    gate.open(100)
    sources = RealSources(peer, "42c028", "dummy", 0, 160, gate, 100)
    now = monotonic_ns()
    unit = EncodedUnit(0, 0, 40_000_000, now, now, VIDEO_CLOCK, IDR, True)
    receipt = LocalReceipt(0, 20, 0, len(IDR), VIDEO_CLOCK)
    sources._submit("video", unit, receipt)
    assert video_pts == [0, 120]
    assert sources.counts["video"] == 1
    assert all(au["push_ok_after_submit_ns"] is not None for au in trace.report()["aus"])
    gate.clear()


def test_timeline_and_cpu_phases_are_relative_and_first_observation_only():
    clock = SimpleNamespace(wall=1000, cpu=2000)
    trace = FragmentTrace(clock=lambda: clock.wall, cpu_clock=lambda: clock.cpu)

    def advance(wall, cpu):
        clock.wall += wall
        clock.cpu += cpu

    trace.mark("ready")
    advance(100, 50)
    trace.submit(123456789, IDR)
    trace.pushed(123456789)
    trace.mark("first_video_rtp")
    advance(10, 5)
    trace.mark("capture_start_request")
    advance(20, 10)
    trace.mark("capture_open")
    trace.mark("capture_healthy")
    advance(20, 10)
    trace.mark("audio_grant")
    trace.mark("opus_start")
    advance(30, 45)
    trace.mark("opus_ready")
    trace.mark("first_audio_submit")
    trace.mark("first_audio_push")
    trace.mark("first_audio_rtp")
    advance(100, 150)
    trace.mark("first_audio_rtp")
    trace.fail("video", "runtime_appsrc_full")
    trace.revoke()
    report = trace.report()
    assert report["timeline"]["ready"]["after_first_live_submit_ns"] == -100
    assert report["timeline"]["first_audio_rtp"]["after_first_live_submit_ns"] == 80
    assert report["cpu_windows"]["ready_to_video"]["media_process_cpu_percent"] == 50
    assert report["cpu_windows"]["opus_start"]["media_process_cpu_percent"] == 150
    assert report["cpu_windows"]["both_rtp_to_end"]["media_process_cpu_percent"] == 150
    assert sum(phase["wall_ns"] for phase in report["cpu_phases"]) == 280
    assert "123456789" not in json.dumps(report)
    with pytest.raises(ValueError):
        trace.mark("unexpected")


def test_capacity_failure_preserves_unsubmitted_au_and_first_wait():
    clock = SimpleNamespace(now=1000)
    trace = FragmentTrace(clock=lambda: clock.now, cpu_clock=lambda: clock.now)
    trace.submit(123456789, IDR)
    unit = EncodedUnit(17, 0, 40_000_000, 900, 950, VIDEO_CLOCK, IDR, True)
    pts = 123456789 + 17 * 40_000_000
    clock.now += 20
    trace.capacity("video", unit, pts, items=4, size=100, started=1020, attempt_index=18)
    clock.now += 40
    trace.capacity(
        "video", unit, pts, items=3, size=90, started=1020, attempt_index=18, failed=True
    )
    trace.fail("video", "runtime_appsrc_full")
    trace.capacity("video", unit, pts, items=0, size=0, started=1020, attempt_index=99)
    report = trace.report()
    assert report["first_capacity_wait"]["video"]["items"] == 4
    failed = report["capacity_failures"]["video"]
    assert failed["items"] == 3
    assert failed["attempt_index"] == 18
    assert failed["sequence"] == 17
    assert failed["keyframe"]
    assert failed["pts_offset_ns"] == 17 * 40_000_000
    assert failed["trace_au_index"] is None
    assert failed["capture_age_ns"] == 160
    assert failed["waited_ns"] == 40
    assert failed["after_first_live_submit_ns"] == 60
    assert failed["retry_started_after_first_live_submit_ns"] == 20
    assert len(trace.records) == 1
    assert "123456789" not in json.dumps(report)
