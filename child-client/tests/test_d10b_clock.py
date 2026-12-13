"""Reine Zeitbasis-Regression ohne native Kamera-/ALSA-Abhängigkeit."""

import pytest

from babycam.media.d10b_clock import (
    ClockBracket,
    SensorTimestampMatcher,
    TimingError,
    estimate_pcm_start,
    sample_time_ns,
)


def test_matching_uses_pts_not_fifo():
    matcher = SensorTimestampMatcher()
    matcher.record(0, 10_000_000_123)
    matcher.record(40000, 10_040_000_456)
    assert matcher.take(40000) == 10_040_000_456
    assert matcher.take(0) == 10_000_000_123
    with pytest.raises(TimingError, match="unmatched"):
        matcher.take(0)


def test_matching_rejects_bad_origin_and_relation():
    matcher = SensorTimestampMatcher()
    with pytest.raises(TimingError, match="origin"):
        matcher.record(1, 10_000_000_000)
    matcher.record(0, 10_000_000_000)
    with pytest.raises(TimingError, match="relation"):
        matcher.record(40000, 10_050_000_000)


def test_matching_is_bounded():
    matcher = SensorTimestampMatcher(limit=1)
    matcher.record(0, 10_000_000_000)
    with pytest.raises(TimingError, match="input"):
        matcher.record(40000, 10_040_000_000)


def test_clock_conversion_preserves_suspend_offset_and_uncertainty():
    sample = ClockBracket(10_000_000_000, 12_000_000_010, 10_000_000_020)
    assert sample.offset_low_ns == 1_999_999_990
    assert sample.offset_high_ns == 2_000_000_010
    assert sample.map_sensor(11_900_000_000) == (9_899_999_990, 9_900_000_010)


def test_future_sensor_timestamp_is_rejected():
    with pytest.raises(TimingError, match="sensor_clock"):
        ClockBracket(100, 200, 101).map_sensor(300)


def test_pcm_estimate_accounts_for_remaining_frames_and_read_block():
    assert sample_time_ns(960) == 20_000_000
    assert estimate_pcm_start(1_000_000_000, 480, 960, 3840, 1_001_000_000) == 970_000_000


@pytest.mark.parametrize(
    ("status", "avail", "received"),
    [(0, 0, 1), (100, 3840, 200), (200, 0, 100), (100, 0, 1_000_000_000)],
)
def test_invalid_alsa_status_is_rejected(status, avail, received):
    with pytest.raises(TimingError, match="audio_status"):
        estimate_pcm_start(status, avail, 960, 3840, received)
