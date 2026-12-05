"""Fehlerisolation mit synthetischen Quellen und echten Worker-Threads."""

import asyncio
from dataclasses import replace
from threading import Event, Thread, get_ident
from time import monotonic, sleep
from types import SimpleNamespace

import numpy as np
import pytest

from babycam.common.config import MediaConfig
from babycam.core.ipc_v3 import ResilientClient, ResilientState
from babycam.core.ipc_v4 import RecoveryClient, RecoveryState
from babycam.media.audio_domain import AudioDomain, AudioSnapshot
from babycam.media.audio_worker import AudioWorker
from babycam.media.domain_policy import decide_domains
from babycam.media.main import main
from babycam.media.media_health import HealthSnapshot
from babycam.media.recovery_runtime import run_recovery
from babycam.media.resilient_runtime import run_resilient
from babycam.media.sound_detector import SoundResult
from babycam.media.video_domain import VideoDomain


def video_status(state="MONITORING"):
    return HealthSnapshot(state, None, 0, 0, True, False, 100, 0.1)


def audio_status(state="MONITORING"):
    return AudioSnapshot(state, None, False, None, 0, 100, 0.02, 0)


@pytest.mark.parametrize(
    ("video", "audio", "state", "requests"),
    [
        ("MONITORING", "MONITORING", "MONITORING", (False, False)),
        ("MONITORING", "FAILED", "DEGRADED", (True, False)),
        ("FAILED", "MONITORING", "DEGRADED", (False, True)),
        ("FAILED", "FAILED", "FAILED", (False, False)),
        ("STARTING", "MONITORING", "STARTING", (False, False)),
        ("FAILED", "STARTING", "STARTING", (False, False)),
    ],
)
def test_domain_policy(video, audio, state, requests):
    v, a = video_status(video), audio_status(audio)
    result = decide_domains(v, a, now=10, hold_seconds=30, permitted=True)
    assert result.state == state
    assert (result.video_requested, result.audio_requested) == requests
    blocked = decide_domains(v, a, now=10, hold_seconds=30, permitted=False)
    assert not blocked.video_requested and not blocked.audio_requested


def test_normal_combined_hold():
    video = replace(video_status(), last_motion_at=4)
    audio = replace(audio_status(), last_event=8)
    result = decide_domains(video, audio, now=10, hold_seconds=30, permitted=True)
    assert result.event == "HOLD"
    assert result.hold_remaining == 28
    assert result.video_requested and result.audio_requested


def test_audio_fault_latched_without_camera():
    clock = SimpleNamespace(now=0.0)
    health = AudioDomain(clock=lambda: clock.now)
    result = SoundResult(True, True, -50, -70, -60)
    health.audio_analysis(result, 0, 0)
    assert health.snapshot().state == "MONITORING"
    assert health.snapshot().last_event == 0
    clock.now = 1.01
    failed = health.snapshot()
    assert failed.state == "FAILED"
    assert failed.reason == "audio_stale"
    assert failed.active is None and failed.last_event is None
    health.audio_analysis(result, clock.now, clock.now)
    assert health.snapshot().blocks == 1
    assert health.fault_reason == "audio_stale"


def test_audio_reset_latched():
    clock = SimpleNamespace(now=0.0)
    health = AudioDomain(clock=lambda: clock.now)
    health.audio_analysis(SoundResult(True, False, -70, -70, -60), 0, 0)
    clock.now = 0.02
    health.audio_analysis(SoundResult(False, False, -70, -70, -60), 0.02, 0.02)
    assert health.snapshot().reason == "audio_analysis_reset"


def test_known_audio_error_does_not_raise_during_new_cleanup():
    health = AudioDomain()

    def fail(*args):
        raise OSError("simulierter ALSA-Ausfall")

    audio = AudioWorker(MediaConfig().sound, health, source_factory=fail)
    audio.start()
    assert audio.failed.wait(1)
    audio.close(raise_on_failure=False)
    assert health.fault_reason == "audio_worker_error"


class FakeCamera:
    def __init__(self):
        self.owner = get_ident()

    def __enter__(self):
        assert self.owner == get_ident()
        return self

    def __exit__(self, *exc):
        assert self.owner == get_ident()


