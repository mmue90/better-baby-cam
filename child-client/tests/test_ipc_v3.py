"""IPC-v3-Schema, Freigaben, Zustandsabgleich und echte Unix-Sockets."""

import asyncio
from copy import deepcopy
from dataclasses import replace
from threading import Event
from time import monotonic
from types import SimpleNamespace

import pytest

from babycam.common.protocol_v3 import pack_status, request, validate_request, validate_status
from babycam.core.ipc_client import IpcClient
from babycam.core.ipc_v3 import ResilientClient, ResilientState, run_core_v3
from babycam.media.audio_domain import AudioSnapshot
from babycam.media.ipc_server import IpcServer
from babycam.media.ipc_v3_bridge import ResilientBridge
from babycam.media.media_health import HealthSnapshot


def video():
    return HealthSnapshot("MONITORING", None, 0.01, 0.02, True, False, 120, 0.1)


def audio():
    return AudioSnapshot("MONITORING", None, False, None, 0.01, 600, 0.02, 0)


def status(now=10):
    return pack_status(video(), audio(), now, now, now)


def failed(path):
    if isinstance(path, HealthSnapshot):
        return replace(path, state="FAILED", reason="video_fault", motion_active=None)
    return replace(path, state="FAILED", reason="audio_fault", active=None)


@pytest.mark.parametrize(
    "change",
    [
        {"version": 2},
        {"version": True},
        {"request_id": 2},
        {"video_requested": 0},
        {"video_requested": True},
        {"audio_requested": True},
        {"extra": 0},
    ],
)
def test_first_request_strict(change):
    with pytest.raises(ValueError):
        validate_request({**request(1), **change}, 1)


def test_separate_requests():
    assert validate_request(request(1), 1) == (False, False)
    assert validate_request(request(2, True, False), 2) == (True, False)
    assert validate_request(request(3, False, True), 3) == (False, True)


@pytest.mark.parametrize(
    ("name", "change"),
    [
        ("video", {"camera_age": None}),
        ("video", {"analysis_age": -1}),
        ("video", {"observed_at": 11}),
        ("video", {"motion_active": True}),
        ("video", {"encoder_state": "ACTIVE"}),
        ("audio", {"blocks": 100}),
        ("audio", {"generation": 2}),
        ("audio", {"active": 0}),
        ("audio", {"age": float("nan")}),
        ("audio", {"state": "FAILED", "reason": "fault"}),
        ("audio", {"extra": 1}),
    ],
)
def test_invalid_status(name, change):
    data = status()
    data[name].update(change)
    with pytest.raises(ValueError):
        validate_status(data, 10)


def test_global_stale_rejects():
    with pytest.raises(ValueError):
        validate_status(status(), 11.01)


def test_core_independent_freshness_and_fallback():
    state = ResilientState(30)
    data = status()
    data["audio"]["age"] = 0.95
    state.update(validate_status(data, 10))
    assert state.decision(10).state == "MONITORING"
    decision = state.decision(10.06)
    assert decision.state == "DEGRADED"
    assert (decision.video_requested, decision.audio_requested) == (True, False)
    decision = state.decision(10.4)
    assert decision.state == "FAILED"
    assert not decision.video_requested and not decision.audio_requested
    assert state.decision(11.01).state == "UNKNOWN"


def test_core_rejects_progress_regression():
    state = ResilientState(30)
    old = status()
    state.update(old)
    new = deepcopy(old)
    new["audio"]["blocks"] -= 1
    with pytest.raises(ValueError):
        state.update(new)
    new = deepcopy(old)
    new["video"]["encoder_cycles"] = 1
    new["video"]["encoder_frames"] = 10
    state.update(new)
    new = deepcopy(new)
    new["video"]["encoder_frames"] = 9
    with pytest.raises(ValueError):
        state.update(new)
    state.reset()
    assert state.decision(10).state == "UNKNOWN"


def test_core_hold_and_fault_removes_old_event():
    state = ResilientState(30)
    data = status()
    data["audio"]["last_event"] = 8
    state.update(data)
    assert state.decision(10).hold_remaining == 28
    data = pack_status(video(), failed(audio()), 10, 10, 10)
    state.update(data)
    decision = state.decision(10)
    assert decision.state == "DEGRADED"
    assert decision.event == "FALLBACK"
    assert decision.video_requested and not decision.audio_requested


