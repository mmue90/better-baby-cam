"""Wiederverwendbare Messzeitbasis und Auswertung ohne Hardware."""

import json
from types import SimpleNamespace

import pytest

from babycam.media import real_lab_metrics
from babycam.media.real_lab_metrics import RealLabMetrics
from babycam.media.real_lab_profile import RealLabProfile
from babycam.media.real_lab_summary import summarize, summarize_android, summarize_run


def test_sampling_cadence_and_cpu(monkeypatch):
    clock = SimpleNamespace(wall=0.0, cpu=0.0)
    monkeypatch.setattr(real_lab_metrics, "read_rss_kib", lambda: 1024)
    monkeypatch.setattr(real_lab_metrics, "read_temperature_c", lambda: 45.0)
    profile = RealLabProfile(3600)
    metrics = RealLabMetrics(profile, clock=lambda: clock.wall, cpu_clock=lambda: clock.cpu)
    source = SimpleNamespace(diagnostics=lambda: {})
    gate = SimpleNamespace(report=lambda: {})
    first = metrics.sample(source, gate, force=True, reason="start")
    assert first["cpu_percent_one_core_total"] is None
    clock.wall, clock.cpu = 9.0, 7.0
    assert metrics.sample(source, gate) is None
    clock.wall, clock.cpu = 10.0, 8.0
    report = metrics.sample(source, gate)
    assert report["cpu_percent_one_core_interval"] == 80
    assert report["rss_kib"] == 1024
    clock.wall, clock.cpu = 11.0, 10.0
    end = metrics.sample(source, gate, force=True, reason="stop")
    assert end["cpu_percent_one_core_interval"] == 200


def test_summary_retains_failure_and_does_not_claim_latency():
    path = {
        "pushes": 251,
        "bytes": 1000,
        "first_capture_ns": 10,
        "last_capture_ns": 10_000_000_010,
        "max_capture_gap_ns": 40_000_000,
        "max_capture_to_submit_ns": 60_000_000,
        "appsrc_peak_items_upper_bound": 2,
        "appsrc_peak_bytes_upper_bound": 100,
        "handoff": {"fault": None},
    }
    row = {
        "schema": 1,
        "profile_s": 15,
        "elapsed_s": 10,
        "reason": "failure",
        "cpu_percent_one_core_interval": 70,
        "rss_kib": 100,
        "max_rss_kib": 101,
        "temperature_zone0_c": None,
        "sources": {"video": path, "audio": path},
        "rtp_gate": {"closed": True},
    }
    report = summarize(["D10c METRICS " + json.dumps(row), "D10c runner exit=1 sender=1 tee=0"])
    assert report["paths"]["video"]["source_units_per_s"] == 25
    assert report["runner_exit"] == 1
    assert not report["physical_av_sync_or_latency_validated"]
    assert "capture_diagnostics" not in report["paths"]["audio"]
    row["sources"]["audio"] = {**path, "capture_diagnostics": {"xrun_count": 1}}
    report = summarize(["D10c METRICS " + json.dumps(row)])
    assert report["paths"]["audio"]["capture_diagnostics"] == {"xrun_count": 1}
    row["sources"]["audio"]["opus_diagnostics"] = {"encoded_packets_pulled": 4}
    report = summarize(["D10c METRICS " + json.dumps(row)])
    assert report["paths"]["audio"]["opus_diagnostics"] == {"encoded_packets_pulled": 4}
    with pytest.raises(ValueError, match="Keine D10c"):
        summarize([])


def test_android_summary():
    report = summarize_android(
        [
            "Babycam D10c · Profil 60s · Diagnose v1",
            "t=1.000s frames=10 sink=10 audio_samples=480 audio_packets=1 "
            "cpu_ms=1000 pss_kib=100 java_heap_bytes=200",
            "t=11.000s frames=260 sink=260 audio_samples=480480 audio_packets=501 "
            "cpu_ms=6000 pss_kib=110 java_heap_bytes=220",
        ]
    )
    assert report["decoded_frames_per_s"] == 25
    assert report["audio_samples_per_s"] == 48000
    assert report["cpu_percent_one_core"] == 50
    assert report["pss_kib_range"] == [100, 110]


def test_reconnect_summary_preserves_separate_counters():
    header = "Babycam D10c · Profil 60s · Diagnose v1"
    sample = (
        "t=1.000s frames=10 sink=10 audio_samples=480 audio_packets=1 "
        "cpu_ms=1000 pss_kib=100 java_heap_bytes=200"
    )
    report = summarize_run(
        [
            "D10c SESSION attempt=1",
            header,
            sample,
            "D10c SESSION attempt=2",
            header,
            sample,
        ],
        android=True,
    )
    assert report["uninterrupted"] is False
    assert len(report["sessions"]) == 2
    assert report["profile_s"] == 60
