"""Native Übergabe mit synthetischen Testdaten und deterministischer Uhr."""

import ctypes
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from babycam.media.encoded_handoff import AUDIO_CLOCK, VIDEO_CLOCK, EncodedUnit
from babycam.media.native.encoded import bind
from babycam.media.runtime_encoded import RuntimeEncodedOutput
from babycam.media.track_watch import TrackWatch

PAIR = (1, 1)
IDR = b"\x00\x00\x01\x67\x42\xc0\x28\x00\x00\x01\x68\x01\x00\x00\x01\x65\x01"
DELTA = b"\x00\x00\x01\x41\x01"


class Recovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path(__file__).resolve().parents[1] / "native/src/encoded_queue.c"
        with TemporaryDirectory() as root:
            target = Path(root) / "ring.so"
            subprocess.run(
                ["cc", "-Wall", "-Wextra", "-Werror", "-fPIC", "-shared", source, "-o", target],
                check=True,
            )
            cls.lib = bind(ctypes.CDLL(str(target)))

    def setUp(self):
        self.now = 1_000_000_000
        self.bridge = Mock()
        self.bridge.authorization.return_value = (1, PAIR, None)
        self.bridge.resume_track.side_effect = lambda *_: self.now
        self.output = RuntimeEncodedOutput(self.bridge, clock=lambda: self.now)
        self.output.ring_lib = self.lib
        self.session = self.output.begin()

    def submit(self, n, data=None, age=0):
        at = self.now - age
        if data:
            unit = EncodedUnit(
                n, n * 40000000, 40000000, at, at, VIDEO_CLOCK, data, data == IDR, at, at, at
            )
            return self.output.offer(self.session, "video", 1, PAIR, unit)
        unit = EncodedUnit(n, n * 20000000, 20000000, at, at, AUDIO_CLOCK, b"\x98" + bytes(79))
        return self.output.offer(self.session, "audio", 1, PAIR, unit)

    def test_isolated_recovery(self):
        self.assertTrue(self.submit(0))
        self.assertTrue(self.submit(0, IDR))
        self.now += 40000000
        self.assertFalse(self.submit(2))
        self.bridge.block_track.assert_called_once_with("audio", (1, PAIR))
        self.assertIsNotNone(self.output.take(self.session, "video"))
        self.now += 249999999
        self.output.supervise(self.session, "audio", True)
        self.assertFalse(self.submit(3))
        self.now += 1
        self.output.supervise(self.session, "audio", True)
        self.assertFalse(self.submit(4, age=1))
        self.assertTrue(self.submit(5))
        self.assertEqual(self.output.take(self.session, "audio")[1].sequence, 5)
        self.assertEqual(self.output.report()["audio"]["last_fault"], "runtime_sequence_invalid")

    def test_video_requires_fresh_idr(self):
        self.assertTrue(self.submit(0, IDR))
        self.now += 501000000
        self.assertIsNone(self.output.take(self.session, "video"))
        self.now += 500000000
        self.output.supervise(self.session, "video", False)
        self.assertFalse(self.submit(7, IDR, 1))
        self.assertFalse(self.submit(8, DELTA))
        self.assertTrue(self.submit(9, IDR))

    def test_overflow_then_withdrawal(self):
        for i in range(17):
            self.now += 20000000
            self.assertEqual(self.submit(i), i < 16)
        self.assertEqual(self.output.report()["audio"]["fault"], "runtime_queue_overflow")
        self.bridge.authorization.return_value = (1, None, None)
        self.now += 300000000
        self.output.supervise(self.session, "audio", True)
        self.bridge.resume_track.assert_not_called()
        self.assertFalse(self.submit(10))

    def test_parallel_delay_matrix(self):
        for delay in (50, 100, 150, 200, 250, 350, 500):
            with self.subTest(delay=delay):
                self.output.end(self.session)
                self.session = self.output.begin()
                for ms in range(0, delay, 20):
                    self.now += 20_000_000
                    self.assertEqual(self.submit(ms // 20), ms < 320)
                    if not ms % 40:
                        data = DELTA if ms else IDR
                        self.assertEqual(self.submit(ms // 40, data), ms < 320)
                for kind, step in (("audio", 20), ("video", 40)):
                    track = self.output.report()[kind]
                    if delay > 320:
                        self.assertEqual(track["fault"], "runtime_queue_overflow")
                        self.assertIsNone(self.output.take(self.session, kind))
                    else:
                        for index in range((delay + step - 1) // step):
                            _, unit = self.output.take(self.session, kind)
                            self.assertEqual(unit.sequence, index)
                self.bridge.authorization.return_value = (1, None, None)
                self.assertFalse(self.submit(99))
                self.assertFalse(self.submit(99, IDR))
                self.bridge.authorization.return_value = (1, PAIR, None)

    def test_direct_transfer_and_retire(self):
        send = self.output.distribute = Mock()
        self.assertTrue(self.submit(0))
        self.assertEqual(send.call_count, 1)
        self.assertIsNone(self.output.take(self.session, "audio"))
        self.output.retire("audio", 1, PAIR)
        self.bridge.block_track.assert_called_once_with("audio", (1, PAIR))
        self.assertFalse(self.submit(1))
        self.assertEqual(send.call_count, 1)

    def test_watch(self):
        for kind, warn, retry in (("audio", 120, 250), ("video", 250, 500)):
            watch = TrackWatch(kind, 0, 10)
            self.assertEqual(watch.observe(warn * 1000000, 10)[0], "warning")
            self.assertEqual(watch.observe(retry * 1000000, 10)[0], "retry")
            self.assertEqual(watch.observe(1000000000, 10)[0], "degraded")
            self.assertEqual(watch.observe(1100000000, 11), ("recovered", 1100))
            self.assertEqual(watch.observe(1101000000, 11), (None, 1))

    def test_ring_wrap_and_stale_claim(self):
        for i in range(1000):
            self.now += 20000000
            if i % 100 == 0:
                self.assertTrue(self.output.renew(self.session))
            self.assertTrue(self.submit(i))
            token, item = self.output.take(self.session, "audio")
            self.assertEqual(item.sequence, i)
        self.assertEqual(self.output.paths["audio"].queue.stats()["taken"], 1000)
        self.output.fail(self.session, "audio", 1, PAIR, "test")
        self.now += 250000000
        self.output.supervise(self.session, "audio", False)
        self.assertFalse(self.output.current(self.session, "audio", token, item))

    def test_repeated_video_recovery(self):
        for cycle in range(3):
            self.assertTrue(self.submit(10 * cycle, IDR))
            self.now += 40000000
            self.assertFalse(self.submit(10 * cycle + 2, DELTA))
            self.now += 500000000
            self.output.supervise(self.session, "video", True)
        self.assertEqual(self.output.paths["video"].revision, 3)
        self.assertTrue(self.submit(30, IDR))


class IndependentPeers(unittest.TestCase):
    def test_only_stalled_peer_and_track_are_closed(self):
        from unittest.mock import patch

        from babycam.media.standby import StandbyBridge

        bridge = StandbyBridge()
        bridge._prune = Mock()
        bridge._granted = {"audio": PAIR, "video": PAIR}
        first, second = Mock(), Mock()
        for viewer in (first, second):
            viewer.permitted.return_value = True
            viewer.watches = {}
            viewer.floors = {}
            viewer.lanes = {"audio": 0, "video": 1}
            viewer.lib.bc_lane_stat.return_value = 10
            bridge.viewers.add(viewer)
        with patch("babycam.media.standby.monotonic_ns") as clock:
            clock.return_value = 1000000000
            bridge.watch_tracks()
            clock.return_value += 270000000
            second.lib.bc_lane_stat.return_value = 15
            first.lib.bc_lane_stat.side_effect = lambda lane, _: 10 if lane == 0 else 15
            bridge.watch_tracks()
            first.close_path.assert_called_once_with("audio")
            second.close_path.assert_not_called()
            self.assertFalse(bridge.request_idr.is_set())
            clock.return_value += 510000000
            first.lib.bc_lane_stat.side_effect = lambda lane, _: 20 if lane == 0 else 15
            second.lib.bc_lane_stat.return_value = 20
            bridge.watch_tracks()
            first.close_path.assert_called_with("video")
            self.assertTrue(bridge.request_idr.is_set())
            second.close_path.assert_not_called()
            for viewer in (first, second):
                viewer.permitted.return_value = False
            self.assertIsNone(bridge.resume_track("audio", (bridge._epoch, PAIR)))
