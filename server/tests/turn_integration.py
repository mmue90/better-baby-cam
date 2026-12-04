"""Echte TURN-Transaktionen im isolierten CI-Netz; kein Produkt-TURN-Client.

RFC 8656 / RFC 8489, absichtlich nur benötigter IPv4-Testumfang.
Keine realen Medien, keine externen Ziele, keine zusätzlichen Runtime-Pakete.
"""
import asyncio
import base64
import hashlib
import hmac
import itertools
import os
import socket
import ssl
import struct
import time
import unittest
from contextlib import ExitStack

from aiohttp import ClientSession

SERVER = "192.0.2.10"
CLIENT = "192.0.2.20"
HOSTNAME = "relay.test"
CERT = "/config/tls.crt"
SECRET = "e" * 64  # Ausschließlich synthetisches CI-Geheimnis.
COOKIE = 0x2112A442
UDP_PORTS = itertools.count(20000)
ALLOCATE, REFRESH, PERMISSION, CHANNEL_BIND = 0x0003, 0x0004, 0x0008, 0x0009
SEND, DATA_INDICATION = 0x0016, 0x0017
USERNAME, INTEGRITY, ERROR, CHANNEL = 0x0006, 0x0008, 0x0009, 0x000C
LIFETIME, PEER, DATA, REALM, NONCE, RELAYED, TRANSPORT = (
    0x000D, 0x0012, 0x0013, 0x0014, 0x0015, 0x0016, 0x0019
)


def attr(kind, value):
    return struct.pack("!HH", kind, len(value)) + value + bytes(-len(value) % 4)


def header(kind, size, tx):
    return struct.pack("!HHI12s", kind, size, COOKIE, tx)


def xor_address(address):
    ip, port = address
    return struct.pack("!BBHI", 0, 1, port ^ (COOKIE >> 16),
                       int.from_bytes(socket.inet_aton(ip), "big") ^ COOKIE)


def decode_address(value):
    zero, family, port, ip = struct.unpack("!BBHI", value)
    assert (zero, family) == (0, 1)
    return socket.inet_ntoa((ip ^ COOKIE).to_bytes(4, "big")), port ^ (COOKIE >> 16)


def decode(frame):
    kind, length, cookie, tx = struct.unpack("!HHI12s", frame[:20])
    assert cookie == COOKIE and length == len(frame) - 20 and length % 4 == 0
    values = {}
    offset = 20
    while offset < len(frame):
        code, size = struct.unpack("!HH", frame[offset:offset+4])
        value = frame[offset+4:offset+4+size]
        assert len(value) == size and code not in values
        values[code] = (value, offset)
        offset += 4 + ((size + 3) & ~3)
    assert offset == len(frame)
    return kind, tx, values


def error_code(values):
    value = values[ERROR][0]
    return (value[2] & 7) * 100 + value[3]


def tls_context():
    return ssl.create_default_context(cafile=CERT)


async def issue_credentials(device, token):
    async with ClientSession() as session:
        async with session.ws_connect(f"wss://{SERVER}:8443/relay/v1",
                                      ssl=tls_context(),
                                      headers={"X-Device-ID": device,
                                               "Authorization": "Bearer " + token}) as ws:
            assert (await ws.receive_json(timeout=3))["type"] == "ready"
            await ws.send_json({"version": 1, "type": "turn_credentials"})
            response = await ws.receive_json(timeout=3)
            assert response["type"] == "turn_credentials"
            assert response["expires_at"] > time.time() + 3500
            return response["username"], response["credential"]


def expired_credentials():
    username = f"{int(time.time()) - 60}:expired"
    password = base64.b64encode(hmac.digest(SECRET.encode(), username.encode(), "sha1")).decode()
    return username, password


