# SPDX-License-Identifier: GPL-3.0-or-later
"""Wegwerf-Identitäten für den automatischen Android-Export."""

import json
import secrets
import stat
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.serialization import pkcs12

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    from a3b_support.lab import pki
    from repack_lab_identity import repackage


class AndroidExport(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "lab"
        self.passwords = [secrets.token_hex(18).encode(), "Übung mit Leerzeichen".encode()]

    def generate(self):
        pki.generate(
            self.root, "192.168.10.2", 8443, 2, self.passwords, secrets.token_hex().encode()
        )

    def test_clients_and_manual_repack(self):
        self.generate()
        config = json.loads((self.root / "server-1/config.json").read_text())
        for index, password in enumerate(self.passwords, 1):
            folder = self.root / f"client-{index}"
            bundle = folder / "client.p12"
            self.assertEqual(stat.S_IMODE(bundle.stat().st_mode), 0o600)
            data = bundle.read_bytes()
            parsed = pkcs12.load_pkcs12(data, password)
            self.assertEqual(parsed.cert.friendly_name, b"babycam-lab-client")
            self.assertEqual(len(parsed.additional_certs), 1)
            ca = x509.load_pem_x509_certificate((folder / "ca.pem").read_bytes())
            self.assertEqual(parsed.additional_certs[0].certificate, ca)
            identity = config["allowed_clients"][index - 1]
            self.assertEqual(pki.pin(parsed.cert.certificate), identity["spki_sha256"])
            with self.assertRaises(ValueError):
                pkcs12.load_pkcs12(data, b"wrong")
            copy = folder / "copy.p12"
            repackage(folder, password, copy)
            self.assertEqual(pkcs12.load_pkcs12(copy.read_bytes(), password).cert, parsed.cert)
            self.assertEqual(bundle.read_bytes(), data)
        with self.assertRaises(FileExistsError):
            self.generate()

    def test_export_failure_leaves_no_pki(self):
        with patch.object(pki.subprocess, "run", side_effect=FileNotFoundError):
            with self.assertRaises(FileNotFoundError):
                self.generate()
        self.assertFalse(self.root.exists())

    def test_invalid_second_password(self):
        self.passwords[1] = b"bad-password\nsecond"
        with self.assertRaises(ValueError):
            self.generate()
        self.assertFalse(self.root.exists())

    def test_legacy_import_keeps_identity(self):
        self.generate()
        folder = self.root / "client-1"
        password = self.passwords[0]
        bundle = folder / "client.p12"
        key, leaf, chain = pkcs12.load_key_and_certificates(bundle.read_bytes(), password)
        legacy = pkcs12.serialize_key_and_certificates(
            b"legacy", key, leaf, chain, serialization.BestAvailableEncryption(password)
        )
        bundle.write_bytes(legacy)
        target = folder / "android.p12"
        repackage(folder, password, target)
        self.assertEqual(pkcs12.load_pkcs12(target.read_bytes(), password).cert.certificate, leaf)
        self.assertEqual(bundle.read_bytes(), legacy)
