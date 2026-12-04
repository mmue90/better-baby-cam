"""AV-Labortests mit synthetischen Daten und echten lokalen Unix-Sockets."""

import asyncio
from dataclasses import replace
from threading import Event
from time import monotonic
from types import SimpleNamespace

import numpy as np
import pytest

from babycam.common.config import ConfigError, SoundConfig, load_config
from babycam.common.protocol import AV_VERSION, validate_status
from babycam.core.ipc_client import IpcClient
from babycam.core.main import main as core_main
from babycam.core.main import run_core
from babycam.core.state_manager import StateManager
from babycam.media.audio_worker import AudioWorker
from babycam.media.ipc_server import IpcServer, MediaBridge
from babycam.media.main import main as media_main
from babycam.media.media_health import HealthSnapshot, MediaHealth
from babycam.media.sound_detector import SoundResult


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def audio_result(active=False, initialized=True):
    return SoundResult(initialized, active, -50 if active else -70, -70, -60)


def healthy_av(clock):
    health = MediaHealth(clock=clock, audio_required=True)
    for i in range(101):
        clock.now = i * 0.02
        health.camera_frame(clock.now)
        health.analysis(SimpleNamespace(initialized=True, active=False), clock.now, clock.now)
        health.audio_analysis(audio_result(initialized=i == 100), clock.now, clock.now)
    return health


def test_both_analyses_required():
    clock = Clock()
    health = MediaHealth(clock=clock, audio_required=True)
    health.analysis(SimpleNamespace(initialized=True, active=True), 0, 0)
    assert health.snapshot().state == "STARTING"
    assert health.snapshot().motion_active is None
    health.audio_analysis(audio_result(initialized=False), 0, 0)
    assert health.snapshot().sound_active is None
    clock.now = 0.02
    health.audio_analysis(audio_result(active=True), 0.02, 0.02)
    assert health.snapshot().state == "MONITORING"
    assert health.snapshot().sound_active is True


def test_audio_stale_latches_with_fresh_camera():
    clock = Clock()
    health = healthy_av(clock)
    for i in range(1, 7):
        clock.now = 2 + i * 0.2
        health.camera_frame(clock.now)
        health.analysis(SimpleNamespace(initialized=True, active=False), clock.now, clock.now)
    snapshot = health.snapshot()
    assert snapshot.state == "FAILED"
    assert snapshot.reason == "audio_stale"
    assert snapshot.sound_active is None
    assert snapshot.motion_active is None
    health.audio_analysis(audio_result(), clock.now, clock.now)
    assert health.snapshot().state == "FAILED"


def test_audio_gap_and_reset_latched():
    clock = Clock()
    health = healthy_av(clock)
    clock.now = 3.01
    health.audio_analysis(audio_result(), clock.now, clock.now)
    assert health.snapshot().reason == "audio_analysis_gap"
    clock = Clock()
    health = healthy_av(clock)
    clock.now = 2.02
    health.audio_analysis(audio_result(initialized=False), clock.now, clock.now)
    assert health.snapshot().reason == "audio_analysis_reset"


def test_short_sound_retained_and_combined_hold():
    clock = Clock()
    health = healthy_av(clock)
    bridge = MediaBridge(clock, version=AV_VERSION)
    epoch = bridge.connect()
    state = StateManager(30)
    clock.now = 2.02
    health.audio_analysis(audio_result(active=True), clock.now, clock.now)
    clock.now = 2.04
    health.audio_analysis(audio_result(), clock.now, clock.now)
    bridge.publish(health.snapshot())
    status = bridge.exchange(epoch, False)
    validate_status(status, clock.now, version=AV_VERSION)
    assert status["last_sound_at"] == 2.02
    state.update(status)
    assert state.decision(clock.now).state == "HOLD"
    assert state.decision(clock.now).hold_remaining == pytest.approx(29.98)
    clock.now = 2.2
    health.analysis(SimpleNamespace(initialized=True, active=True), clock.now, clock.now)
    bridge.publish(health.snapshot())
    state.update(bridge.exchange(epoch, True))
    assert state.decision(clock.now).state == "ACTIVE"
    assert state.decision(clock.now).hold_remaining == 30
    clock.now = 2.3
    health.analysis(SimpleNamespace(initialized=True, active=False), clock.now, clock.now)
    bridge.publish(health.snapshot())
    state.update(bridge.exchange(epoch, True))
    assert state.decision(clock.now).hold_remaining == pytest.approx(29.9)


@pytest.mark.parametrize(
    "change",
    [
        {"audio_initialized": False},
        {"sound_active": None},
        {"audio_age": 1.01},
        {"audio_blocks": 100},
        {"audio_blocks": True},
        {"last_sound_at": 3},
        {"sound_active": True, "last_sound_at": None},
    ],
)
def test_invalid_audio_status(change):
    clock = Clock()
    health = healthy_av(clock)
    bridge = MediaBridge(clock, version=AV_VERSION)
    bridge.publish(health.snapshot())
    status = bridge.exchange(bridge.connect(), False)
    with pytest.raises(ValueError):
        validate_status({**status, **change}, clock.now, version=AV_VERSION)


def test_audio_status_expiry_revokes_both_sides():
    clock = Clock()
    health = healthy_av(clock)
    bridge = MediaBridge(clock, version=AV_VERSION)
    bridge.publish(replace(health.snapshot(), audio_age=0.8, sound_active=True, last_sound_at=2))
    epoch = bridge.connect()
    state = StateManager(30)
    state.update(bridge.exchange(epoch, False))
    assert state.decision(clock.now).encoding_requested
    bridge.exchange(epoch, True)
    assert bridge.desired()[1]
    clock.now = 2.21
    assert not bridge.desired()[1]
    assert not state.decision(clock.now).encoding_requested
    assert state.status is None


