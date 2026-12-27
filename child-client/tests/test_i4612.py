# SPDX-License-Identifier: GPL-3.0-or-later
"""Messpfad und Start ohne Geräte prüfen."""

import os
import runpy
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

from babycam.media.component_health import ComponentGeneration
from babycam.media.video_components import EncoderSession


class Startup(unittest.TestCase):
    def test_revocation_while_starting(self):
        entered, finish = Event(), Event()
        encoder = Mock()
        permitted = Mock(return_value=True)
        publish = Mock()

        def start():
            entered.set()
            finish.wait(2)

        encoder.start.side_effect = start
        session = EncoderSession(
            None,
            ComponentGeneration(1, 1),
            lambda _: encoder,
            permitted=permitted,
            on_frame=publish,
        )
        session.start(background=True)
        try:
            self.assertTrue(entered.wait(1))
            permitted.return_value = False
        finally:
            finish.set()
            session.close()
        publish.assert_not_called()
        encoder.stop.assert_called_once()
        self.assertTrue(session.cleanup_safe)

    def test_process_identity_and_no_children(self):
        script = Path(__file__).resolve().parents[1] / "scripts/i45_sample.py"
        sample = runpy.run_path(str(script))
        pid = os.getpid()
        born, _ = sample["process"](pid)
        cache = {"test": (pid, born, 0)}
        history = {}
        with patch("subprocess.Popen", side_effect=AssertionError):
            for _ in range(10):
                row = sample["lightweight"]("test", cache, history, False)
                self.assertEqual(row[3], pid)
                self.assertIsNone(row[7])
                sample["wireless"]()
            self.assertIsNotNone(row[5])
            cache["test"] = pid, born + 1, 0
            with self.assertRaises(ValueError):
                sample["lightweight"]("test", cache, history, False)

    def test_radio_allowlist(self):
        import struct

        script = Path(__file__).resolve().parents[1] / "scripts/i45_sample.py"
        sample = runpy.run_path(str(script))
        data = struct.pack("=HHb3x", 5, 7, -59) + struct.pack("=HHI", 8, 11, 42)
        data += struct.pack("=HH8s", 12, 100, b"private")
        self.assertEqual(sample["station"](data), {"rssi_dbm": -59, "retries": 42})
        with self.assertRaises(ValueError):
            sample["station"](bytes(4))
