"""D10c: Vorlauf, READY-Zeitgrenze und Widerruf ohne native Bibliotheken."""

import pytest

from babycam.media.real_rtp_gate import RealRtpGate
from babycam.media.webrtc_lab import LabError


def packet(kind="video", pts=0, *, marker=True):
    payload = 96 if kind == "video" else 97
    return pts, bytes((128, payload | (128 if marker else 0))) + bytes(10)


def prime(gate):
    assert not gate.admit("video", [packet(marker=False)])
    assert not gate.admit("video", [packet()])
    assert not gate.admit("audio", [packet("audio")])
    assert gate.primed()
    assert gate.report()["admitted_buffer_events"] == {"video": 0, "audio": 0}


def test_caps_vorlauf_never_opens_gate():
    gate = RealRtpGate()
    assert not gate.admit("video", [packet(marker=False)])
    assert not gate.admit("audio", [packet("audio")])
    assert not gate.primed()
    with pytest.raises(LabError, match="REAL_RTP_GATE_OPEN"):
        gate.open(100)
    assert not gate.admit("video", [packet()])
    assert gate.primed()
    assert not gate.is_set()
    assert gate.report()["prime_packets_discarded"] == {"video": 2, "audio": 1}


def test_ready_allows_only_new_pts_and_revocation_is_final():
    gate = RealRtpGate()
    prime(gate)
    gate.open(100)
    assert gate.admit("video", [packet(pts=100), packet(pts=100)])
    assert gate.admit("audio", [packet("audio", 101)])
    gate.clear()
    assert not gate.admit("video", [packet(pts=110)])
    with pytest.raises(LabError, match="REAL_RTP_GATE_OPEN"):
        gate.open(200)


def test_late_prime_or_mixed_buffer_list_fails_closed_for_both():
    gate = RealRtpGate()
    prime(gate)
    gate.open(100)
    assert not gate.admit("video", [packet(pts=100), packet()])
    assert not gate.is_set()
    assert not gate.admit("audio", [packet("audio", 101)])
    assert gate.report()["admitted_buffer_events"] == {"video": 0, "audio": 0}
    with pytest.raises(LabError, match="REAL_RTP_GATE_OLD_PTS"):
        gate.check()


@pytest.mark.parametrize(
    "invalid",
    [
        [],
        [(2**64 - 1, bytes(12))],
        [(0, b"x")],
        [packet("audio")],
    ],
)
def test_invalid_metadata_blocks_gate(invalid):
    gate = RealRtpGate()
    assert not gate.admit("video", invalid)
    with pytest.raises(LabError, match="REAL_RTP_GATE_"):
        gate.check()
    assert not gate.is_set()


def test_nonprime_pts_before_ready_fail_closed():
    gate = RealRtpGate()
    assert not gate.admit("video", [packet(pts=1)])
    with pytest.raises(LabError, match="REAL_RTP_GATE_PRIME_PTS"):
        gate.check()