def test_bridge_reconnect_barrier_and_lease():
    clock = SimpleNamespace(now=10.0)
    bridge = ResilientBridge(lambda: clock.now)
    bridge.publish(video(), audio(), 10, 10)
    epoch = bridge.connect()
    with pytest.raises(ValueError):
        bridge.exchange(epoch, (True, False))
    bridge.exchange(epoch, (False, False))
    bridge.exchange(epoch, (True, True))
    assert bridge.desired()[1:3] == (False, True)
    bridge.ack_video_off(epoch)
    bridge.exchange(epoch, (True, True))
    assert bridge.desired()[1:3] == (True, True)
    new = bridge.connect()
    bridge.disconnect(epoch)
    bridge.ack_video_off(epoch)
    bridge.exchange(new, (False, False))
    bridge.exchange(new, (True, True))
    assert bridge.desired()[1:3] == (False, True)
    bridge.ack_video_off(new)
    bridge.exchange(new, (True, True))
    assert bridge.desired()[1:3] == (True, True)
    clock.now = 13
    bridge.publish(video(), audio(), 13, 13)
    assert bridge.desired() == (new, False, False, "EXPIRED")
    with pytest.raises(ValueError, match="Lease"):
        bridge.exchange(new, (True, True))


def test_bridge_audio_fault_keeps_video_and_masks_fault():
    clock = SimpleNamespace(now=10.0)
    bridge = ResilientBridge(lambda: clock.now)
    bridge.publish(video(), audio(), 10, 10)
    epoch = bridge.connect()
    bridge.exchange(epoch, (False, False))
    bridge.ack_video_off(epoch)
    bridge.exchange(epoch, (True, True))
    bridge.publish(video(), failed(audio()), 10, 10)
    assert bridge.desired()[1:3] == (True, False)
    bridge.exchange(epoch, (True, True))
    assert bridge.desired()[1:3] == (True, False)
    bridge.disconnect(epoch)
    assert bridge.desired()[1:3] == (False, False)


def test_bridge_video_fault_does_not_require_video_ack_for_audio():
    bridge = ResilientBridge(lambda: 10)
    bridge.publish(failed(video()), audio(), 10, 10)
    epoch = bridge.connect()
    bridge.exchange(epoch, (False, False))
    bridge.exchange(epoch, (True, True))
    assert bridge.desired()[1:3] == (False, True)


def test_stale_path_revokes_without_automatic_regrant():
    clock = SimpleNamespace(now=10.0)
    bridge = ResilientBridge(lambda: clock.now)
    bridge.publish(video(), audio(), 10, 10)
    epoch = bridge.connect()
    bridge.exchange(epoch, (False, False))
    bridge.ack_video_off(epoch)
    bridge.exchange(epoch, (True, True))
    clock.now = 10.4
    assert bridge.desired()[1:3] == (False, True)
    bridge.publish(video(), audio(), 10.4, 10.4)
    assert bridge.desired()[1:3] == (False, True)
    bridge.exchange(epoch, (True, True))
    assert bridge.desired()[1:3] == (True, True)


def test_global_stale_and_fresh_publish_do_not_revive_lease():
    clock = SimpleNamespace(now=10.0)
    bridge = ResilientBridge(lambda: clock.now)
    bridge.publish(video(), audio(), 10, 10)
    epoch = bridge.connect()
    bridge.exchange(epoch, (False, False))
    bridge.ack_video_off(epoch)
    bridge.exchange(epoch, (True, True))
    clock.now = 11.1
    bridge.publish(video(), audio(), 11.1, 11.1)
    assert bridge.desired()[1:3] == (False, False)


