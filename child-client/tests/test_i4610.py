"""I4.6.10 – Netzwechsel, Last und unvollständige Antworten ohne Hardware."""

import os
import runpy
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from babycam.media.standby import RouteWatch, read_ack
from babycam.media.video_encoder import video_bitrate
from babycam.media.webrtc_lab import LabError


class TransportTests(unittest.TestCase):
    def test_fragmented_ack_load(self):
        sock = Mock()
        channel = SimpleNamespace(conn=sock, pending=bytearray())
        tick = Mock()
        for number in range(1000):
            data = number.to_bytes(4, "big")
            sock.recv.side_effect = [data[:1], TimeoutError(), data[1:]]
            self.assertEqual(read_ack(channel, tick), number)
        self.assertEqual(tick.call_count, 3000)
        sock.recv.side_effect = [b"\x00", b""]
        with self.assertRaises(EOFError):
            read_ack(channel, tick)

    @patch("babycam.media.standby.monotonic")
    def test_route_stale_and_failure(self, clock):
        check = Mock()
        watch = RouteWatch(check)
        clock.return_value = 10
        watch.refresh()
        watch.verify()
        clock.return_value = 11
        with self.assertRaises(LabError):
            watch.verify()
        watch.refresh()
        check.side_effect = OSError()
        self.assertFalse(watch.refresh())
        with self.assertRaises(LabError):
            watch.verify()

    def test_wifi_allowlist(self):
        script = Path(__file__).resolve().parents[1] / "scripts/i45_sample.py"
        fields = runpy.run_path(str(script))["wifi_fields"]
        raw = "SSID: secret\nsignal: -64 dBm\ntx bitrate: 54.0 MBit/s\ntx failed: secret"
        self.assertEqual(fields(raw), {"rssi_dbm": "-64", "tx_mbps": "54.0"})

    def test_bitrate(self):
        for rate in (1500000, 2000000, 3000000):
            with patch.dict(os.environ, BABYCAM_VIDEO_BPS=str(rate)):
                self.assertEqual(video_bitrate(), rate)
        with patch.dict(os.environ, BABYCAM_VIDEO_BPS="0"), self.assertRaises(ValueError):
            video_bitrate()
