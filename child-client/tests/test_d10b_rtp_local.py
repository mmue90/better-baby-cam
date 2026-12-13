"""Lokale RTP-Diagnostik ohne GI oder Hardware."""

import pytest

from babycam.media.d10b_clock import TimingError
from babycam.media.d10b_rtp_local import RtpStats, check_capacity


def header(seq, stamp, pt=96):
    return bytes((128, pt)) + seq.to_bytes(2, "big") + stamp.to_bytes(4, "big") + bytes(4)


def test_video_fragments_and_wrap():
    stats = RtpStats("video")
    stats.observe(header(65535, 2**32 - 1000))
    stats.observe(header(0, 2**32 - 1000))
    stats.observe(header(1, 2600))
    result = stats.report()
    assert result["packets"] == 3
    assert result["timestamp_changes"] == 1
    assert result["first_timestamp_deltas"] == [3600]


def test_audio_initial_delta_is_measured_not_corrected():
    stats = RtpStats("audio")
    for seq, stamp in enumerate((0, 648, 1608)):
        stats.observe(header(seq, stamp, pt=97))
    assert stats.report()["first_timestamp_deltas"] == [648, 960]


@pytest.mark.parametrize(
    ("bad", "reason"),
    [
        (header(3, 960, pt=97), "sequence"),
        (header(1, 0, pt=97), "timestamp"),
        (header(1, 960), "header"),
    ],
)
def test_rtp_invalid_progress(bad, reason):
    stats = RtpStats("audio")
    stats.observe(header(0, 0, pt=97))
    with pytest.raises(TimingError, match=reason):
        stats.observe(bad)


def test_appsrc_bounds_include_incoming_bytes():
    check_capacity(3, 100, 100, 4, 200)
    with pytest.raises(TimingError, match="appsrc_full"):
        check_capacity(4, 0, 1, 4, 200)
    with pytest.raises(TimingError, match="appsrc_full"):
        check_capacity(0, 100, 101, 4, 200)