class FakeAnalysis:
    def __init__(self, camera, detector, health):
        self.health = health
        self.stop = Event()
        self.thread = Thread(target=self.run, daemon=True)

    def start(self):
        self.thread.start()

    def run(self):
        while not self.stop.is_set():
            now = monotonic()
            self.health.camera_frame(now, now)
            self.health.analysis(SimpleNamespace(initialized=True, active=False), now, now)
            self.stop.wait(0.02)

    def close(self):
        self.stop.set()
        self.thread.join(1)
        assert not self.thread.is_alive()


class FakeEncoder:
    """Simuliert die Schnittstelle, der echte StreamController prüft Metadaten."""

    def __init__(self, camera):
        self.owner = camera.owner
        self.failed = Event()
        self.index = 0

    def start(self):
        assert self.owner == get_ident()
        self.index = 0

    def read(self, timeout):
        sleep(0.02)
        frame = SimpleNamespace(
            timestamp_us=self.index * 40000, keyframe=self.index == 0, data=b"x"
        )
        self.index += 1
        return frame

    def stop(self):
        assert self.owner == get_ident()


@pytest.mark.parametrize("active_before_failure", [True, False])
def test_audio_failure_keeps_video_running(active_before_failure, caplog):
    # Der Audio-Worker meldet den Ausfall erst nach gesunder Initialisierung.
    # Bei aktivem Encoding erst nach dem ersten H.264-Frame ausfallen lassen.
    instances = []
    audio_failed_at = []

    def video_factory(config):
        domain = VideoDomain(
            config,
            camera_factory=FakeCamera,
            worker_factory=FakeAnalysis,
            encoder_factory=FakeEncoder,
        )
        instances.append(domain)
        return domain

    class Source:
        def __init__(self, *args):
            self.blocks = 0
            self.phase = np.sin(np.arange(960) * (2 * np.pi * 20 / 960))

        def __enter__(self):
            return self

        def read(self):
            sleep(0.003)
            self.blocks += 1
            if self.blocks > 180:
                snapshot = instances[0].health.snapshot()
                if not active_before_failure or snapshot.encoder_state == "ACTIVE":
                    audio_failed_at.append(snapshot)
                    raise RuntimeError("simulierter Aufnahmeausfall")
            dbfs = -40 if active_before_failure and self.blocks > 110 else -75
            return (self.phase * np.sqrt(2) * 10 ** (dbfs / 20) * 2**31).astype("<i4")

        def __exit__(self, *exc):
            pass

    def audio_factory(config, health):
        return AudioWorker(config, health, source_factory=Source)

    caplog.set_level("INFO")
    result = run_resilient(
        MediaConfig(), Event(), 1.5, video_factory=video_factory, audio_factory=audio_factory
    )
    final = instances[0].health.snapshot()
    assert result == 1
    assert len(audio_failed_at) == 1
    assert audio_failed_at[0].encoder_state == ("ACTIVE" if active_before_failure else "OFF")
    assert final.encoder_cycles == 1
    assert final.encoder_frames > audio_failed_at[0].encoder_frames + 5
    assert final.encoder_state == "OFF"
    assert "state=DEGRADED event=FALLBACK video=MONITORING" in caplog.text
    assert "audio=FAILED audio_reason=audio_worker_error" in caplog.text


def test_camera_start_error_leaves_audio_analysis_running(caplog):
    audio_instances = []

    def camera_failure():
        raise OSError("simulierter Kamera-Startfehler")

    def video_factory(config):
        return VideoDomain(config, camera_factory=camera_failure)

    class Source:
        def __init__(self, *args):
            self.data = np.arange(960, dtype="<i4") * 1000

        def __enter__(self):
            return self

        def read(self):
            sleep(0.003)
            return self.data.copy()

        def __exit__(self, *exc):
            pass

    def audio_factory(config, health):
        audio_instances.append(health)
        return AudioWorker(config, health, source_factory=Source)

    caplog.set_level("INFO")
    result = run_resilient(
        MediaConfig(), Event(), 0.9, video_factory=video_factory, audio_factory=audio_factory
    )
    assert result == 1
    assert audio_instances[0].snapshot().blocks > 150
    assert "video=FAILED video_reason=video_worker_error audio=MONITORING" in caplog.text
    assert "video_requested=False audio_requested=True" in caplog.text


