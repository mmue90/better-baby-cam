"""Tests mit echten Unix-Sockets und simuliertem Medienzustand, ohne Kamera."""

import asyncio
import stat
from threading import Event
from time import monotonic
from types import SimpleNamespace

import pytest

from babycam.common.ipc import encode_message, read_message
from babycam.common.protocol import request, validate_request, validate_response
from babycam.core.ipc_client import IpcClient
from babycam.core.main import run_core
from babycam.core.state_manager import StateManager
from babycam.media.ipc_server import IpcServer, MediaBridge


def sample(now, *, motion=True, encoder="OFF", state="MONITORING"):
    return SimpleNamespace(
        state=state,
        reason="test_fault" if state == "FAILED" else None,
        motion_active=motion if state == "MONITORING" else None,
        last_motion_at=now if motion and state == "MONITORING" else None,
        samples=100,
        max_gap=0.1,
        encoder_state=encoder,
        encoder_cycles=1,
        encoder_frames=25,
    )


class Clock:
    now = 100.0

    def __call__(self):
        return self.now


def test_bridge_lease_and_reconnect():
    clock = Clock()
    bridge = MediaBridge(clock)
    bridge.publish(sample(clock.now))
    epoch = bridge.connect()
    assert bridge.desired()[:2] == (epoch, False)
    bridge.exchange(epoch, True)
    assert bridge.desired() == (epoch, True, "CONNECTED")
    clock.now += 3
    bridge.publish(sample(clock.now))
    assert bridge.desired() == (epoch, False, "EXPIRED")
    with pytest.raises(ValueError, match="abgelaufen"):
        bridge.exchange(epoch, True)
    new = bridge.connect()
    assert new != epoch
    bridge.disconnect(epoch)
    assert bridge.desired()[:2] == (new, False)
    bridge.exchange(new, True)
    bridge.disconnect(new)
    assert bridge.desired() == (new, False, "DISCONNECTED")


def test_stale_status_and_failed_health_revoke():
    clock = Clock()
    bridge = MediaBridge(clock)
    bridge.publish(sample(clock.now))
    epoch = bridge.connect()
    bridge.exchange(epoch, True)
    clock.now += 1.01
    assert bridge.desired()[:2] == (epoch, False)
    with pytest.raises(ValueError, match="nicht aktuell"):
        bridge.exchange(epoch, True)
    bridge.publish(sample(clock.now, state="FAILED"))
    bridge.exchange(epoch, True)
    assert bridge.desired()[:2] == (epoch, False)


def test_state_manager_sync_and_stale():
    clock = Clock()
    bridge = MediaBridge(clock)
    epoch = bridge.connect()
    bridge.publish(sample(clock.now, encoder="ACTIVE"))
    state = StateManager(30)
    assert not state.decision(clock.now).encoding_requested
    state.update(bridge.exchange(epoch, False))
    assert not state.decision(clock.now).encoding_requested
    bridge.publish(sample(clock.now))
    state.update(bridge.exchange(epoch, False))
    assert state.decision(clock.now).encoding_requested
    clock.now += 1.1
    assert not state.decision(clock.now).encoding_requested
    assert state.status is None


@pytest.mark.parametrize(
    "message, expected",
    [
        (request(1, True), 1),
        (request(2, False), 1),
        (request(1, 1), 1),
        ({**request(1, False), "version": True}, 1),
        ({**request(1, False), "extra": 0}, 1),
    ],
)
def test_invalid_request(message, expected):
    with pytest.raises(ValueError):
        validate_request(message, expected)


def test_response_sequence_and_status_age():
    clock = Clock()
    bridge = MediaBridge(clock)
    bridge.publish(sample(clock.now))
    status = bridge.exchange(bridge.connect(), False)
    response = {"version": 1, "type": "status", "request_id": 1, "status": status}
    assert validate_response(response, 1, clock.now) == status
    with pytest.raises(ValueError):
        validate_response(response, 2, clock.now)
    with pytest.raises(ValueError):
        validate_response(response, 1, clock.now + 1.01)


def test_duplicate_json_key():
    async def run():
        reader = asyncio.StreamReader()
        raw = b'{"version":1,"version":2}'
        reader.feed_data(len(raw).to_bytes(4, "big") + raw)
        with pytest.raises(ValueError, match="Doppelter"):
            await read_message(reader)

    asyncio.run(run())


def socket_path(tmp_path):
    parent = tmp_path / "ipc"
    parent.mkdir(mode=0o700)
    return parent / "media.sock"