def test_socket_core_fallback_and_no_downgrade(tmp_path):
    directory = tmp_path / "ipc"
    directory.mkdir(mode=0o700)
    bridge = ResilientBridge()
    server = IpcServer(directory / "media.sock", bridge)
    stop = Event()

    def publish(v, a):
        now = monotonic()
        bridge.publish(v, a, now, now)

    async def until(predicate):
        deadline = monotonic() + 2
        while not predicate() and monotonic() < deadline:
            await asyncio.sleep(0.01)
        assert predicate()

    async def run():
        old = IpcClient(server.path)
        await old.connect()
        try:
            with pytest.raises((EOFError, OSError)):
                await old.exchange()
        finally:
            await old.close()
        await asyncio.sleep(0.05)
        task = asyncio.create_task(run_core_v3(SimpleNamespace(hold_seconds=30), server.path, stop))
        try:
            await until(lambda: bridge.desired()[3] == "CONNECTED")
            bridge.ack_video_off(bridge.desired()[0])
            assert bridge.desired()[1:3] == (False, False)
            publish(video(), failed(audio()))
            await until(lambda: bridge.desired()[1:3] == (True, False))
            publish(failed(video()), failed(audio()))
            await until(lambda: bridge.desired()[1:3] == (False, False))
            await asyncio.sleep(0.15)
            assert bridge.desired()[3] == "CONNECTED"
        finally:
            stop.set()
            assert await asyncio.wait_for(task, 4) == 1

    publish(video(), audio())
    server.start()
    try:
        asyncio.run(run())
        assert bridge.desired()[1:3] == (False, False)
    finally:
        server.close()


def test_v3_client_sequence_and_disconnect(tmp_path):
    directory = tmp_path / "ipc"
    directory.mkdir(mode=0o700)
    bridge = ResilientBridge()
    server = IpcServer(directory / "media.sock", bridge)
    now = monotonic()
    bridge.publish(failed(video()), audio(), now, now)
    server.start()

    async def run():
        client = ResilientClient(server.path)
        await client.connect()
        try:
            data = await client.exchange()
            assert data["video"]["state"] == "FAILED"
            await client.exchange(False, True)
            assert bridge.desired()[1:3] == (False, True)
        finally:
            await client.close()
        deadline = monotonic() + 1
        while bridge.desired()[3] != "DISCONNECTED" and monotonic() < deadline:
            await asyncio.sleep(0.01)
        assert bridge.desired()[1:3] == (False, False)

    try:
        asyncio.run(run())
    finally:
        server.close()


def test_explicit_v3_cli(tmp_path, monkeypatch):
    from babycam.core.main import main as core_main
    from babycam.media.main import main as media_main

    config = tmp_path / "config.yaml"
    config.write_text("config_version: 1\n", encoding="utf-8")
    calls = []

    def media(config, stop, duration, *, fail_video_after, ipc_socket):
        calls.append(("media", ipc_socket, fail_video_after))
        return 0

    async def core(config, path, stop, duration):
        calls.append(("core", path))
        return 0

    monkeypatch.setattr("babycam.media.resilient_runtime.run_resilient", media)
    monkeypatch.setattr("babycam.core.ipc_v3.run_core_v3", core)
    args = ["--lab-ipc-v3", "--config", str(config), "--ipc-socket", "/tmp/media.sock"]
    assert media_main(args) == 0
    assert core_main(args) == 0
    assert calls == [("media", "/tmp/media.sock", None), ("core", "/tmp/media.sock")]


def test_lease_expires_despite_continuously_fresh_status():
    clock = SimpleNamespace(now=10.0)
    bridge = ResilientBridge(lambda: clock.now)
    bridge.publish(video(), audio(), 10, 10)
    epoch = bridge.connect()
    bridge.exchange(epoch, (False, False))
    bridge.ack_video_off(epoch)
    bridge.exchange(epoch, (True, True))
    for step in range(1, 30):
        clock.now = 10 + step / 10
        bridge.publish(video(), audio(), clock.now, clock.now)
        assert bridge.desired() == (epoch, True, True, "CONNECTED")
    clock.now = 13
    bridge.publish(video(), audio(), 13, 13)
    assert bridge.desired() == (epoch, False, False, "EXPIRED")


def test_core_video_fault_audio_only_and_normal_events():
    state = ResilientState(30)
    for v, a in (
        (replace(video(), motion_active=True, last_motion_at=10), audio()),
        (video(), replace(audio(), active=True, last_event=10)),
    ):
        state.reset()
        state.update(pack_status(v, a, 10, 10, 10))
        decision = state.decision(10)
        assert decision.event == "ACTIVE"
        assert decision.video_requested and decision.audio_requested
    state.reset()
    state.update(pack_status(failed(video()), audio(), 10, 10, 10))
    decision = state.decision(10)
    assert decision.state == "DEGRADED"
    assert not decision.video_requested and decision.audio_requested
