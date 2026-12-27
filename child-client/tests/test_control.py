"""I4.2 mit echter TLS-Verbindung auf Loopback und temporärer Labor-PKI."""

import asyncio
import ipaddress
import json
import ssl
import sys
from pathlib import Path
from time import monotonic
from uuid import uuid4

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.serialization import pkcs12
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus

from babycam.core.control_status import Publisher, snapshot
from babycam.core.session_lease import SessionLease, candidate

ROOT = Path(__file__).resolve().parents[1]


def test_snapshot(tmp_path):
    path = tmp_path / "status"
    writer = Publisher(path)
    assert snapshot(path)["supervision"] == "CORE_UNAVAILABLE"
    now = monotonic()
    records = {key: {"progress_at": now} for key in ("camera", "capture")}
    writer.publish("MONITORING", records, now)
    assert snapshot(path)["health"]["camera"]
    writer.publish("IPC_LOST", None, now)
    assert not snapshot(path)["health"]["camera"]
    writer.publish("VERIFYING", None, now - 2)
    assert snapshot(path)["supervision"] == "CORE_UNAVAILABLE"
    path.write_text("{")
    assert snapshot(path)["supervision"] == "CORE_UNAVAILABLE"


def test_event_window(tmp_path):
    from babycam.core.local_events import LocalEvents

    path = tmp_path / "state"
    writer = Publisher(path)
    now = monotonic()
    events = LocalEvents(30, now - 60)
    records = {k: {"progress_at": now} for k in ("camera", "capture")}
    records["motion"] = {"active": False, "last_event_at": now - 1}
    records["vox"] = {"active": False, "last_event_at": None}
    events.update(records, now, monitoring=True)
    assert events.current.state == "HOLD"
    writer.publish("MONITORING", records, now, events.sources)
    assert snapshot(path)["event"] == {"motion": True, "sound": False}
    records["vox"].update(active=True, last_event_at=now)
    events.update(records, now, monitoring=True)
    writer.publish("MONITORING", records, now, events.sources)
    assert all(snapshot(path)["event"].values())
    records["vox"]["active"] = False
    events.update(records, now + 31, monitoring=True)
    assert not events.sources
    writer.publish("MONITORING", records, now, events.sources)
    assert not any(snapshot(path)["event"].values())
    writer.publish("IPC_LOST", None, now, {"motion"})
    assert not any(snapshot(path)["event"].values())


def test_control(tmp_path, monkeypatch):
    from babycam.core import ups

    before = sys.path.copy()
    try:
        sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/a3b_support")]
        import control_server

        sample = tmp_path / "ups.json"
        ups.publish(sample, monotonic(), 3600, -500)
        monkeypatch.setattr(control_server, "battery", lambda: ups.battery(sample))
        asyncio.run(asyncio.wait_for(exercise(tmp_path), 12))
    finally:
        sys.path[:] = before


