"""I4.6 – isolierte Nachweise, Fristen, Pfadwiderruf und Rahmen."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from babycam.core.session_lease import SessionLease, candidate
from babycam.media.standby import StandbyBridge, Viewer, proof, read_ack
from babycam.media.webrtc_lab import LabError


def viewer():
    v = Viewer.__new__(Viewer)
    v.lib = Mock()
    v.number = 1
    v.heartbeat = 10.0
    v.confirmed = v.sequence = 0
    v.event = None
    v.lanes = {"audio": 1, "video": 2}
    v.tokens = {}
    v.started = set()
    v.dead = False
    return v


class StandbyTests(unittest.TestCase):
    def test_idle_only_authenticates_transport(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "one"
            lease = SessionLease(path, standby=True)
            peer, sid, event = (str(uuid4()) for _ in range(3))
            with patch("babycam.media.standby.slots", return_value=[path]):
                lease.renew(peer, sid, None, 2.0, 2.0, 2.0)
                self.assertIsNone(candidate(None, 2.1, path))
                self.assertEqual(proof((peer, sid), 2.1), 3.0)
                self.assertFalse(proof((peer, sid), 2.1, event))
                lease.renew(peer, sid, event, 2.2, 2.2, 2.2)
                self.assertTrue(proof((peer, sid), 2.3, event))
                self.assertFalse(proof((peer, sid), 2.3, str(uuid4())))
                self.assertFalse(proof((peer, str(uuid4())), 2.3, event))
                self.assertFalse(proof((peer, sid), 3.2, event))
                lease.clear()
                self.assertFalse(proof((peer, sid), 2.3))

    def test_new_window_needs_ack(self):
        v = viewer()
        for i in range(1, 101):
            v.change(str(i), 9)
            self.assertFalse(v.permitted(1))
            self.assertEqual(v.acknowledge(i - 1, 1), i)
            self.assertFalse(v.permitted(1))
            v.acknowledge(i, 1)
            self.assertTrue(v.permitted(1))
            self.assertFalse(v.permitted(2.5))
            v.change(None, 0)
            self.assertFalse(v.permitted(1))

    def test_revoke_only_one_receiver_and_one_track(self):
        bridge = StandbyBridge()
        a, b = viewer(), viewer()
        bridge.viewers.update([a, b])
        for v in (a, b):
            v.change("a", 9)
            v.acknowledge(1, 1)
            v.started.update(v.lanes)
        a.change(None, 0)
        self.assertTrue(bridge._permit_requests(1))
        self.assertFalse(a.started)
        self.assertEqual(b.started, {"video", "audio"})
        bridge._revoke("video")
        self.assertEqual(b.started, {"audio"})
        bridge.disconnect()
        self.assertFalse(b.started)

    def test_ack_bounds(self):
        v = viewer()
        with self.assertRaises(RuntimeError):
            v.acknowledge(1, 1)
        with self.assertRaises(RuntimeError):
            v.acknowledge(0, 10)
        channel = SimpleNamespace(pending=bytearray(5), conn=Mock())
        with self.assertRaises(LabError):
            read_ack(channel, lambda: None)
        channel.pending.clear()
        channel.conn.recv.side_effect = [bytes(2), bytes([0, 3])]
        self.assertEqual(read_ack(channel, lambda: None), 3)