def test_resilience_cli(tmp_path, monkeypatch):
    config = tmp_path / "config.yaml"
    config.write_text("config_version: 1\n", encoding="utf-8")
    calls = []

    def fake_run(config, stop, duration, *, fail_video_after):
        calls.append((duration, fail_video_after))
        return 0

    monkeypatch.setattr("babycam.media.resilient_runtime.run_resilient", fake_run)
    args = ["--config", str(config), "--duration", "10"]
    assert main(args + ["--lab-resilience", "--lab-fail-video-after", "5"]) == 0
    assert calls == [(10, 5)]
    for extra in (
        ["--lab-av", "--lab-fail-video-after", "5"],
        ["--lab-resilience", "--lab-fail-video-after", "11"],
        ["--lab-resilience", "--ipc-socket", "/tmp/media.sock"],
    ):
        with pytest.raises(SystemExit) as exc:
            main(args + extra)
        assert exc.value.code == 2


def test_video_failure_during_encoding_keeps_audio_running(caplog):
    video_instances = []
    audio_instances = []

    def video_factory(config):
        domain = VideoDomain(
            config,
            camera_factory=FakeCamera,
            worker_factory=FakeAnalysis,
            encoder_factory=FakeEncoder,
        )
        video_instances.append(domain)
        return domain

    class Source:
        def __init__(self, *args):
            self.blocks = 0
            self.phase = np.sin(np.arange(960) * (2 * np.pi * 20 / 960))

        def __enter__(self):
            return self

        def read(self):
            sleep(0.003)
            self.blocks += 1
            dbfs = -40 if self.blocks > 110 else -75
            return (self.phase * np.sqrt(2) * 10 ** (dbfs / 20) * 2**31).astype("<i4")

        def __exit__(self, *exc):
            pass

    def audio_factory(config, health):
        audio_instances.append(health)
        return AudioWorker(config, health, source_factory=Source)

    caplog.set_level("INFO")
    result = run_resilient(
        MediaConfig(),
        Event(),
        1.5,
        fail_video_after=0.9,
        video_factory=video_factory,
        audio_factory=audio_factory,
    )
    final = video_instances[0].health.snapshot()
    assert result == 1
    assert final.encoder_cycles == 1
    assert final.encoder_frames > 0
    assert final.encoder_state == "OFF"
    assert final.reason == "lab_injected_video_fault"
    assert audio_instances[0].snapshot().state == "MONITORING"
    assert audio_instances[0].snapshot().blocks > 300
    assert "video=FAILED video_reason=lab_injected_video_fault audio=MONITORING" in caplog.text
    assert "video_requested=False audio_requested=True" in caplog.text


def test_both_fail_no_encoding(caplog):
    def fail(*args):
        raise OSError("simulierter Startfehler")

    def video_factory(config):
        return VideoDomain(config, camera_factory=fail)

    def audio_factory(config, health):
        return AudioWorker(config, health, source_factory=fail)

    caplog.set_level("INFO")
    assert (
        run_resilient(
            MediaConfig(), Event(), 1, video_factory=video_factory, audio_factory=audio_factory
        )
        == 1
    )
    assert "state=FAILED event=UNAVAILABLE" in caplog.text
    assert "video_requested=False audio_requested=False" in caplog.text


