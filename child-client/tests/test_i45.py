"""I4.5 – echte IPC-Gates mit synthetischen Fortschrittsmeldungen."""

import unittest
from time import monotonic
from unittest.mock import Mock

from babycam.common.protocol_v5 import ANALYSES, ENCODERS, NAMES
from babycam.core.ipc_v5 import ComponentState
from babycam.media.event_bridge import EventBridge

PAIR = (1, 1)
BOTH = (PAIR, PAIR)
OFF = (None, None)
OWNER = ("viewer", "session", "event")


def publication(now):
    records = {}
    for name in NAMES:
        off = name in ENCODERS
        records[name] = dict(
            generation=list(PAIR),
            state="OFF" if off else "HEALTHY",
            reason=None,
            observed_at=now,
            state_since=now,
            progress_at=None if off else now,
            count=0 if off else 1,
            active=False if name in ANALYSES else None,
            last_event_at=None,
        )
    return {"published_at": now, "components": records}


class EventTests(unittest.TestCase):
    def setup_bridge(self, network=True):
        self.bridge = EventBridge(network=network)
        self.epoch = self.bridge.connect()
        self.bridge.publish(publication(monotonic()))
        self.bridge.exchange(self.epoch, OFF)
        self.bridge.update_owner(OWNER, monotonic() + 1)
        for channel in ("video", "audio"):
            self.assertTrue(self.bridge.ack_off(self.epoch, channel, PAIR))

    def request(self, pair=BOTH):
        data = self.bridge.exchange(self.epoch, pair)
        return tuple(bool(data["granted"][k]) for k in ("video", "audio"))

    def test_native_binding_after_prime(self):
        self.setup_bridge()
        attempt = self.bridge.attach(*OWNER[:2])
        lib = Mock()
        self.bridge.begin_native(attempt, lib)
        self.assertEqual(self.request(), (True, True))
        gate = Mock()
        self.bridge.bind_gate(attempt, gate)
        calls = gate.grant.call_args_list
        self.assertEqual({call.args[0] for call in calls}, {"video", "audio"})
        for call in calls:
            self.assertEqual(call.args[1:3], (self.epoch, PAIR))
            self.assertGreater(call.args[3], 0)
        self.bridge.disconnect()
        self.assertTrue(attempt.is_set())
        lib.bc_close.assert_called_once()
        self.bridge.detach(attempt)
        self.assertIsNone(self.bridge.native_gate)

    def test_discard(self):
        self.setup_bridge(False)
        with self.assertRaises(ValueError):
            self.bridge.attach(*OWNER[:2])
        self.assertEqual(self.request(), (True, True))
        self.bridge.update_owner(None, monotonic())
        self.assertEqual(self.bridge.desired()[1:3], OFF)

    def test_peer_and_session(self):
        self.setup_bridge()
        for args in (("other", "session"), ("viewer", "old")):
            with self.assertRaises(ValueError):
                self.bridge.attach(*args)
        self.assertEqual(self.request(), (False, False))
        attempt = self.bridge.attach(*OWNER[:2])
        with self.assertRaises(ValueError):
            self.bridge.attach(*OWNER[:2])
        self.assertEqual(self.request(), (True, True))
        self.bridge.detach(attempt)
        self.assertTrue(attempt.is_set())
        self.assertEqual(self.bridge.desired()[1:3], OFF)
        self.bridge.attach(*OWNER[:2])
        self.assertEqual(self.request(), (False, False))

    def test_expiry(self):
        self.setup_bridge()
        attempt = self.bridge.attach(*OWNER[:2])
        self.assertEqual(self.request(), (True, True))
        self.bridge.update_owner(OWNER, monotonic() - 0.1)
        self.assertTrue(attempt.is_set())
        self.assertEqual(self.request(), (False, False))

    def test_reconnect(self):
        self.setup_bridge()
        old = self.bridge.attach(*OWNER[:2])
        self.bridge.update_owner(("viewer", "new", "event"), monotonic() + 1)
        self.assertTrue(old.is_set())
        fresh = self.bridge.attach("viewer", "new")
        self.bridge.detach(old)
        self.assertFalse(fresh.is_set())
        self.bridge.update_owner(("viewer", "new", "next"), monotonic() + 1)
        self.assertTrue(fresh.is_set())

    def test_no_ipc(self):
        self.setup_bridge()
        self.bridge.attach(*OWNER[:2])
        self.assertEqual(self.request(), (True, True))
        attempt = self.bridge.attempt
        self.bridge.disconnect(self.epoch)
        self.assertTrue(attempt.is_set())
        self.assertEqual(self.bridge.desired()[1:3], OFF)

    def test_core_orders_real_grants(self):
        bridge = EventBridge(network=True)
        core = ComponentState(30)
        epoch = bridge.connect()
        now = monotonic()
        status = publication(now)
        status["components"]["motion"].update(active=True, last_event_at=now)
        bridge.publish(status)
        bridge.exchange(epoch, OFF)
        bridge.update_owner(OWNER, now + 1)
        for channel in ("video", "audio"):
            self.assertTrue(bridge.ack_off(epoch, channel, PAIR))
        core.update(bridge.exchange(epoch, OFF), monotonic())
        self.assertEqual(core.requests(monotonic(), permitted=False), OFF)
        first = core.requests(monotonic(), permitted=True)
        self.assertEqual(first, (PAIR, None))
        self.assertIsNone(bridge.exchange(epoch, first)["granted"]["video"])
        bridge.attach(*OWNER[:2])
        self.assertEqual(bridge.exchange(epoch, first)["granted"]["video"], list(PAIR))
        now = monotonic()
        status["published_at"] = now
        status["components"]["h264"].update(
            state="ACTIVE", state_since=now, observed_at=now, count=1, progress_at=now
        )
        bridge.publish(status)
        core.update(bridge.exchange(epoch, first), monotonic())
        self.assertEqual(core.requests(monotonic(), permitted=True), BOTH)
        self.assertEqual(bridge.exchange(epoch, BOTH)["granted"]["audio"], list(PAIR))
        bridge.update_owner(None, monotonic())
        self.assertEqual(bridge.desired()[1:3], OFF)


