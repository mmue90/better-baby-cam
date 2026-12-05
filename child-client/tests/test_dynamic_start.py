"""D4a: deterministische Startkoordination ohne Kamera oder ALSA."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from babycam.common.config import ConfigError, load_config
from babycam.media.diagnostics import start_paths


def setup_paths(state_at, *, cancel_at=None):
    clock = SimpleNamespace(now=0.0)
    calls = []

    def wait(seconds):
        clock.now += seconds
        return stopped()

    def stopped():
        return cancel_at is not None and clock.now >= cancel_at

    def snapshot():
        state, initialized = state_at(clock.now)
        return SimpleNamespace(
            snapshot=SimpleNamespace(
                state=state,
                initialized=initialized,
                samples=1 if initialized else 0,
                camera_age=0.01,
                analysis_age=0.01 if initialized else None,
                reason="video_error" if state == "FAILED" else None,
            )
        )

    video = SimpleNamespace(start=lambda: calls.append(("video", clock.now)), poll=snapshot)
    audio = SimpleNamespace(start=lambda: calls.append(("audio", clock.now)))
    stop = SimpleNamespace(is_set=stopped, wait=wait)
    return audio, video, stop, calls, lambda: clock.now


@pytest.mark.parametrize(
    ("state_at", "expected", "reason"),
    [
        (
            lambda t: ("MONITORING", True) if t >= 1 else ("STARTING", False),
            1,
            "motion_healthy",
        ),
        (lambda t: ("STARTING", False), 4, "timeout"),
        (
            lambda t: ("FAILED", False) if t >= 0.5 else ("STARTING", False),
            0.5,
            "video_failed",
        ),
        (lambda t: ("MONITORING", False), 4, "timeout"),
    ],
)
def test_dynamic_start(state_at, expected, reason, monkeypatch):
    audio, video, stop, calls, clock = setup_paths(state_at)
    emit = Mock()
    monkeypatch.setattr("babycam.media.diagnostics.emit", emit)
    assert start_paths(audio, video, stop, "dynamic", clock=clock)
    assert [name for name, _ in calls] == ["video", "audio"]
    assert calls[1][1] == pytest.approx(expected, abs=0.051)
    assert emit.call_args.kwargs["audio_start_reason"] == reason


@pytest.mark.parametrize(("cancel_at", "deadline"), [(0, None), (1, None), (None, 1)])
def test_dynamic_cancel(cancel_at, deadline):
    audio, video, stop, calls, clock = setup_paths(
        lambda t: ("STARTING", False), cancel_at=cancel_at
    )
    assert not start_paths(audio, video, stop, "dynamic", clock=clock, deadline=deadline)
    assert all(name != "audio" for name, _ in calls)


def test_dynamic_fault_injection_during_wait(monkeypatch):
    fault = False

    def inject(now):
        nonlocal fault
        fault |= now >= 0.2

    audio, video, stop, calls, clock = setup_paths(
        lambda t: ("FAILED", False) if fault else ("STARTING", False)
    )
    emit = Mock()
    monkeypatch.setattr("babycam.media.diagnostics.emit", emit)
    assert start_paths(audio, video, stop, "dynamic", clock=clock, before_video_poll=inject)
    assert calls[1][1] == pytest.approx(0.2, abs=0.051)
    assert emit.call_args.kwargs["audio_start_reason"] == "video_failed"


@pytest.mark.parametrize("value", ["0", "-1", "11", ".nan", ".inf", "true", "'4'"])
def test_invalid_audio_start_timeout(tmp_path, value):
    path = tmp_path / "config.yaml"
    path.write_text(f"config_version: 1\nhealth:\n  audio_start_timeout: {value}\n")
    with pytest.raises(ConfigError):
        load_config(path)


def test_audio_start_timeout_default_and_override(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("config_version: 1\n")
    assert load_config(path).audio_start_timeout == 4
    path.write_text("config_version: 1\nhealth:\n  audio_start_timeout: 2.5\n")
    assert load_config(path).audio_start_timeout == 2.5
