# SPDX-License-Identifier: GPL-3.0-or-later
"""INA219, Fehlerisolation und Frische ohne echte USV."""

import ctypes
import os
import unittest
from collections import deque
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from babycam.core import ups


class UpsTests(unittest.TestCase):
    def test_smbus_word(self):
        def ioctl(fd, command, arg):
            if command == ups.I2C_SLAVE:
                self.assertEqual(arg, 0x43)
                return
            self.assertEqual(command, ups.I2C_SMBUS)
            self.assertEqual((arg.read_write, arg.size), (1, 3))
            word = {0: 0x399F, 2: (900 << 3) | 2}[arg.command]
            ctypes.memmove(arg.data, word.to_bytes(2, "big"), 2)

        with patch.object(ups, "DEVICE", os.devnull), patch.object(ups.fcntl, "ioctl", ioctl):
            self.assertEqual(ups.voltage_mv(), 3600)

    def test_invalid_registers(self):
        with patch.object(ups, "DEVICE", os.devnull), patch.object(ups.fcntl, "ioctl"):
            for words in ([0], [7, 7200], [7, 7203]):
                with patch.object(ups, "read_word", side_effect=words):
                    with self.assertRaises(ValueError):
                        ups.voltage_mv()

    def test_range(self):
        for mv, percent in ((2900, 0), (3120, 10), (3240, 20), (3600, 50), (4200, 100)):
            self.assertEqual(ups.estimate(mv), percent)
        for value in (0, 5000, 8400, True, 3200.5):
            with self.assertRaises(ValueError):
                ups.estimate(value)

    def test_filter_and_recovery(self):
        window = deque(maxlen=3)
        samples = iter((3600, 3600, 4200, 0, 3800))
        values = [ups.sample(window, lambda: next(samples)) for _ in range(5)]
        self.assertEqual(values, [3600, 3600, 3600, None, 3800])
        with patch.object(ups, "voltage_mv", side_effect=OSError):
            self.assertIsNone(ups.sample(window, ups.voltage_mv))
        self.assertFalse(window)

    def test_atomic_snapshot(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "sample.json"
            self.assertFalse(ups.battery(path)["measurement_valid"])
            ups.publish(path, 10, 3600)
            self.assertEqual(path.stat().st_mode & 0o777, 0o640)
            self.assertEqual(
                ups.battery(path, lambda: 24),
                dict(percent=50, measurement_valid=True, external_power=None, charging=None),
            )
            for now in (9, 25):
                self.assertIsNone(ups.battery(path, lambda now=now: now)["percent"])
            ups.publish(path, 10, None)
            self.assertIsNone(ups.battery(path, lambda: 11)["percent"])
            for raw in (b"{", b'{"mv":true,"at":10}', bytes(129)):
                path.write_bytes(raw)
                self.assertIsNone(ups.battery(path, lambda: 11)["percent"])
            path.unlink()
            os.mkfifo(path)
            self.assertIsNone(ups.battery(path)["percent"])
