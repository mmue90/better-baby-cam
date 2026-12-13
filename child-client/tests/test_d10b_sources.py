"""D10b.1: reine Prüfungen mit künstlichen Bytes, keine echten Geräte."""

from types import SimpleNamespace

import pytest

from babycam.media.d10b_sources import (
    SourceProbeError,
    SourceStats,
    h264_nal_types,
    validate_video_au,
)


def nal(kind):
    return b"\x00\x00\x00\x01" + bytes([kind, 0x80])


def frame(*kinds, keyframe=False):
    return SimpleNamespace(data=b"".join(nal(k) for k in kinds), keyframe=keyframe)


def test_annex_b_and_initial_idr():
    first = frame(7, 8, 5, keyframe=True)
    assert h264_nal_types(first.data) == (7, 8, 5)
    assert validate_video_au(first, first=True)
    assert not validate_video_au(frame(1), first=False)


@pytest.mark.parametrize(
    "value",
    [
        b"",
        b"no start code",
        b"\x00\x00\x01",
        b"\x00\x00\x01\x80",
        b"\x00\x00\x01\x00\x00\x01\x65",
    ],
)
def test_invalid_annex_b_rejected(value):
    with pytest.raises(SourceProbeError):
        h264_nal_types(value)


@pytest.mark.parametrize(
    ("kinds", "keyframe", "first"),
    [
        ((1,), False, True),
        ((5,), True, True),
        ((7, 5, 8), True, True),
        ((8, 7, 5), True, True),
        ((7, 8, 5), False, True),
        ((7, 8), False, False),
    ],
)
def test_bad_access_unit_rejected(kinds, keyframe, first):
    with pytest.raises(SourceProbeError):
        validate_video_au(frame(*kinds, keyframe=keyframe), first=first)


def test_stats_preserve_independent_timestamp_bases():
    stats = SourceStats(120_000_000)
    for i in range(125):
        stats.observe(i * 40_000_000, 99_000_000_000 + i * 40_000_000, 30)
    summary = stats.summary(5, 25)
    assert summary["first_pts_ns"] == 0
    assert summary["first_received_monotonic_ns"] == 99_000_000_000
    assert summary["rate_from_pts"] == 25
    assert summary["count"] == 125
    assert summary["bytes"] == 3750


@pytest.mark.parametrize("pts", [0, -1, 120_000_001])
def test_stats_reject_invalid_pts_gap(pts):
    stats = SourceStats(120_000_000)
    stats.observe(0, 100, 1)
    with pytest.raises(SourceProbeError):
        stats.observe(pts, 200, 1)


def test_stats_reject_receipt_stall():
    stats = SourceStats(120_000_000)
    stats.observe(0, 100, 1)
    with pytest.raises(SourceProbeError, match="encoded_receipt_gap"):
        stats.observe(40_000_000, 1_000_000_101, 1)


def test_stats_reject_insufficient_output():
    with pytest.raises(SourceProbeError, match="encoded_count_low"):
        SourceStats(120_000_000).summary(5, 25)
