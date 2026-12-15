"""Synthetische Messdaten: keine Aussage über reale Geräte-Latenzen."""

import csv
import io

import pytest

from babycam.media.p09_analysis import FIELDS, Interval, acoustic_correction, analyze, target_status


def test_interval_arithmetic_and_strict_thresholds():
    assert Interval(210, 220) - Interval(10, 20) == Interval(190, 210)
    assert target_status(Interval(200, 300), Interval(-99, 99)) == "pass"
    assert target_status(Interval(200, 500), Interval(-99, 99)) == "inconclusive"
    assert target_status(Interval(200, 300), Interval(-100, 99)) == "inconclusive"
    assert target_status(Interval(500, 510), Interval(0, 0)) == "fail"
    assert target_status(Interval(200, 300), Interval(-120, -100)) == "fail"


def test_acoustic_correction_sign_and_distance_uncertainty():
    positive = acoustic_correction(2, 1, 0)
    assert positive.lo == pytest.approx(1000 / 350)
    assert positive.hi == pytest.approx(1000 / 330)
    negative = acoustic_correction(1, 2, 0)
    assert negative.lo == pytest.approx(-positive.hi)
    assert negative.hi == pytest.approx(-positive.lo)
    centered = acoustic_correction(1, 1, 0.05)
    assert centered.lo < 0 < centered.hi


def source(rows):
    data = io.StringIO()
    writer = csv.writer(data)
    writer.writerow(FIELDS)
    writer.writerows(rows)
    data.seek(0)
    return data


def measurements():
    return [
        [f"{phase}-{i}", phase, "ok", 100, 110, 300, 310, 100, 101, 320, 321, ""]
        for phase in ("early", "late")
        for i in range(10)
    ]


def evaluate(rows):
    return analyze(
        source(rows),
        ref_m=1,
        phone_m=1,
        distance_error_m=0,
        video_extra_ms=5,
        audio_extra_ms=2,
    )


def test_two_complete_windows_and_positive_audio_lag():
    report = evaluate(measurements())
    assert report["complete"]
    assert report["target_status"] == "pass"
    assert report["counts"]["early"] == {"planned": 10, "valid": 10}
    event = report["events"][0]
    assert event["video"] == {"lo_ms": 185, "hi_ms": 215, "mid_ms": 200}
    assert event["audio"] == {"lo_ms": 217, "hi_ms": 223, "mid_ms": 220}
    assert event["av"] == {"lo_ms": 2, "hi_ms": 38, "mid_ms": 20}
    assert report["late_minus_early"]["av"]["median_mid_change_ms"] == 0


def test_missing_event_and_short_window_cannot_pass():
    rows = measurements()
    rows[0] = ["early-0", "early", "missing", *[""] * 8, "no audible replay"]
    report = evaluate(rows)
    assert not report["complete"]
    assert report["target_status"] == "inconclusive"
    assert report["counts"]["early"]["valid"] == 9
    assert evaluate(measurements()[:10])["target_status"] == "inconclusive"


def test_definite_violation_not_hidden_by_median_or_missing():
    rows = measurements()
    rows[0][5:7] = [700, 710]
    rows[1] = ["early-1", "early", "pending", *[""] * 8, ""]
    assert evaluate(rows)["target_status"] == "fail"


@pytest.mark.parametrize("value", ["nan", "inf", "-1", ""])
def test_invalid_times_rejected(value):
    rows = measurements()
    rows[0][3] = value
    with pytest.raises(ValueError):
        evaluate(rows)


def test_duplicate_ids_and_unexplained_exclusions_rejected():
    rows = measurements()
    rows.append(rows[0])
    with pytest.raises(ValueError):
        evaluate(rows)
    rows = measurements()
    rows[0] = ["early-0", "early", "ambiguous", *[""] * 8, ""]
    with pytest.raises(ValueError):
        evaluate(rows)
