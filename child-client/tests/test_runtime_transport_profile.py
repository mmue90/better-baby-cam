"""Begrenzte Laufzeitdiagnose und unveränderter Autorisierungsvertrag."""

import json
from types import SimpleNamespace

import pytest
from test_ipc_v5 import grant_both, setup_gate
from test_real_rtp_gate import packet, prime

from babycam.media.real_rtp_gate import RealRtpGate
from babycam.media.runtime_encoded import RuntimeEncodedOutput
from babycam.media.runtime_transport_profile import (
    MAX_RECORDS,
    TransportProfile,
    span,
    timed_lock,
)
from babycam.media.runtime_webrtc import RtpAuthorization


def test_pts_stages_correlate_once_without_raw_pts():
    clock = SimpleNamespace(now=1000)
    profile = TransportProfile(clock=lambda: clock.now)
    profile.submit("video", 87654321)
    clock.now += 30
    profile.mark("video", "appsrc", [87654321])
    clock.now += 40
    profile.mark("video", "parser", [87654321])
    clock.now += 10
    profile.mark("video", "rtp_entry", [87654321, 87654321])
    clock.now += 20
    profile.mark("video", "rtp_admit", [87654321])
    clock.now += 3
    profile.mark("video", "webrtc_sink", [87654321])
    clock.now += 5
    profile.mark("video", "rtp_entry", [87654321])
    profile.mark("video", "rtp_entry", [0, 87654322])
    report = profile.report()
    assert report["stages"]["video"]["rtp_entry"] == {
        "events": 3,
        "matched": 1,
        "unmatched": 1,
    }
    timing = report["timing"]["video"]
    assert timing["submit_to_appsrc"]["max_ns"] == 30
    assert timing["appsrc_to_parser"]["max_ns"] == 40
    assert timing["parser_to_rtp_entry"]["max_ns"] == 10
    assert timing["rtp_entry_to_rtp_admit"]["max_ns"] == 20
    assert timing["rtp_admit_to_webrtc_sink"]["max_ns"] == 3
    assert "87654321" not in json.dumps(report)
    assert "87654322" not in json.dumps(report)


def test_profile_ledger_bounded_and_reset():
    profile = TransportProfile()
    for pts in range(1, MAX_RECORDS + 2):
        profile.submit("video", pts)
    assert len(profile.records["video"]) == MAX_RECORDS
    profile.mark("video", "appsrc", [1])
    assert profile.report()["stages"]["video"]["appsrc"]["unmatched"] == 1
    profile.reset()
    assert not profile.records["video"]
    assert not profile.report()["timing"]["video"]
    assert profile.report()["stages"]["video"]["submit"]["matched"] == 0


def test_lock_wait_and_hold_measured_even_on_exception():
    clock = SimpleNamespace(now=100)
    profile = TransportProfile(clock=lambda: clock.now)

    class DelayedLock:
        def __enter__(self):
            clock.now += 5

        def __exit__(self, *_):
            clock.now += 1

    lock = DelayedLock()
    assert timed_lock(lock, "test") is lock
    with pytest.raises(ValueError), profile.callback("audio"):
        with span("outer"), timed_lock(lock, "test"):
            clock.now += 7
            raise ValueError("nicht protokolliert")
    stats = profile.report()["timing"]["audio"]
    assert stats["test.wait"] == {"count": 1, "total_ns": 5, "max_ns": 5}
    assert stats["test.hold"] == {"count": 1, "total_ns": 7, "max_ns": 7}
    assert stats["outer"]["total_ns"] == 13
    assert stats["rtp_callback"]["count"] == 1
    assert timed_lock(lock, "test") is lock


def test_profiled_real_authorization_still_revokes_video():
    bridge, _, epoch = setup_gate()
    grant_both(bridge, epoch)
    clock = SimpleNamespace(now=1_000_000_000)
    output = RuntimeEncodedOutput(bridge, clock=lambda: clock.now)
    session = output.begin()
    profile = TransportProfile()
    auth = RtpAuthorization(output, profile=profile)
    auth.bind(session)
    gate = RealRtpGate(live_check=auth.allowed)
    prime(gate)
    gate.open(100)
    auth.register("video", 100, (epoch, (1, 1)), clock.now)
    auth.register("audio", 101, (epoch, (1, 1)), clock.now)
    with profile.callback("video"):
        assert gate.admit("video", [packet(pts=100)])
    bridge.exchange(epoch, (None, (1, 1)))
    with profile.callback("video"):
        assert not gate.admit("video", [packet(pts=100)])
    with profile.callback("audio"):
        assert gate.admit("audio", [packet("audio", 101)])
    stats = profile.report()["timing"]
    for key in (
        "gate_lock.wait",
        "rtp_authorization_lock.hold",
        "encoded_current_group_lock.wait",
        "bridge_authorization_lock.hold",
        "bridge_prune",
    ):
        assert stats["video"][key]["count"] >= 2
        assert stats["audio"][key]["count"] >= 1
    assert gate.report()["live_packets_discarded"]["video"] == 1
    assert output.report()["audio"]["faults"] == 0
