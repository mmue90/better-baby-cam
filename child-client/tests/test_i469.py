"""I4.6.9 – Erneuerung, Nachlauf und Picamera2 ohne Hardware."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from uuid import uuid4

from babycam.core.local_events import LocalEvents
from babycam.core.session_lease import SessionLease, candidate
from babycam.media.standby import StandbyBridge, Viewer
from babycam.media.video_encoder import VideoEncoder


class StandbyRegression(unittest.TestCase):
    def test_clock_after_atomic_replace(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "proof"
            owner = str(uuid4()), str(uuid4())
            event = str(uuid4())
            lease = SessionLease(path, standby=True)
            lease.renew(*owner, event, 2.01, 2.0, 2.0)
            self.assertIsNone(candidate(event, 2.0, path))
            self.assertEqual(candidate(event, lambda: 2.02, path), owner)
            self.assertIsNone(candidate(event, lambda: 2.009, path))
            self.assertIsNone(candidate(event, lambda: 3.02, path))

    def test_hold_does_not_extend_on_missing_samples(self):
        window = LocalEvents(30, 0, network=True)
        records = {k: dict(active=False, last_event_at=None) for k in ("motion", "vox")}
        records["motion"].update(active=True, last_event_at=1.0)
        window.update(records, 1.0, monitoring=True)
        records["motion"].update(active=False, last_event_at=None)
        self.assertEqual(window.update(records, 20, monitoring=True).state, "HOLD")
        records["vox"]["last_event_at"] = 21.0
        window.update(records, 21, monitoring=True)
        self.assertEqual(window.sources, {"motion", "vox"})
        self.assertEqual(window.window, 1)
        self.assertTrue(window.update(records, 50.99, monitoring=True).requested)
        self.assertFalse(window.update(records, 51, monitoring=True).requested)
        records["motion"]["last_event_at"] = 52.0
        window.update(records, 52, monitoring=True)
        window.update(records, 53, monitoring=False)
        self.assertFalse(window.update(records, 54, monitoring=True).requested)

    @patch("babycam.media.standby.monotonic")
    @patch("babycam.media.standby.snapshot")
    @patch("babycam.media.standby.current_proof")
    def test_continuous_renewal_and_revocation(self, proof, snapshot, clock):
        bridge = StandbyBridge()
        bridge.worker = Mock()
        v = Viewer.__new__(Viewer)
        v.lib = Mock()
        v.owner = ("phone", "session")
        v.number = 1
        v.heartbeat = 10.0
        v.event = None
        v.dead = False
        v.sequence = v.confirmed = v.until = 0
        v.started = set()
        v.tokens = {}
        v.lanes = {"video": 1, "audio": 2}
        bridge.viewers.add(v)
        snapshot.return_value = {"_event_id": "a", "supervision": "MONITORING"}
        for step in range(500):
            now = 1 + step / 10
            clock.return_value = now
            proof.return_value = now + 1, "a"
            bridge.poll_owner()
            v.acknowledge(1, now)
            self.assertTrue(v.permitted(now))
            self.assertEqual(v.sequence, 1)
        self.assertEqual(proof.call_count, 500)
        proof.return_value = now + 1, None
        bridge.poll_owner()
        self.assertFalse(v.permitted(now))
        self.assertFalse(v.dead)
        proof.return_value = now + 1, "a"
        bridge.poll_owner()
        self.assertFalse(v.permitted(now))
        self.assertEqual(v.sequence, 2)
        v.acknowledge(2, now)
        clock.return_value = now + 0.36
        bridge.poll_owner()
        self.assertFalse(v.permitted(now + 0.36))
        self.assertEqual(v.sequence, 3)
        proof.return_value = 0, None
        bridge.poll_owner()
        self.assertTrue(v.dead)

    def test_picamera_force_requires_live_encoder(self):
        video = VideoEncoder(None)
        video._encoder = Mock(spec=["force_key_frame"])
        self.assertFalse(video.request_idr())
        video._accepting.set()
        self.assertTrue(video.request_idr())
        video.failed.set()
        self.assertFalse(video.request_idr())
        video._encoder.force_key_frame.assert_called_once_with()