async def wait_for(predicate):
    deadline = monotonic() + 1
    while not predicate() and monotonic() < deadline:
        await asyncio.sleep(0.01)
    assert predicate()


def test_real_socket_disconnect_reconnect_and_second_client(tmp_path):
    path = socket_path(tmp_path)
    bridge = MediaBridge()
    bridge.publish(sample(monotonic()))
    server = IpcServer(path, bridge)
    server.start()

    async def run():
        client = IpcClient(path)
        other = IpcClient(path)
        try:
            await client.connect()
            assert (await client.exchange())["encoder_state"] == "OFF"
            await client.exchange(True)
            assert bridge.desired()[1]
            await other.connect()
            with pytest.raises((EOFError, OSError)):
                await other.exchange()
            assert bridge.desired()[1]
            await client.close()
            await wait_for(lambda: not bridge.desired()[1])
            await client.connect()
            bridge.publish(sample(monotonic()))
            await client.exchange()
            assert not bridge.desired()[1]
            await client.exchange(True)
            assert bridge.desired()[1]
        finally:
            await other.close()
            await client.close()

    try:
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        asyncio.run(run())
    finally:
        server.close()
    assert not path.exists()
    assert not bridge.desired()[1]


def test_invalid_sequence_disconnects_and_revokes(tmp_path):
    path = socket_path(tmp_path)
    bridge = MediaBridge()
    bridge.publish(sample(monotonic()))
    server = IpcServer(path, bridge)
    server.start()

    async def run():
        reader, writer = await asyncio.open_unix_connection(str(path))
        try:
            for sequence, desired in ((1, False), (2, True)):
                writer.write(encode_message(request(sequence, desired)))
                await writer.drain()
                await read_message(reader)
            assert bridge.desired()[1]
            writer.write(encode_message(request(2, True)))
            await writer.drain()
            with pytest.raises(EOFError):
                await read_message(reader)
            assert not bridge.desired()[1]
        finally:
            writer.close()
            await writer.wait_closed()

    try:
        asyncio.run(run())
    finally:
        server.close()


def test_existing_path_never_removed(tmp_path):
    path = socket_path(tmp_path)
    path.write_text("unverändert", encoding="utf-8")
    server = IpcServer(path, MediaBridge())
    try:
        with pytest.raises(RuntimeError):
            server.start()
    finally:
        server.close()
    assert path.read_text(encoding="utf-8") == "unverändert"


def test_public_directory_rejected(tmp_path):
    path = socket_path(tmp_path)
    path.parent.chmod(0o755)
    server = IpcServer(path, MediaBridge())
    try:
        with pytest.raises(RuntimeError):
            server.start()
    finally:
        server.close()
    assert not path.exists()


def test_idle_connection_timeout(tmp_path, monkeypatch):
    monkeypatch.setattr("babycam.media.ipc_server.TIMEOUT", 0.2)
    path = socket_path(tmp_path)
    bridge = MediaBridge()
    bridge.publish(sample(monotonic()))
    server = IpcServer(path, bridge)
    server.start()

    async def run():
        client = IpcClient(path)
        try:
            await client.connect()
            await client.exchange()
            await client.exchange(True)
            assert bridge.desired()[1]
            await wait_for(lambda: bridge.desired()[2] == "DISCONNECTED")
            assert not bridge.desired()[1]
        finally:
            await client.close()

    try:
        asyncio.run(run())
    finally:
        server.close()


def test_core_event_decision_over_real_socket(tmp_path):
    path = socket_path(tmp_path)
    bridge = MediaBridge()
    bridge.publish(sample(monotonic(), motion=False))
    server = IpcServer(path, bridge)
    server.start()
    stop = Event()

    async def run():
        task = asyncio.create_task(run_core(SimpleNamespace(hold_seconds=0.3), path, stop))
        try:
            await wait_for(lambda: bridge.desired()[2] == "CONNECTED")
            assert not bridge.desired()[1]
            last = monotonic()
            bridge.publish(sample(last))
            await wait_for(lambda: bridge.desired()[1])
            quiet = sample(monotonic(), motion=False, encoder="ACTIVE")
            quiet.last_motion_at = last
            bridge.publish(quiet)
            await wait_for(lambda: not bridge.desired()[1])
            bridge.publish(sample(monotonic(), motion=False))
        finally:
            stop.set()
            assert await asyncio.wait_for(task, 4) == 0

    try:
        asyncio.run(run())
    finally:
        server.close()
