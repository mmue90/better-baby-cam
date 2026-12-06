"""Diagnose ohne Gesundheits-/Freigabeänderung und begrenzte Laborvarianten."""

import json
import runpy
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from babycam.media.audio import AlsaCapture
from babycam.media.audio_domain import AudioDomain
from babycam.media.diagnostics import ResourceSampler, cpu_percent, cpu_totals, start_paths
from babycam.media.media_health import MediaHealth


def test_cpu_guest_not_counted_twice_and_invalid_delta():
    assert cpu_totals("cpu 10 2 3 40 5 1 1 0 7 8") == (62, 45)
    assert cpu_percent((100, 40), (200, 80)) == 60
    assert cpu_percent(None, (200, 80)) is None
    assert cpu_percent((200, 80), (100, 40)) is None
    assert cpu_percent((100, 40), (100, 40)) is None


def test_resources_missing_values_are_not_zero(tmp_path):
    proc = tmp_path / "proc"
    proc.mkdir()
    (proc / "self").mkdir()
    (proc / "stat").write_text("cpu 10 2 3 40 5 1 1 0 7 8\n")
    (proc / "meminfo").write_text("MemAvailable: 100000 kB\nSwapTotal: 100 kB\nSwapFree: 90 kB\n")
    (proc / "self/status").write_text("VmRSS: 1234 kB\n")
    sampler = ResourceSampler(proc=proc, thermal=tmp_path / "missing")
    first = sampler.sample()
    assert first["system_cpu_pct"] is None
    assert first["thermal_zone0_c"] is None
    assert first["mem_available_kib"] == 100000
    assert first["swap_used_kib"] == 10
    assert first["media_rss_kib"] == 1234
    (proc / "stat").write_text("cpu 20 2 3 50 5 1 1 0 7 8\n")
    assert sampler.sample()["system_cpu_pct"] == 50
    (proc / "meminfo").unlink()
    assert sampler.sample()["mem_available_kib"] is None
    sampler.close()


@pytest.mark.parametrize(
    ("order", "expected"),
    [
        ("parallel", ["audio", "video"]),
        ("audio-first", ["audio", "wait", "video"]),
        ("video-first", ["video", "wait", "audio"]),
    ],
)
def test_start_order(order, expected):
    calls = []
    audio = SimpleNamespace(start=lambda: calls.append("audio"))
    video = SimpleNamespace(start=lambda: calls.append("video"))

    def wait(seconds):
        assert seconds == 4
        calls.append("wait")
        return False

    stop = SimpleNamespace(wait=wait, is_set=lambda: False)
    assert start_paths(audio, video, stop, order)
    assert calls == expected


def test_stop_during_stagger_does_not_open_second_source():
    audio, video = Mock(), Mock()
    stop = Mock()
    stop.wait.return_value = True
    assert not start_paths(audio, video, stop, "video-first")
    video.start.assert_called_once()
    audio.start.assert_not_called()


@pytest.mark.parametrize("buffer_ms", [80, 160, 240])
def test_alsa_buffer_variants_keep_period_and_fatal_errors(buffer_ms):
    with patch("babycam.media.audio.subprocess.Popen") as popen:
        capture = AlsaCapture("hw:CARD=adau7002,DEV=0", buffer_ms=buffer_ms)
        capture.__enter__()
        argv = popen.call_args.args[0]
        assert f"--buffer-size={buffer_ms * 48}" in argv
        assert "--period-size=960" in argv
        assert "--fatal-errors" in argv
        assert "48000" in argv


@pytest.mark.parametrize("value", [0, 100, 80.0, True])
def test_invalid_buffer(value):
    with pytest.raises(ValueError):
        AlsaCapture("hw:CARD=adau7002,DEV=0", buffer_ms=value)


def test_audio_diagnostics_are_generation_local_and_do_not_latch_timeouts():
    clock = SimpleNamespace(now=10.0)
    audio = AudioDomain(clock=lambda: clock.now)
    assert audio.diagnostics()["receive_max_gap_ms"] is None
    result = SimpleNamespace(initialized=False, active=False)
    audio.audio_analysis(result, 10.1, 10.11, 1)
    audio.audio_analysis(result, 10.13, 10.15, 2)
    clock.now = 12
    data = audio.diagnostics()
    assert data["first_receive_ms"] == pytest.approx(100)
    assert data["receive_max_gap_ms"] == pytest.approx(30)
    assert data["completion_max_gap_ms"] == pytest.approx(40)
    assert data["clipped_samples"] == 2
    assert audio.fault_reason is None
    assert AudioDomain(clock=lambda: clock.now).diagnostics()["blocks"] == 0


def test_video_metrics_retain_totals_across_encoder_cycles():
    clock = SimpleNamespace(now=10.0)
    health = MediaHealth(clock=lambda: clock.now)
    health.camera_frame(10.01)
    health.camera_frame(10.05)
    result = SimpleNamespace(initialized=True, active=False)
    health.analysis(result, 10.05, 10.06)
    health.analysis(result, 10.15, 10.16)
    clock.now = 10.2
    health.encoder_starting()
    health.encoder_frame(0, True, 100, 10.21)
    health.encoder_frame(80000, False, 100, 10.29)
    health.encoder_stopping()
    health.encoder_stopped()
    clock.now = 10.3
    health.encoder_starting()
    health.encoder_frame(0, True, 100, 10.31)
    health.encoder_frame(40000, False, 100, 10.35)
    data = health.diagnostics()
    assert data["encoder_frames_generation"] == 4
    assert data["encoder_frames_last_cycle"] == 2
    assert data["encoder_pts_max_gap_ms"] == 80
    assert data["encoder_receive_max_gap_ms"] == pytest.approx(80)
    assert data["analysis_max_gap_ms"] == pytest.approx(100)
    assert data["camera_receive_max_gap_ms"] == pytest.approx(40)