def test_v2_socket_and_no_downgrade(tmp_path):
    path = tmp_path / "ipc"
    path.mkdir(mode=0o700)
    bridge = MediaBridge(version=AV_VERSION)
    health = MediaHealth(audio_required=True)
    bridge.publish(health.snapshot())
    server = IpcServer(path / "media.sock", bridge)
    server.start()

    async def run():
        old = IpcClient(server.path)
        new = IpcClient(server.path, version=AV_VERSION)
        try:
            await old.connect()
            with pytest.raises((EOFError, OSError)):
                await old.exchange()
            await old.close()
            await asyncio.sleep(0.05)
            await new.connect()
            status = await new.exchange()
            assert status["state"] == "STARTING"
            assert status["sound_active"] is None
            await new.exchange(True)
            assert not bridge.desired()[1]
        finally:
            await new.close()
            await old.close()

    try:
        asyncio.run(run())
    finally:
        server.close()


def test_worker_reports_real_analysis_and_closes():
    health = MediaHealth(audio_required=True)
    entered = Event()
    release = Event()
    closed = Event()

    class Source:
        def __init__(self, device, channel):
            self.blocks = 0

        def __enter__(self):
            return self

        def read(self):
            self.blocks += 1
            if self.blocks > 101:
                entered.set()
                if not release.wait(2):
                    raise TimeoutError("Testquelle blockiert")
            return np.arange(960, dtype="<i4") * 1000

        def __exit__(self, *exc):
            closed.set()

    worker = AudioWorker(SoundConfig(), health, source_factory=Source)
    worker.start()
    try:
        assert entered.wait(1)
        snapshot = health.snapshot()
        assert snapshot.audio_blocks == 101
        assert snapshot.audio_initialized
        assert snapshot.state == "STARTING"
    finally:
        release.set()
        worker.close()
    assert closed.is_set()


def test_worker_failure_is_latched():
    health = MediaHealth(audio_required=True)

    def fail(*args):
        raise OSError("simulierter ALSA-Ausfall")

    worker = AudioWorker(SoundConfig(), health, source_factory=fail)
    worker.start()
    assert worker.failed.wait(1)
    assert health.snapshot().reason == "audio_worker_error"
    with pytest.raises(RuntimeError, match="Audio-Worker fehlgeschlagen"):
        worker.close()


def test_sound_config(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("config_version: 1\n", encoding="utf-8")
    assert load_config(path).sound == SoundConfig()
    path.write_text(
        "config_version: 1\nsound_detection: {absolute_dbfs: -65, channel: 1}\n",
        encoding="utf-8",
    )
    assert load_config(path).sound.absolute_dbfs == -65
    assert load_config(path).sound.channel == 1
    for extra in ("device: default", "channel: true", "absolute_dbfs: .nan"):
        path.write_text(f"config_version: 1\nsound_detection: {{{extra}}}\n", encoding="utf-8")
        with pytest.raises(ConfigError):
            load_config(path)


def test_core_sound_only_over_real_socket(tmp_path):
    path = tmp_path / "ipc"
    path.mkdir(mode=0o700)
    bridge = MediaBridge(version=AV_VERSION)
    server = IpcServer(path / "media.sock", bridge)
    stop = Event()

    def publish(active, last=None):
        bridge.publish(
            HealthSnapshot(
                "MONITORING",
                None,
                0.01,
                0.01,
                True,
                False,
                100,
                0.1,
                audio_required=True,
                audio_initialized=True,
                sound_active=active,
                last_sound_at=last,
                audio_age=0.01,
                audio_blocks=150,
            )
        )

    async def until(predicate):
        deadline = monotonic() + 2
        while not predicate() and monotonic() < deadline:
            await asyncio.sleep(0.01)
        assert predicate()

    async def run():
        task = asyncio.create_task(
            run_core(SimpleNamespace(hold_seconds=0.4), server.path, stop, av=True)
        )
        try:
            await until(lambda: bridge.desired()[2] == "CONNECTED")
            assert not bridge.desired()[1]
            last = monotonic()
            publish(True, last)
            await until(lambda: bridge.desired()[1])
            publish(False, last)
            await until(lambda: not bridge.desired()[1])
            publish(False, last)
        finally:
            stop.set()
            assert await asyncio.wait_for(task, 4) == 0

    publish(False)
    server.start()
    try:
        asyncio.run(run())
    finally:
        server.close()


def test_explicit_av_cli(tmp_path, monkeypatch):
    config = tmp_path / "config.yaml"
    config.write_text("config_version: 1\n", encoding="utf-8")
    calls = []

    def fake_media(config, stop, duration, *, ipc_socket, av):
        calls.append(("media", ipc_socket, av, config.sound.absolute_dbfs))
        return 0

    async def fake_core(config, path, stop, duration, *, av):
        calls.append(("core", path, av, config.sound.absolute_dbfs))
        return 0

    monkeypatch.setattr("babycam.media.main.run_monitor", fake_media)
    monkeypatch.setattr("babycam.core.main.run_core", fake_core)
    args = ["--lab-av", "--config", str(config), "--ipc-socket", "/tmp/test.sock"]
    assert media_main(args) == 0
    assert core_main(args) == 0
    assert calls == [
        ("media", "/tmp/test.sock", True, -60),
        ("core", "/tmp/test.sock", True, -60),
    ]