class Turn:
    def __init__(self, mode, credentials):
        self.mode = mode
        self.username, self.password = credentials
        self.realm = self.nonce = self.key = None
        self.address = None
        self.socket = None
        if mode == "udp":
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.socket.settimeout(3)
            # Keine Wiederverwendung einer alten TURN-5-Tupel-Sitzung im selben Lauf.
            self.socket.bind((CLIENT, next(UDP_PORTS)))
            self.socket.connect((SERVER, 3478))
        else:
            raw = socket.create_connection((SERVER, 5349 if mode == "tls" else 3478), timeout=3)
            try:
                self.socket = tls_context().wrap_socket(raw, server_hostname=HOSTNAME) if mode == "tls" else raw
            except BaseException:
                raw.close()
                raise
            self.socket.settimeout(3)

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        try:
            if self.address is not None:
                self.release()
        finally:
            self.socket.close()

    def exact(self, count):
        chunks = bytearray()
        while len(chunks) < count:
            chunk = self.socket.recv(count - len(chunks))
            if not chunk:
                raise EOFError("TURN socket closed")
            chunks.extend(chunk)
        return bytes(chunks)

    def receive(self):
        if self.mode == "udp":
            frame = self.socket.recv(65535)
            return frame
        prefix = self.exact(4)
        kind, length = struct.unpack("!HH", prefix)
        if 0x4000 <= kind <= 0x7FFF:
            return prefix + self.exact((length + 3) & ~3)
        return prefix + self.exact(16 + length)

    def transmit(self, frame):
        if self.mode == "udp":
            assert self.socket.send(frame) == len(frame)
        else:
            self.socket.sendall(frame)

    def request(self, method, attrs=b"", authenticated=True):
        tx = os.urandom(12)
        if authenticated:
            assert self.key is not None
            attrs += attr(USERNAME, self.username.encode()) + attr(REALM, self.realm) + attr(NONCE, self.nonce)
            # RFC 8489: HMAC über Header mit auf MESSAGE-INTEGRITY angepasster Länge.
            mac = hmac.digest(self.key, header(method, len(attrs)+24, tx)+attrs, "sha1")
            attrs += attr(INTEGRITY, mac)
        self.transmit(header(method, len(attrs), tx)+attrs)
        frame = self.receive()
        kind, response_tx, values = decode(frame)
        assert response_tx == tx, "transaction mismatch"
        assert kind in (method | 0x0100, method | 0x0110), "unexpected response"
        if authenticated and kind == method | 0x0100:
            mac, offset = values[INTEGRITY]
            signed = header(kind, offset-20+24, tx) + frame[20:offset]
            assert hmac.compare_digest(mac, hmac.digest(self.key, signed, "sha1")), "response integrity"
        return kind, values

    def challenge(self):
        kind, values = self.request(ALLOCATE, attr(TRANSPORT, b"\x11\x00\x00\x00"), False)
        assert kind == ALLOCATE | 0x0110 and error_code(values) == 401, "missing authentication challenge"
        self.realm, self.nonce = values[REALM][0], values[NONCE][0]
        self.key = hashlib.md5(self.username.encode()+b":"+self.realm+b":"+self.password.encode()).digest()

    def allocate(self, expected_error=None):
        self.challenge()
        attrs = attr(TRANSPORT, b"\x11\x00\x00\x00") + attr(LIFETIME, struct.pack("!I", 1200))
        kind, values = self.request(ALLOCATE, attrs)
        if expected_error is not None:
            assert kind == ALLOCATE | 0x0110 and error_code(values) == expected_error, "allocation rejection"
            return
        assert kind == ALLOCATE | 0x0100, f"allocation failed: {error_code(values) if ERROR in values else kind}"
        self.address = decode_address(values[RELAYED][0])
        assert self.address[0] == SERVER and 49160 <= self.address[1] <= 49259
        assert 0 < struct.unpack("!I", values[LIFETIME][0])[0] <= 600

    def permission(self, address, forbidden=False):
        kind, values = self.request(PERMISSION, attr(PEER, xor_address(address)))
        if forbidden:
            assert kind == PERMISSION | 0x0110 and error_code(values) == 403
        else:
            assert kind == PERMISSION | 0x0100, f"permission failed: {error_code(values) if ERROR in values else kind}"

    def bind(self, address, channel=0x4001, forbidden=False):
        attrs = attr(CHANNEL, struct.pack("!HH", channel, 0)) + attr(PEER, xor_address(address))
        kind, values = self.request(CHANNEL_BIND, attrs)
        if forbidden:
            assert kind == CHANNEL_BIND | 0x0110 and error_code(values) == 403
        else:
            assert kind == CHANNEL_BIND | 0x0100, f"channel bind failed: {error_code(values) if ERROR in values else kind}"

    def send_data(self, address, payload):
        attrs = attr(PEER, xor_address(address)) + attr(DATA, payload)
        self.transmit(header(SEND, len(attrs), os.urandom(12)) + attrs)

    def receive_data(self, address, payload):
        kind, _, values = decode(self.receive())
        assert kind == DATA_INDICATION
        assert decode_address(values[PEER][0]) == address
        assert values[DATA][0] == payload

    def send_channel(self, payload, channel=0x4001):
        self.transmit(struct.pack("!HH", channel, len(payload)) + payload + bytes(-len(payload) % 4))

    def receive_channel(self, payload, channel=0x4001):
        frame = self.receive()
        number, size = struct.unpack("!HH", frame[:4])
        assert number == channel and size == len(payload) and frame[4:4+size] == payload

    def refresh(self, lifetime):
        kind, values = self.request(REFRESH, attr(LIFETIME, struct.pack("!I", lifetime)))
        assert kind == REFRESH | 0x0100
        actual = struct.unpack("!I", values[LIFETIME][0])[0]
        assert (actual == 0) if lifetime == 0 else (0 < actual <= 600)

    def release(self):
        self.refresh(0)
        self.address = None
        # Freigabe und Aufräumen können zeitversetzt erfolgen.
        time.sleep(1.5)