def test_diagnostics_cli_options(tmp_path, monkeypatch):
    from babycam.media.main import main

    config = tmp_path / "config.yaml"
    config.write_text("config_version: 1\n")
    calls = []

    def runtime(config, stop, duration, **kwargs):
        calls.append(kwargs)
        return 0

    monkeypatch.setattr("babycam.media.recovery_runtime.run_recovery", runtime)
    args = ["--config", str(config), "--lab-recovery", "--lab-diagnostics"]
    assert main(args + ["--lab-start-order", "video-first", "--lab-audio-buffer-ms", "160"]) == 0
    assert calls[0]["diagnostics"] is True
    assert calls[0]["start_order"] == "video-first"
    assert calls[0]["audio_buffer_ms"] == 160
    assert main(args) == 0
    assert calls[-1]["start_order"] == "dynamic"
    assert calls[-1]["diagnostics"] is True
    assert calls[-1]["audio_buffer_ms"] == 80
    for order in ("parallel", "audio-first", "video-first", "dynamic"):
        assert main(args + ["--lab-start-order", order]) == 0
        assert calls[-1]["start_order"] == order
    assert main(args + ["--lab-start-order", "parallel", "--lab-fail-audio-after", "1"]) == 0
    assert calls[-1]["fail_audio_after"] == 1
    for extra in (
        ["--lab-recovery", "--lab-audio-buffer-ms", "160"],
        ["--lab-monitor", "--lab-diagnostics"],
        ["--lab-recovery", "--lab-diagnostics", "--lab-audio-buffer-ms", "100"],
        [
            "--lab-recovery",
            "--lab-diagnostics",
            "--lab-start-order",
            "audio-first",
            "--duration",
            "3",
        ],
    ):
        with pytest.raises(SystemExit) as exc:
            main(["--config", str(config), *extra])
        assert exc.value.code == 2


def test_runner_shell_syntax():
    script = Path(__file__).resolve().parents[1] / "scripts/test_startups.sh"
    subprocess.run(["bash", "-n", str(script)], check=True)


def test_summary_preserves_unknowns_and_generation_totals(tmp_path):
    script = Path(__file__).resolve().parents[1] / "scripts/summarize_startups.py"
    summarize = runpy.run_path(str(script))["summarize"]
    log = tmp_path / "run-01-media.log"
    rows = [
        {"kind": "settings", "start_order": "parallel", "audio_buffer_ms": 80},
        {"kind": "resources", "mem_available_kib": 1234},
        {
            "kind": "path",
            "path": "audio",
            "stage": "restart",
            "generation": 1,
            "clipped_samples": 1,
            "receive_max_gap_ms": 42,
        },
        {
            "kind": "path",
            "path": "audio",
            "stage": "final",
            "generation": 2,
            "clipped_samples": 2,
            "receive_max_gap_ms": 20,
            "cleanup_safe": True,
            "worker_finished": True,
        },
        {
            "kind": "path",
            "path": "video",
            "stage": "final",
            "generation": 1,
            "cleanup_safe": True,
            "worker_finished": True,
        },
    ]
    log.write_text(
        "\n".join("INFO diagnostics " + json.dumps(row) for row in rows)
        + "\n overrun!!!\n recovery_final failure_seen=True\n"
    )
    row = summarize(log)
    assert row["audio_generations"] == 2
    assert row["clipped_samples"] == 3
    assert row["audio_max_gap_ms"] == 42
    assert row["xrun_messages"] == 1
    assert row["encoder_pts_max_gap_ms"] is None
    assert row["temperature_max_c"] is None
    assert row["final_cleanup_confirmed"]


@pytest.mark.parametrize("diagnostics", [False, True])
def test_dynamic_default_respects_configured_audio_timeout(tmp_path, monkeypatch, diagnostics):
    from babycam.media.main import main

    config = tmp_path / "config.yaml"
    config.write_text("config_version: 1\nhealth:\n  audio_start_timeout: 6\n")
    runtime = Mock(return_value=0)
    monkeypatch.setattr("babycam.media.recovery_runtime.run_recovery", runtime)
    args = ["--config", str(config), "--lab-recovery"]
    if diagnostics:
        args.append("--lab-diagnostics")
    with pytest.raises(SystemExit) as exc:
        main(args + ["--lab-fail-audio-after", "5"])
    assert exc.value.code == 2
    runtime.assert_not_called()
    assert main(args + ["--lab-fail-audio-after", "7"]) == 0
    assert runtime.call_args.kwargs["start_order"] == "dynamic"
    assert runtime.call_args.kwargs["diagnostics"] is diagnostics
    assert runtime.call_args.args[0].audio_start_timeout == 6