async def exercise(tmp_path):
    from control_server import credential_context, listener
    from lab.pki import generate
    from lab.protocol import PATH, SUBPROTOCOL, envelope
    from lab.security import dns_name, read_config, tls_context

    password = b"temporary-test-password"
    folder = tmp_path / "pki"
    generate(folder, "127.0.0.1", 8443, 1, [password], password, mdns=False)
    config = read_config(folder / "server-1/config.json")
    directory = folder / "server-1"
    server_key = config["server_key"]
    for mode in (0o400, 0o440):
        server_key.chmod(mode)
        context = credential_context(config, directory)
        assert server_key.stat().st_mode & 0o777 == mode
    try:
        tls_context(config)
        raise AssertionError("Normale Schlüsseldatei mit 0440 akzeptiert")
    except ValueError as exc:
        assert str(exc) == "private_key_permissions"
    for mode in (0o444, 0o460):
        server_key.chmod(mode)
        try:
            credential_context(config, directory)
            raise AssertionError("Unsichere Credential-Rechte akzeptiert")
        except ValueError as exc:
            assert "credential_key_permissions" in str(exc)
    server_key.chmod(0o440)
    try:
        credential_context(config, tmp_path)
        raise AssertionError("Fremder Credential-Pfad akzeptiert")
    except ValueError as exc:
        assert str(exc) == "credential_path_invalid"
    config["port"] = 0
    peer = next(iter(config["allowed_clients"]))
    key, cert, _ = pkcs12.load_key_and_certificates(
        (folder / "client-1/client.p12").read_bytes(), password
    )
    pem = serialization.Encoding.PEM
    bundle = tmp_path / "test.pem"
    bundle.write_bytes(
        cert.public_bytes(pem)
        + key.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )
    tls = ssl.create_default_context(cafile=str(config["ca_cert"]))
    tls.load_cert_chain(bundle)
    state = tmp_path / "state"
    publisher = Publisher(state)
    network = ipaddress.ip_network("127.0.0.0/8")
    lease = SessionLease(tmp_path / "candidate")

    def read():
        return snapshot(state, local=True)

    async with listener(config, network, context, read, lease=lease) as srv:
        port = srv.sockets[0].getsockname()[1]

        def client():
            return connect(
                f"wss://127.0.0.1:{port}{PATH}",
                ssl=tls,
                server_hostname=dns_name(config["server_id"]),
                subprotocols=[SUBPROTOCOL],
                proxy=None,
            )

        pin = config["allowed_clients"].pop(peer)
        try:
            async with client():
                raise AssertionError("Fehlender Pin akzeptiert")
        except InvalidStatus as exc:
            assert exc.response.status_code == 403
        config["allowed_clients"][peer] = pin
        sessions = set()
        for expected in ("IPC_LOST", "MONITORING"):
            async with client() as ws:
                now = monotonic()
                records = {k: {"progress_at": now} for k in ("camera", "capture")}
                publisher.publish(expected, records, now, {"motion"})
                boot = str(uuid4())
                hello = envelope(
                    "hello_request", peer, boot, None, target_id=config["server_id"], nonce="a" * 64
                )
                await ws.send(json.dumps(hello))
                reply = json.loads(await ws.recv())
                assert reply["simulated"] is False and reply["nonce"] == "a" * 64
                sid = reply["session_id"]
                sessions.add(sid)
                pulse = json.loads(await ws.recv())
                assert pulse["health"]["camera"] == (expected == "MONITORING")
                initial = json.loads(await ws.recv())
                assert "_event_id" not in initial
                assert initial["battery"] == dict(
                    percent=50, measurement_valid=True, external_power=True, charging=True
                )
                assert initial["supervision"] == expected
                assert initial["event"]["motion"] == (expected == "MONITORING")
                if expected == "MONITORING":
                    publisher.publish(expected, records, monotonic(), {"motion", "vox"})
                    changed = json.loads(await asyncio.wait_for(ws.recv(), 1.5))
                    assert changed["event"] == {"motion": True, "sound": True}
                rid = str(uuid4())
                request = envelope("get_status", peer, boot, sid, request_id=rid)
                await ws.send(json.dumps(request))
                response = json.loads(await ws.recv())
                assert response["request_id"] == rid
                assert response["battery"] == initial["battery"]
                assert not lease.path.exists()
                ack = envelope("heartbeat_ack", peer, boot, sid, sequence=pulse["sequence"])
                await ws.send(json.dumps(ack))
                hb = envelope(
                    "heartbeat", peer, boot, sid, sequence=1, uptime_ms=100, state="monitoring"
                )
                await ws.send(json.dumps(hb))
                assert json.loads(await ws.recv())["type"] == "heartbeat_ack"
                if expected == "MONITORING":
                    for _ in range(25):
                        now = monotonic()
                        records = {k: {"progress_at": now} for k in ("camera", "capture")}
                        publisher.publish(expected, records, now, {"motion", "vox"})
                        if candidate(publisher.event_id, now, lease.path) == (peer, sid):
                            break
                        await asyncio.sleep(0.05)
                    else:
                        raise AssertionError("Sitzungsnachweis fehlt")
                else:
                    await asyncio.sleep(0.55)
                    assert not lease.path.exists()
                request["session_id"] = str(uuid4())
                await ws.send(json.dumps(request))
                await ws.wait_closed()
                assert ws.close_code == 1002
                assert not lease.path.exists()
            await asyncio.sleep(0.05)
        assert len(sessions) == 2


def test_native_build_only_at_install():
    scripts = ROOT / "scripts"
    install = (scripts / "install.sh").read_text()
    runtime = (scripts / "test_android_runtime.sh").read_text()
    for name in ("build_native.sh", "build_d10c_push.sh"):
        assert name in install and name not in runtime
        for unit in (ROOT / "systemd").glob("babycam*.service"):
            assert name not in unit.read_text()


def test_session_lease(tmp_path):
    lease = SessionLease(tmp_path / "candidate")
    peer, sid, event = (str(uuid4()) for _ in range(3))
    lease.renew(peer, sid, event, 10.0, 10.0, 10.0)
    assert candidate(event, 10.5, lease.path) == (peer, sid)
    assert candidate(str(uuid4()), 10.5, lease.path) is None
    assert candidate(event, 9.9, lease.path) is None
    assert candidate(event, 11.0, lease.path) is None
    for hb, ack in [(6.2, 10.0), (10.0, 6.2)]:
        lease.renew(peer, sid, event, 10.0, hb, ack)
        assert candidate(event, 10.1, lease.path) == (peer, sid)
        assert candidate(event, 10.2, lease.path) is None
        lease.renew(peer, sid, event, 10.3, hb, ack)
        assert not lease.path.exists()
    for raw in ("{", "null", "[]", "x" * 1025):
        lease.path.write_text(raw)
        assert candidate(event, 10.5, lease.path) is None


def test_session_source_change(tmp_path):
    writer = Publisher(tmp_path / "status")
    lease = SessionLease(tmp_path / "candidate")
    now = monotonic()
    records = {k: {"progress_at": now} for k in ("camera", "capture")}
    writer.publish("MONITORING", records, now, {"motion"})
    first = writer.event_id
    lease.renew(str(uuid4()), str(uuid4()), first, now, now, now)
    assert candidate(first, now, lease.path)
    writer.publish("MONITORING", records, now, {"motion", "vox"})
    assert writer.event_id != first
    assert candidate(writer.event_id, now, lease.path) is None
    writer.publish("IPC_LOST", None, now)
    assert writer.event_id is None
    writer.publish("MONITORING", records, now, {"motion"})
    assert first != writer.event_id
    assert "_event_id" not in snapshot(writer.path)
