"""I2 ohne Geräte und ohne systemd als Prozessmanager."""

import asyncio
import socket
from threading import Event
from time import monotonic

import pytest

from babycam import local_service as service
from babycam.common.config import MediaConfig
from babycam.common.protocol_v5 import ANALYSES, ENCODERS, NAMES
from babycam.core import control_status


def snapshot(now, count=1, generation=1):
    records = {}
    for name in NAMES:
        off = name in ENCODERS
        records[name] = dict(
            generation=[generation, 1],
            state="OFF" if off else "HEALTHY",
            reason=None,
            observed_at=now,
            state_since=now,
            progress_at=None if off else now,
            count=0 if off else count,
            active=False if name in ANALYSES else None,
            last_event_at=None,
        )
    return {"published_at": now, "components": records}


@pytest.mark.parametrize("name", service.LOCAL)
def test_progress(monkeypatch, name):
    sent = []
    monkeypatch.setattr(service, "notify", sent.append)
    progress = service.Progress()
    progress.update(snapshot(1), 1)
    stalled = snapshot(2, 2)
    stalled["components"][name]["count"] = 1
    progress.update(stalled, 2)
    assert not progress.ready
    progress.update(snapshot(3, 3), 3)
    assert sent[-1] == "READY=1\nWATCHDOG=1"
    progress.update(snapshot(4, 4, 2), 4)
    progress.update(snapshot(5, 5, 2), 7)
    progress.update(snapshot(8, 8, 2), 8)
    assert not sent.count("WATCHDOG=1")
    progress.update(snapshot(9, 9, 2), 9)
    assert sent.count("WATCHDOG=1") == 1
    invalid = snapshot(10, 10, 2)
    invalid["components"]["opus"]["state"] = "ACTIVE"
    with pytest.raises(RuntimeError):
        progress.update(invalid, 10)


@pytest.mark.parametrize("request_pair", [((1, 1), None), (None, (1, 1))])
def test_monitor_denies_grant(request_pair):
    bridge = service.MonitorBridge()
    bridge.publish(snapshot(monotonic()))
    epoch = bridge.connect()
    status = bridge.exchange(epoch, (None, None))
    assert status["granted"] == {"video": None, "audio": None}
    with pytest.raises(ValueError):
        bridge.exchange(epoch, request_pair)
    assert bridge.desired()[1:] == (None, None, "DISCONNECTED")


def test_notify(tmp_path, monkeypatch):
    address = str(tmp_path / "notify")
    monkeypatch.setenv("NOTIFY_SOCKET", address)
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as receiver:
        receiver.bind(address)
        receiver.settimeout(1)
        service.notify("WATCHDOG=1")
        assert receiver.recv(128) == b"WATCHDOG=1"


def test_long_media_loss_and_core_stop(tmp_path, monkeypatch):
    tmp_path.chmod(0o700)
    path = tmp_path / "state.json"
    monkeypatch.setattr(service, "DEFAULT_SOCKET", tmp_path / "missing.sock")
    monkeypatch.setattr(service, "Publisher", lambda: control_status.Publisher(path))
    monkeypatch.delenv("NOTIFY_SOCKET", raising=False)

    async def exercise():
        task = asyncio.create_task(service.run_core(MediaConfig(), Event(), service.Progress()))
        try:
            # Bis weit in die zweisekündigen Wiederholungsintervalle hinein prüfen.
            for _ in range(56):
                await asyncio.sleep(0.1)
                assert not task.done()
                data = control_status.snapshot(path)
                assert data["supervision"] == "IPC_LOST"
                assert not data["health"]["camera"]
        finally:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        await asyncio.sleep(1.1)
        assert control_status.snapshot(path)["supervision"] == "CORE_UNAVAILABLE"

    asyncio.run(exercise())


def test_core_reconnect(tmp_path, monkeypatch):
    path = tmp_path / "media.sock"
    status_path = tmp_path / "state.json"
    monkeypatch.setattr(service, "Publisher", lambda: control_status.Publisher(status_path))
    tmp_path.chmod(0o700)
    monkeypatch.setattr(service, "DEFAULT_SOCKET", path)
    monkeypatch.delenv("NOTIFY_SOCKET", raising=False)
    progress = service.Progress()
    stop = Event()

    async def wait_for(predicate):
        async with asyncio.timeout(4):
            while not predicate():
                await asyncio.sleep(0.01)

    async def exercise():
        task = asyncio.create_task(service.run_core(MediaConfig(), stop, progress))
        try:
            for _ in range(2):
                await wait_for(lambda: progress.last == "IPC getrennt oder ungültig")
                assert progress.previous is None
                bridge = service.MonitorBridge()
                bridge.publish(snapshot(monotonic()))
                server = service.IpcServer(path, bridge)
                server.start()
                try:
                    await wait_for(lambda: progress.previous is not None)
                    assert bridge.desired()[1:3] == (None, None)
                    await asyncio.sleep(0.5)
                    assert control_status.snapshot(status_path)["supervision"] in (
                        "VERIFYING",
                        "MEDIA_UNHEALTHY",
                    )
                finally:
                    server.close()
                assert not path.exists()
        finally:
            stop.set()
            await task

    asyncio.run(exercise())


def test_local_ready_during_preparation_failure(monkeypatch):
    sent = []
    monkeypatch.setattr(service, "notify", sent.append)
    progress = service.Progress()
    for i, reason in enumerate(("opus_idle", "opus_preparing", "opus_prepare_timeout"), 1):
        status = snapshot(i, i)
        status["components"]["opus"].update(state="UNAVAILABLE", reason=reason, generation=None)
        progress.update(status, i)
    assert progress.monitoring
    assert sent[-2:] == ["READY=1\nWATCHDOG=1", "WATCHDOG=1"]
    stalled = snapshot(4, 4)
    stalled["components"]["motion"]["progress_at"] = 3
    progress.update(stalled, 4)
    assert not progress.monitoring


