"""Vorprüfung ohne Windows-, WSL- oder Docker-Abhängigkeit."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import uuid

spec = importlib.util.spec_from_file_location(
    "preflight", Path(__file__).resolve().parents[1] / "wsl" / "preflight.py")
preflight = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preflight)


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for i in (1, 2):
            folder = self.root / f"server-{i}"
            folder.mkdir()
            for filename in ("server.key", "server.pem", "ca.pem"):
                (folder / filename).write_text("synthetic placeholder")
                (folder / filename).chmod(0o600)
            config = dict(bind_address="192.168.1.50", port=8442+i,
                          server_id=str(uuid.uuid4()), server_cert="server.pem",
                          server_key="server.key", ca_cert="ca.pem", mdns=True)
            (folder / "config.json").write_text(json.dumps(config))

    def test_two_servers(self):
        preflight.validate_servers(self.root, 2, {"192.168.1.50"})

    def test_wrong_interface(self):
        with self.assertRaises(ValueError):
            preflight.validate_servers(self.root, 2, {"192.168.1.51"})

    def test_wrong_explicit_address(self):
        with self.assertRaises(ValueError):
            preflight.validate_servers(self.root, 2, {"192.168.1.50"}, "192.168.1.51")

    def test_duplicate_ports(self):
        path = self.root / "server-2/config.json"
        config = json.loads(path.read_text())
        config["port"] = 8443
        path.write_text(json.dumps(config))
        with self.assertRaises(ValueError):
            preflight.validate_servers(self.root, 2, {"192.168.1.50"})

    def test_no_extra_keys_in_mount(self):
        (self.root / "server-1/ca.key").touch()
        with self.assertRaises(ValueError):
            preflight.validate_servers(self.root, 2, {"192.168.1.50"})

    def test_unsafe_permissions(self):
        (self.root / "server-1/server.key").chmod(0o644)
        with self.assertRaises(ValueError):
            preflight.validate_servers(self.root, 1, {"192.168.1.50"})

    def test_no_overwrite(self):
        with self.assertRaises(ValueError):
            preflight.validate_root(self.root, create=True)

    def test_invalid_addresses(self):
        for address in ("127.0.0.1", "0.0.0.0", "224.0.0.251", "8.8.8.8"):
            with self.subTest(address=address), self.assertRaises(ValueError):
                preflight.lan_address(address)