@pytest.mark.parametrize("active_before_failure", [False, True])
def test_v3_runtime_fault_and_reconnect(tmp_path, caplog, active_before_failure):
    directory = tmp_path / "ipc"
    directory.mkdir(mode=0o700)
    path = directory / "media.sock"
    stop = Event()
    fail_audio = Event()
    sound = Event()
    instances = []
    outcomes = []

    def video_factory(config):
        domain = VideoDomain(
            config,
            camera_factory=FakeCamera,
            worker_factory=FakeAnalysis,
            encoder_factory=FakeEncoder,
        )
        instances.append(domain)
        return domain

    class Source:
        def __init__(self, *args):
            self.data = np.arange(960, dtype="<i4") * 1000
            phase = np.sin(np.arange(960) * (2 * np.pi * 20 / 960))
            self.loud = (phase * np.sqrt(2) * 0.01 * 2**31).astype("<i4")

        def __enter__(self):
            return self

        def read(self):
            sleep(0.003)
            if fail_audio.is_set():
                raise RuntimeError("simulierter ALSA-EOF")
            return (self.loud if sound.is_set() else self.data).copy()

        def __exit__(self, *exc):
            pass

    def audio_factory(config, health):
        return AudioWorker(config, health, source_factory=Source)

    def runtime():
        outcomes.append(
            run_resilient(
                MediaConfig(),
                stop,
                8,
                ipc_socket=path,
                video_factory=video_factory,
                audio_factory=audio_factory,
            )
        )

    async def until(predicate):
        deadline = monotonic() + 2
        while not predicate() and monotonic() < deadline:
            await asyncio.sleep(0.01)
        assert predicate()

    async def run():
        client = ResilientClient(path)
        state = ResilientState(30)

        async def step():
            decision = state.decision(monotonic())
            data = await client.exchange(decision.video_requested, decision.audio_requested)
            state.update(data)
            return state.decision(monotonic())

        async def exchange_until(predicate):
            deadline = monotonic() + 2
            while monotonic() < deadline:
                if predicate(await step()):
                    return
                await asyncio.sleep(0.05)
            pytest.fail("IPC-v3-Zielzustand nicht erreicht")

        await until(path.exists)
        deadline = monotonic() + 1
        while True:
            try:
                await client.connect()
                break
            except OSError:
                if monotonic() >= deadline:
                    raise
                await asyncio.sleep(0.02)
        try:
            await exchange_until(lambda d: d.state == "MONITORING")
            assert instances[0].health.snapshot().encoder_state == "OFF"
            if active_before_failure:
                sound.set()
                await exchange_until(
                    lambda d: instances[0].health.snapshot().encoder_state == "ACTIVE"
                )
            before_fault = instances[0].health.snapshot()
            fail_audio.set()
            await exchange_until(
                lambda d: (
                    d.state == "DEGRADED"
                    and instances[0].health.snapshot().encoder_state == "ACTIVE"
                )
            )
            before = instances[0].health.snapshot()
            assert before.encoder_cycles == 1
            if active_before_failure:
                assert before_fault.encoder_cycles == before.encoder_cycles
                assert before.encoder_frames >= before_fault.encoder_frames
            await exchange_until(
                lambda d: (
                    d.video_requested
                    and instances[0].health.snapshot().encoder_frames > before.encoder_frames + 5
                )
            )
            assert instances[0].health.snapshot().encoder_cycles == 1
            await client.close()
            await until(lambda: instances[0].health.snapshot().encoder_state == "OFF")
            # Rückfall darf bei getrenntem Core nicht eigenständig wieder starten.
            await asyncio.sleep(0.15)
            assert instances[0].health.snapshot().encoder_cycles == 1
            await client.connect()
            state.reset()
            await exchange_until(
                lambda d: (
                    d.state == "DEGRADED"
                    and instances[0].health.snapshot().encoder_state == "ACTIVE"
                )
            )
            assert instances[0].health.snapshot().encoder_cycles == 2
        finally:
            await client.close()

    caplog.set_level("INFO")
    thread = Thread(target=runtime, daemon=True)
    thread.start()
    try:
        asyncio.run(run())
    finally:
        stop.set()
        thread.join(8)
    assert not thread.is_alive()
    assert outcomes == [1]
    assert instances[0].health.snapshot().encoder_state == "OFF"
    assert "audio=FAILED audio_reason=audio_worker_error" in caplog.text