def test_lazy_retry_without_parallel_initialization():
    jobs = []
    now = 0

    class Job:
        reason = "opus_prepare_timeout"
        alive = True

        def __init__(self, prepare, *, clock):
            jobs.append(self)
            self.thread = self

        def is_alive(self):
            return self.alive

        def poll(self, *, start_allowed):
            return "FAILED" if len(jobs) == 1 else "READY"

        def close(self):
            assert not self.alive

    preparation = service.LocalPreparation(None, clock=lambda: now, factory=Job)
    assert preparation.poll(start_allowed=True) == "IDLE"
    preparation.request()
    assert preparation.poll(start_allowed=False) == "IDLE"
    assert not jobs
    assert preparation.poll(start_allowed=True) == "FAILED"
    now = 3
    assert preparation.poll(start_allowed=True) == "FAILED"
    assert len(jobs) == 1
    jobs[0].alive = False
    assert preparation.poll(start_allowed=True) == "READY"
    assert len(jobs) == 2


def test_retry_limit():
    now = 0

    class Failed:
        thread = None
        reason = "opus_prepare_thread_error"

        def __init__(self, prepare, *, clock):
            pass

        def poll(self, *, start_allowed):
            return "FAILED"

        def close(self):
            pass

    preparation = service.LocalPreparation(None, clock=lambda: now, factory=Failed)
    preparation.request()
    for timestamp, expected in ((0, 1), (1, 1), (2, 2), (5, 2), (6, 3), (60, 3)):
        now = timestamp
        assert preparation.poll(start_allowed=True) == "FAILED"
        assert preparation.attempt == expected


def test_core_watchdog_independent_of_supervision(monkeypatch, caplog):
    sent = []
    monkeypatch.setattr(service, "notify", sent.append)
    caplog.set_level("INFO")
    progress = service.Progress(core=True)
    health = service.CoreHealth(0)
    progress.update(snapshot(1), 1)
    health.complete(progress, True, 1)
    assert not health.ready
    progress.update(snapshot(2, 2), 2)
    health.complete(progress, True, 2)
    assert health.ready and health.state == "MONITORING"
    progress.reset("IPC getrennt oder ungültig")
    for now in range(3, 18):
        health.complete(progress, False, now)
    assert health.state == "IPC_LOST" and health.interruptions == 1
    assert sent.count("WATCHDOG=1") == 15
    broken = snapshot(18)
    broken["components"]["motion"]["state"] = "FAILED"
    progress.update(broken, 18)
    health.complete(progress, True, 18)
    assert health.state == "MEDIA_UNHEALTHY"
    progress.update(snapshot(19), 19)
    health.complete(progress, True, 19)
    assert health.state == "VERIFYING" and health.outage == 3
    progress.update(snapshot(20, 2), 20)
    health.complete(progress, True, 20)
    assert health.state == "MONITORING" and health.outage is None
    assert "outage_end id=1 duration_s=17.000" in caplog.text
    assert "interruptions=1" in sent[-2]


def test_core_without_initial_connection(monkeypatch):
    sent = []
    monkeypatch.setattr(service, "notify", sent.append)
    progress = service.Progress(core=True)
    health = service.CoreHealth(0)
    health.complete(progress, False, 5)
    assert health.ready and not progress.monitoring
    assert sent == ["STATUS=IPC_LOST interruptions=1", "READY=1\nWATCHDOG=1"]


def test_detector_events_over_real_socket(tmp_path, caplog):
    import numpy as np

    from babycam.core.local_events import LocalEvents
    from babycam.media.event_trace import DetectorTrace
    from babycam.media.motion_detector import MotionDetector
    from babycam.media.sound_detector import SoundDetector

    caplog.set_level("INFO")
    motion = MotionDetector()
    vox = SoundDetector()
    frame = np.zeros((240, 320), dtype=np.uint8)
    block = np.zeros(960, dtype="<i4")
    for index in range(120):
        vox.update(block)
        if index % 5 == 0:
            motion.update(frame, index / 50)
    block[::2] = 2**30
    frame[:80] = 200
    for index in range(120, 140):
        sound = vox.update(block)
        if index % 5 == 0:
            movement = motion.update(frame, index / 50)
    assert sound.active and movement.active
    DetectorTrace("motion", motion, 0).observe(movement, 1)
    DetectorTrace("vox", vox, 0).observe(sound, 1)
    assert "peak_dbfs=" in caplog.text and "temporal_max=" in caplog.text

    tmp_path.chmod(0o700)
    path = tmp_path / "trace.sock"
    bridge = service.MonitorBridge()
    server = service.IpcServer(path, bridge)

    async def verify():
        client = service.ComponentClient(path)
        await client.connect()
        try:
            now = monotonic()
            data = snapshot(now)
            for name, result in (("motion", movement), ("vox", sound)):
                data["components"][name].update(active=result.active, last_event_at=now)
            bridge.publish(data)
            status = await client.exchange()
            state = service.ComponentState(30)
            state.update(status, monotonic())
            events = LocalEvents(30, now - 1)
            events.update(status["components"], monotonic(), monitoring=True)
            assert events.current.state == "ACTIVE"
            assert events.sources == {"motion", "vox"}
            assert bridge.desired()[1:3] == (None, None)
        finally:
            await client.close()

    server.start()
    try:
        asyncio.run(verify())
    finally:
        server.close()
