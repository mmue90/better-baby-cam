"""Echte TCP/TLS/WSS-Teiltests T39/T41/T42/T44; keine Android- oder WLAN-Abnahme."""
import asyncio
import datetime as dt
import json
import os
import secrets
import socket
import ssl
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import pkcs12
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidHandshake, InvalidStatus

from lab.pki import generate, issue, name, write
from lab.security import client_uri, dns_name, pin
from lab.protocol import SUBPROTOCOL, envelope

ROOT = Path(__file__).resolve().parents[1]


def uid():
    return str(uuid.uuid4())


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class IntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="babycam-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.port = free_port()
        password = secrets.token_hex(24).encode()
        self.pki = self.root / "pki"
        generate(self.pki, "127.0.0.1", self.port, 1, [password], password, False)
        self.server = self.pki / "server-1"
        self.cfg = json.loads((self.server / "config.json").read_text())
        self.peers = json.loads((self.pki / "client-1" / "peers.json").read_text())
        self.client_id = self.peers["client_id"]
        self.server_id = self.cfg["server_id"]
        self.client_key, self.client_cert, _ = pkcs12.load_key_and_certificates(
            (self.pki / "client-1" / "client.p12").read_bytes(), password)
        self.ca_key = serialization.load_pem_private_key(
            (self.pki / "offline-ca" / "ca.key").read_bytes(), password)
        self.ca = x509.load_pem_x509_certificate((self.server / "ca.pem").read_bytes())
        self.credentials = self.save_leaf("good", self.client_key, self.client_cert)
        self.boot = uid()
        self.connections = []
        self.proc = None
        self.container = None
        self.control = self.root / "run" / "control.sock"
        self.control.parent.mkdir(mode=0o700)
        self.log = self.root / "server.log"
        self.addAsyncCleanup(self.stop_server)
        await self.start_server()

    def save_leaf(self, label, key, cert):
        key_path, cert_path = self.root / (label + ".key"), self.root / (label + ".pem")
        write(key_path, key.private_bytes(serialization.Encoding.PEM,
              serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        write(cert_path, cert.public_bytes(serialization.Encoding.PEM))
        return str(cert_path), str(key_path)

    async def start_server(self):
        self.control.unlink(missing_ok=True)
        image = os.environ.get("LAB_TEST_IMAGE")
        if image:
            self.container = "babycam-ci-" + uuid.uuid4().hex
            args = ["docker", "run", "--rm", "--init", "--name", self.container,
                    "--network", "host", "--read-only", "--cap-drop", "ALL",
                    "--security-opt", "no-new-privileges", "--memory", "128m",
                    "--pids-limit", "32", "--user", f"{os.getuid()}:{os.getgid()}",
                    "-v", f"{self.server}:/config:ro",
                    "-v", f"{self.control.parent}:/run/babycam", image]
        else:
            args = [sys.executable, "-m", "lab.server", "--config",
                    str(self.server / "config.json"), "--control", str(self.control)]
        with self.log.open("ab") as log:
            self.proc = await asyncio.create_subprocess_exec(
                *args, cwd=ROOT, stdout=log, stderr=log)
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if self.proc.returncode is not None:
                self.fail("Simulator beendet sich beim Start: " + self.log.read_text())
            if self.control.exists() and "simulator_listening" in self.log.read_text():
                return
            await asyncio.sleep(0.05)
        self.fail("Simulator-Starttimeout: " + self.log.read_text())

    async def stop_server(self):
        for ws in self.connections:
            await ws.close()
        self.connections.clear()
        if self.container:
            cleanup = await asyncio.create_subprocess_exec(
                "docker", "rm", "-f", self.container,
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
            await asyncio.wait_for(cleanup.wait(), 10)
            self.container = None
        if self.proc and self.proc.returncode is None:
            self.proc.terminate()
            try:
                await asyncio.wait_for(self.proc.wait(), 5)
            except asyncio.TimeoutError:
                self.proc.kill()
                await self.proc.wait()

    def context(self, credentials=True, ca=None, version=ssl.TLSVersion.TLSv1_3):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.minimum_version = ctx.maximum_version = version
        ctx.load_verify_locations(cafile=str(ca or self.server / "ca.pem"))
        if credentials:
            ctx.load_cert_chain(*(self.credentials if credentials is True else credentials))
        return ctx

    async def open(self, context=None, subprotocol=SUBPROTOCOL, path="/lab/v1", hostname=None):
        host = hostname or dns_name(self.server_id)
        ws = await connect(f"wss://{host}:{self.port}{path}",
                           host="127.0.0.1", port=self.port, ssl=context or self.context(),
                           subprotocols=[subprotocol] if subprotocol else None,
                           compression=None, proxy=None, ping_interval=None,
                           open_timeout=3, close_timeout=1)
        self.connections.append(ws)
        return ws

    async def rejected_tls(self, ctx, hostname=None):
        # TLS 1.3 kann den Clientfehler erst während des HTTP-Upgrades melden.
        # Ein HTTP-Status ist hier kein Nachweis einer TLS-Ablehnung.
        with self.assertRaises((ssl.SSLError, OSError, EOFError, InvalidHandshake)) as error:
            await self.open(ctx, hostname=hostname)
        self.assertNotIsInstance(error.exception, InvalidStatus)

    async def rejected_http(self, status, **kwargs):
        with self.assertRaises(InvalidStatus) as error:
            await self.open(**kwargs)
        self.assertEqual(error.exception.response.status_code, status)

    async def send(self, ws, kind, session, **fields):
        await ws.send(json.dumps(envelope(kind, self.client_id, self.boot, session, **fields)))

    async def recv(self, ws, seconds=2):
        return json.loads(await asyncio.wait_for(ws.recv(), seconds))

    async def hello(self, ws=None):
        ws = ws or await self.open()
        tls = ws.transport.get_extra_info("ssl_object")
        self.assertEqual(tls.version(), "TLSv1.3")
        self.assertFalse(tls.session_reused)
        self.assertEqual(ws.subprotocol, SUBPROTOCOL)
        self.assertFalse(ws.protocol.extensions)
        cert = x509.load_der_x509_certificate(tls.getpeercert(binary_form=True))
        self.assertEqual(pin(cert), self.peers["servers"][0]["spki_sha256"])
        nonce = secrets.token_hex(32)
        await self.send(ws, "hello_request", None, target_id=self.server_id, nonce=nonce)
        result = await self.recv(ws)
        self.assertEqual(set(result), {"profile", "version", "type", "sender_id", "boot_id",
                                      "session_id", "target_id", "nonce", "simulated"})
        self.assertEqual((result["profile"], result["version"], result["type"],
                          result["sender_id"], result["target_id"], result["nonce"]),
                         ("babycam.lab", 1, "hello_response", self.server_id, self.client_id, nonce))
        self.assertIs(result["simulated"], True)
        for field in ("boot_id", "session_id"):
            self.assertEqual(uuid.UUID(result[field]).version, 4)
        return ws, result

    async def until(self, ws, hello, kind, predicate=lambda m: True, timeout=2, ack=True):
        end = time.monotonic() + timeout
        while True:
            msg = await self.recv(ws, max(0.001, end-time.monotonic()))
            self.assertEqual((msg["profile"], msg["version"], msg["sender_id"],
                              msg["boot_id"], msg["session_id"]),
                             ("babycam.lab", 1, self.server_id, hello["boot_id"], hello["session_id"]))
            if msg["type"] == "heartbeat" and ack:
                await self.send(ws, "heartbeat_ack", hello["session_id"], sequence=msg["sequence"])
            if msg["type"] == kind and predicate(msg):
                return msg

    async def heartbeat(self, ws, hello, seq):
        await self.send(ws, "heartbeat", hello["session_id"], sequence=seq,
                        uptime_ms=seq*2000, state="monitoring")

    async def command(self, value):
        reader, writer = await asyncio.open_unix_connection(str(self.control))
        try:
            writer.write((value+"\n").encode())
            await writer.drain()
            self.assertEqual(await asyncio.wait_for(reader.readline(), 3), b"OK\n")
        finally:
            writer.close()
            await writer.wait_closed()

    async def close_code(self, ws, expected, timeout=8):
        async def drain():
            with self.assertRaises(ConnectionClosed) as error:
                while True:
                    await ws.recv()
            self.assertIsNotNone(error.exception.rcvd)
            self.assertEqual(error.exception.rcvd.code, expected)
        await asyncio.wait_for(drain(), timeout)

    async def test_valid_mtls_hello_status_and_heartbeat(self):
        ws, hello = await self.hello()
        req = uid()
        await self.heartbeat(ws, hello, 1)
        await self.send(ws, "get_status", hello["session_id"], request_id=req)
        messages = {}
        for _ in range(3):
            msg = await self.recv(ws)
            messages[msg["type"]] = msg
            self.assertEqual(msg["session_id"], hello["session_id"])
            if msg["type"] == "heartbeat":
                await self.send(ws, "heartbeat_ack", hello["session_id"], sequence=msg["sequence"])
        self.assertEqual(set(messages), {"heartbeat", "heartbeat_ack", "status"})
        self.assertEqual(messages["heartbeat"]["sequence"], 1)
        self.assertEqual(messages["heartbeat"]["state"], "monitoring")
        self.assertEqual(messages["heartbeat_ack"]["sequence"], 1)
        status = messages["status"]
        self.assertEqual(status["request_id"], req)
        self.assertIs(status["simulated"], True)
        self.assertEqual(status["battery"], dict(percent=76, measurement_valid=True,
                                                 external_power=False, charging=False))
        self.assertEqual(status["event"], dict(motion=False, sound=False))
        second = await self.until(ws, hello, "heartbeat", timeout=3)
        self.assertEqual(second["sequence"], 2)
        await self.heartbeat(ws, hello, 2)
        await self.until(ws, hello, "heartbeat_ack", lambda m: m["sequence"] == 2)

    async def test_tls12_rejected(self):
        await self.rejected_tls(self.context(version=ssl.TLSVersion.TLSv1_2))

    async def test_missing_client_certificate_rejected(self):
        await self.rejected_tls(self.context(credentials=False))

    async def test_unknown_ca_rejected(self):
        other = ec.generate_private_key(ec.SECP256R1())
        other_name = name("Temporary unrelated CA")
        ca = issue(other_name, other, other_name, other, 30)
        cert = issue(name(self.client_id), self.client_key, other_name, other, 10, "client",
                     x509.UniformResourceIdentifier(client_uri(self.client_id)))
        await self.rejected_tls(self.context(self.save_leaf("foreign", self.client_key, cert)))
        ca_path = self.root / "foreign-ca.pem"
        write(ca_path, ca.public_bytes(serialization.Encoding.PEM))
        await self.rejected_tls(self.context(ca=ca_path))

    async def test_wrong_hostname_rejected(self):
        await self.rejected_tls(self.context(), dns_name(uid()))

    async def test_wrong_pin_rejected_before_upgrade(self):
        key = ec.generate_private_key(ec.SECP256R1())
        cert = issue(name(self.client_id), key, self.ca.subject, self.ca_key, 10, "client",
                     x509.UniformResourceIdentifier(client_uri(self.client_id)))
        await self.rejected_http(403, context=self.context(self.save_leaf("wrong-pin", key, cert)))

    async def test_wrong_san_with_correct_pin_rejected(self):
        cert = issue(name(self.client_id), self.client_key, self.ca.subject, self.ca_key, 10, "client",
                     x509.UniformResourceIdentifier(client_uri(uid())))
        await self.rejected_http(403, context=self.context(self.save_leaf("wrong-san", self.client_key, cert)))

    async def test_wrong_eku_rejected(self):
        cert = issue(name(self.client_id), self.client_key, self.ca.subject, self.ca_key, 10, "server",
                     x509.UniformResourceIdentifier(client_uri(self.client_id)))
        await self.rejected_tls(self.context(self.save_leaf("wrong-eku", self.client_key, cert)))

    async def test_expired_leaf_rejected(self):
        class Past(dt.datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2000, 1, 1, tzinfo=tz)
        with patch("lab.pki.dt.datetime", Past):
            cert = issue(name(self.client_id), self.client_key, self.ca.subject, self.ca_key, 1, "client",
                         x509.UniformResourceIdentifier(client_uri(self.client_id)))
        await self.rejected_tls(self.context(self.save_leaf("expired", self.client_key, cert)))

    async def test_plaintext_and_wrong_upgrade_rejected(self):
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        try:
            writer.write(b"GET /lab/v1 HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\n\r\n")
            await writer.drain()
            try:
                data = await asyncio.wait_for(reader.read(4096), 3)
                self.assertNotIn(b"101 Switching Protocols", data)
            except ConnectionResetError:
                pass
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except ConnectionResetError:
                pass
        await self.rejected_http(400, subprotocol="babycam.product.v1")
        await self.rejected_http(400, subprotocol=None)
        await self.rejected_http(404, path="/wrong")

    async def test_busy_no_displacement_and_reconnect(self):
        ws, first = await self.hello()
        await self.rejected_http(409)
        await self.heartbeat(ws, first, 1)
        await self.until(ws, first, "heartbeat_ack", lambda m: m["sequence"] == 1)
        await ws.close()
        # Der Server gibt die Sitzung nach Abschluss des Close-Handshakes frei.
        for _ in range(20):
            try:
                ws2 = await self.open()
                break
            except InvalidStatus as error:
                self.assertEqual(error.response.status_code, 409)
                await asyncio.sleep(0.05)
        else:
            self.fail("Sitzung nicht freigegeben")
        _, second = await self.hello(ws2)
        self.assertNotEqual(first["session_id"], second["session_id"])
        self.assertEqual(first["boot_id"], second["boot_id"])

    async def test_sensor_battery_event_push(self):
        ws, hello = await self.hello()
        await self.heartbeat(ws, hello, 1)
        await self.until(ws, hello, "heartbeat_ack")
        await self.command("sensor microphone fail")
        await self.command("battery unknown")
        await self.command("event motion on")
        push = await self.until(ws, hello, "status", lambda m: m["event"]["motion"])
        self.assertIsNone(push["request_id"])
        self.assertFalse(push["health"]["microphone"])
        self.assertFalse(push["battery"]["measurement_valid"])
        self.assertIsNone(push["battery"]["percent"])
        hb = await self.until(ws, hello, "heartbeat", lambda m: m["state"] == "degraded", timeout=3)
        self.assertFalse(hb["health"]["microphone"])
        await self.command("normal")
        await self.heartbeat(ws, hello, 2)
        req = uid()
        await self.send(ws, "get_status", hello["session_id"], request_id=req)
        result = await self.until(ws, hello, "status", lambda m: m["request_id"] == req)
        self.assertTrue(result["health"]["microphone"])

    async def test_client_ack_loss_closes_despite_fresh_heartbeats(self):
        ws, hello = await self.hello()
        started = time.monotonic()
        seq = 0
        with self.assertRaises(ConnectionClosed) as error:
            while True:
                seq += 1
                await self.heartbeat(ws, hello, seq)
                await self.until(ws, hello, "heartbeat_ack", lambda m: m["sequence"] == seq, ack=False)
                # Auch ein Ping/Pong darf einen Anwendungs-ACK nicht ersetzen.
                await asyncio.wait_for(await ws.ping(), 1)
                await asyncio.sleep(1.9)
        self.assertEqual(error.exception.rcvd.code, 1008)
        elapsed = time.monotonic() - started
        self.assertGreaterEqual(elapsed, 5.7)
        self.assertLess(elapsed, 8)
        log = self.log.read_text()
        self.assertIn("parent_warning", log)
        self.assertIn("parent_alarm", log)

    async def test_server_ack_suppression(self):
        await self.command("no-ack")
        ws, hello = await self.hello()
        await self.heartbeat(ws, hello, 1)
        hb = await self.until(ws, hello, "heartbeat")
        self.assertEqual(hb["sequence"], 1)
        with self.assertRaises(asyncio.TimeoutError):
            await self.recv(ws, 0.5)
        hb = await self.until(ws, hello, "heartbeat", timeout=3)
        self.assertEqual(hb["sequence"], 2)

    async def test_disconnect_and_revoke(self):
        ws, _ = await self.hello()
        await self.command("disconnect")
        await self.close_code(ws, 1008)
        await self.rejected_http(503)
        await self.command("normal")
        ws, _ = await self.hello()
        await self.command("revoke " + self.client_id)
        await self.close_code(ws, 1008)
        await self.rejected_http(403)

    async def test_invalid_messages(self):
        cases = [
            ('{"x":1,"x":2}', 1002),
            (b"{}", 1002),
            (["x"*8192, "x"*8193], 1009),
            ('{"x":NaN}', 1002),
        ]
        for raw, code in cases:
            with self.subTest(code=code):
                ws = await self.open()
                await ws.send(raw)
                await self.close_code(ws, code)

    async def test_invalid_utf8(self):
        ws = await self.open()
        await ws.send(b"\xff", text=True)
        await self.close_code(ws, 1007)

    async def test_wrong_session_and_boot(self):
        for field in ("session_id", "boot_id", "sender_id"):
            with self.subTest(field=field):
                ws, hello = await self.hello()
                message = envelope("heartbeat", self.client_id, self.boot, hello["session_id"],
                                   sequence=1, uptime_ms=0, state="monitoring")
                message[field] = uid()
                await ws.send(json.dumps(message))
                await self.close_code(ws, 1002)

    async def test_hello_timeout(self):
        ws = await self.open()
        await self.close_code(ws, 1008, timeout=8)

    async def test_duplicate_heartbeat_no_progress(self):
        ws, hello = await self.hello()
        await self.heartbeat(ws, hello, 1)
        await self.until(ws, hello, "heartbeat_ack")
        await self.heartbeat(ws, hello, 1)
        with self.assertRaises(asyncio.TimeoutError):
            await self.recv(ws, 0.5)

    async def test_rate_limit(self):
        ws, hello = await self.hello()
        for _ in range(50):
            try:
                await self.send(ws, "get_status", hello["session_id"], request_id=uid())
            except ConnectionClosed:
                break
        await self.close_code(ws, 1008)

    async def test_restart_changes_boot_id(self):
        ws, first = await self.hello()
        await ws.close()
        await self.stop_server()
        self.log.unlink()
        await self.start_server()
        _, second = await self.hello()
        self.assertNotEqual(first["boot_id"], second["boot_id"])
        self.assertNotEqual(first["session_id"], second["session_id"])


if __name__ == "__main__":
    unittest.main()