@pytest.mark.parametrize("diagnostics", [False, True])
@pytest.mark.parametrize("failed_name", ["audio", "video"])
def test_recovery_runtime_preserves_other_path(tmp_path, failed_name, caplog, diagnostics):
    directory = tmp_path / "ipc"
    directory.mkdir(mode=0o700)
    path = directory / "media.sock"
    stop = Event()
    loud = Event()
    fail_audio = Event()
    videos = []
    audios = []
    outcomes = []

    def video_factory(config):
        domain = VideoDomain(
            config,
            camera_factory=FakeCamera,
            worker_factory=FakeAnalysis,
            encoder_factory=FakeEncoder,
        )
        videos.append(domain)
        return domain

    class Source:
        def __init__(self, *args):
            self.generation = len(audios)
            self.phase = np.sin(np.arange(960) * (2 * np.pi * 20 / 960))

        def __enter__(self):
            return self

        def read(self):
            sleep(0.003)
            if self.generation == 1 and fail_audio.is_set():
                raise RuntimeError("simulierter ALSA-EOF")
            dbfs = -40 if loud.is_set() else -75
            return (self.phase * np.sqrt(2) * 10 ** (dbfs / 20) * 2**31).astype("<i4")

        def __exit__(self, *exc):
            pass

    def audio_factory(config, health):
        if not audios:
            # Standardstart erst nach echter Analyse, nicht nur nach Kameraöffnung.
            snapshot = videos[0].health.snapshot()
            assert snapshot.state == "MONITORING"
            assert snapshot.initialized and snapshot.samples > 0
        audios.append(health)
        return AudioWorker(config, health, source_factory=Source)

    def runtime():
        outcomes.append(
            run_recovery(
                MediaConfig(),
                stop,
                10,
                ipc_socket=path,
                video_factory=video_factory,
                audio_factory=audio_factory,
                diagnostics=diagnostics,
            )
        )

    async def run():
        client = RecoveryClient(path)
        state = RecoveryState(30)

        async def until(predicate, seconds=4):
            deadline = monotonic() + seconds
            while monotonic() < deadline:
                decision = state.decision(monotonic())
                data = await client.exchange(
                    decision.video_requested, decision.audio_requested, *state.generations()
                )
                state.update(data)
                if predicate(data, state.decision(monotonic())):
                    return data
                await asyncio.sleep(0.05)
            pytest.fail("Recovery-Zielzustand nicht erreicht")

        deadline = monotonic() + 2
        while not path.exists() and monotonic() < deadline:
            await asyncio.sleep(0.01)
        while True:
            try:
                await client.connect()
                break
            except OSError:
                if monotonic() >= deadline:
                    raise
                await asyncio.sleep(0.02)
        try:
            await until(lambda data, d: d.state == "MONITORING")
            loud.set()
            before = await until(lambda data, d: data["video"]["encoder_state"] == "ACTIVE")
            loud.clear()
            if failed_name == "audio":
                fail_audio.set()
            else:
                videos[0].health.fail("lab_injected_video_fault")
            await until(lambda data, d: d.state == "DEGRADED")
            recovered = await until(
                lambda data, d: (
                    d.state == "MONITORING"
                    and data[failed_name]["generation"] == 2
                    and data["video"]["encoder_state"] == "ACTIVE"
                ),
                seconds=5,
            )
            assert state.decision(monotonic()).video_requested
            assert state.decision(monotonic()).audio_requested
            if failed_name == "audio":
                assert len(videos) == 1 and len(audios) == 2
                assert recovered["video"]["encoder_cycles"] == before["video"]["encoder_cycles"]
                assert recovered["video"]["encoder_frames"] > before["video"]["encoder_frames"]
                assert recovered["video"]["generation"] == 1
            else:
                assert len(videos) == 2 and len(audios) == 1
                assert recovered["audio"]["generation"] == 1
                assert recovered["audio"]["blocks"] > before["audio"]["blocks"]
                assert videos[0].finished and videos[0].cleanup_safe.is_set()
        finally:
            await client.close()

    caplog.set_level("INFO")
    thread = Thread(target=runtime, daemon=True)
    thread.start()
    try:
        asyncio.run(run())
    finally:
        stop.set()
        thread.join(10)
    assert not thread.is_alive()
    assert outcomes == [1]
    assert caplog.text.count('"kind": "startup"') == 1
    assert '"audio_start_reason": "motion_healthy"' in caplog.text
    assert ('"kind": "resources"' in caplog.text) is diagnostics
    assert ('"stage": "restart"' in caplog.text) is diagnostics
    assert ('"stage": "final"' in caplog.text) is diagnostics