class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.child = asyncio.run(issue_credentials("child", "a" * 64))
        cls.parent = asyncio.run(issue_credentials("parent", "b" * 64))
        # Eigene Identitäten isolieren Quoten von vorherigen Negativtests.
        cls.quota = asyncio.run(issue_credentials("quota", "c" * 64))
        cls.quota_peer = asyncio.run(issue_credentials("quota-peer", "d" * 64))

    def test_authentication(self):
        for mode in ("udp", "tcp", "tls"):
            with self.subTest(mode=mode):
                with Turn(mode, (self.child[0], "invalid-password")) as turn:
                    turn.allocate(expected_error=401)
                with Turn(mode, expired_credentials()) as turn:
                    turn.allocate(expected_error=401)

    def test_admin_ports_closed(self):
        for port in (5766, 8080):
            with self.subTest(port=port):
                with self.assertRaises((ConnectionRefusedError, TimeoutError)):
                    with socket.create_connection((SERVER, port), timeout=1):
                        self.fail("unexpected administration listener")

    def test_tls_wrong_hostname(self):
        with socket.create_connection((SERVER, 5349), timeout=3) as raw:
            with self.assertRaises(ssl.SSLCertVerificationError):
                tls_context().wrap_socket(raw, server_hostname="wrong.test")

    def test_bidirectional_and_permissions(self):
        for mode in ("udp", "tcp", "tls"):
            with self.subTest(mode=mode):
                with Turn(mode, self.child) as turn, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as peer:
                    peer.bind((CLIENT, 0))
                    peer.settimeout(3)
                    target = peer.getsockname()
                    turn.allocate()
                    # Ohne Permission darf kein Paket in eine Richtung passieren.
                    peer.sendto(b"not-permitted", turn.address)
                    turn.socket.settimeout(0.35)
                    with self.assertRaises(socket.timeout):
                        turn.receive()
                    turn.socket.settimeout(3)
                    turn.send_data(target, b"not-permitted")
                    peer.settimeout(0.35)
                    with self.assertRaises(socket.timeout):
                        peer.recvfrom(2048)
                    peer.settimeout(3)
                    turn.permission(target)
                    payload = os.urandom(33)
                    turn.send_data(target, payload)
                    self.assertEqual(peer.recvfrom(2048), (payload, turn.address))
                    reply = os.urandom(35)
                    peer.sendto(reply, turn.address)
                    turn.receive_data(target, reply)
                    turn.bind(target)
                    turn.send_channel(payload)
                    self.assertEqual(peer.recvfrom(2048), (payload, turn.address))
                    peer.sendto(reply, turn.address)
                    turn.receive_channel(reply)
                    turn.refresh(1200)
                    old_address = turn.address
                    turn.release()
                    peer.sendto(b"released-allocation", old_address)
                    turn.socket.settimeout(0.5)
                    if mode == "udp":
                        with self.assertRaises((socket.timeout, ConnectionRefusedError)):
                            turn.receive()
                        # Kein neuer Request auf der freigegebenen 5-Tupel-Sitzung.
                    else:
                        # Coturn schließt den Stream bei der Löschung der letzten Allocation.
                        with self.assertRaises((EOFError, ConnectionResetError)):
                            turn.receive()

    def test_blocked_targets(self):
        with Turn("udp", self.child) as turn:
            turn.allocate()
            # Nur Protokollanfragen, keine Pakete an diese Ziele senden.
            for ip in ("10.0.0.1", "172.16.0.1", "192.168.0.1", "169.254.169.254", "127.0.0.1", "100.64.0.1"):
                with self.subTest(ip=ip):
                    turn.permission((ip, 12345), forbidden=True)
                    turn.bind((ip, 12345), forbidden=True)

    def test_relay_to_relay(self):
        with Turn("udp", self.child) as child, Turn("tls", self.parent) as parent:
            child.allocate()
            parent.allocate()
            self.assertNotEqual(child.address, parent.address)
            child.bind(parent.address)
            parent.bind(child.address)
            payload = os.urandom(101)
            child.send_channel(payload)
            parent.receive_channel(payload)
            payload = os.urandom(103)
            parent.send_channel(payload)
            child.receive_channel(payload)

    def test_user_quota(self):
        with ExitStack() as stack:
            for _ in range(4):
                turn = stack.enter_context(Turn("udp", self.quota))
                turn.allocate()
            turn = stack.enter_context(Turn("udp", self.quota))
            turn.allocate(expected_error=486)
            # Ein anderer Benutzer bleibt unabhängig von der Benutzerquote.
            other = stack.enter_context(Turn("udp", self.quota_peer))
            other.allocate()
            # Die Quote muss nach der expliziten Freigabe wieder nutzbar sein.
            stack.close()
        with Turn("udp", self.quota) as again:
            again.allocate()

    def test_ipv6_allocation_unavailable(self):
        with Turn("udp", self.child) as turn:
            turn.challenge()
            attrs = attr(TRANSPORT, b"\x11\x00\x00\x00") + attr(0x0017, b"\x02\x00\x00\x00")
            kind, values = turn.request(ALLOCATE, attrs)
            self.assertEqual(kind, ALLOCATE | 0x0110)
            self.assertIn(error_code(values), (440, 508))


if __name__ == "__main__":
    unittest.main(verbosity=2)