def test_media_tls():
    import os
    import socket
    import ssl
    import sys
    from concurrent.futures import ThreadPoolExecutor
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from unittest.mock import patch
    from uuid import uuid4

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.serialization import pkcs12

    scripts = Path(__file__).resolve().parents[1] / "scripts"
    with patch.object(sys, "path", [str(scripts), str(scripts / "a3b_support"), *sys.path]):
        from event_host import ALPN, EventHost
        from lab.pki import generate
        from lab.security import dns_name, read_config

        with TemporaryDirectory() as temp:
            password = b"temporary-i45-test"
            folder = Path(temp) / "pki"
            generate(folder, "127.0.0.1", 8443, 1, [password], password, mdns=False)
            directory = folder / "server-1"
            config = read_config(directory / "config.json")
            config["server_key"].chmod(0o400)
            viewer = next(iter(config["allowed_clients"]))
            env = dict(
                CREDENTIALS_DIRECTORY=str(directory),
                BABYCAM_PHONE="127.0.0.1",
                BABYCAM_VIEWER=viewer,
            )
            with patch.dict(os.environ, env):
                host = EventHost()
            key, cert, _ = pkcs12.load_key_and_certificates(
                (folder / "client-1/client.p12").read_bytes(), password
            )
            pem = serialization.Encoding.PEM
            bundle = Path(temp) / "test.pem"
            bundle.write_bytes(
                cert.public_bytes(pem)
                + key.private_bytes(
                    pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
                )
            )
            tls = ssl.create_default_context(cafile=str(config["ca_cert"]))
            tls.load_cert_chain(bundle)
            name = dns_name(config["server_id"])

            def server(sock):
                with host.context.wrap_socket(sock, server_side=True) as conn:
                    return host.authenticate(conn)

            for protocol in (ALPN, "babycam-real-media-lab/3"):
                tls.set_alpn_protocols([protocol])
                left, right = socket.socketpair()
                left.settimeout(4)
                right.settimeout(4)
                with left, right, ThreadPoolExecutor(1) as pool:
                    check = pool.submit(server, left)
                    with tls.wrap_socket(right, server_hostname=name) as client:
                        if protocol == ALPN:
                            sid = str(uuid4())
                            client.sendall(sid.encode("ascii"))
                            assert check.result(timeout=5) == (viewer, sid)
                        else:
                            try:
                                check.result(timeout=5)
                            except ValueError as exc:
                                assert str(exc) == "ALPN"
                            else:
                                raise AssertionError("Fremdes Profil akzeptiert")
