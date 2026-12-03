import json
import unittest
import uuid
from lab.protocol import Bucket, Progress, ProtocolError, decode, validate, envelope
from lab.server import State


class ProtocolTests(unittest.TestCase):
    def test_duplicates_and_invalid_json(self):
        for raw in ('{"x":1,"x":2}', '{"x":NaN}', '[1]', b'{}', '{"x":Infinity}'):
            with self.subTest(raw=raw), self.assertRaises(ProtocolError):
                decode(raw)

    def test_message_binding(self):
        peer, boot, session = (str(uuid.uuid4()) for _ in range(3))
        data = envelope("heartbeat", peer, boot, session, sequence=1, uptime_ms=0, state="monitoring")
        self.assertEqual(validate(decode(json.dumps(data)), peer, boot, session), "heartbeat")
        for changed in (dict(sequence=True), dict(version=True), dict(session_id=str(uuid.uuid4())),
                        dict(boot_id=str(uuid.uuid4())), dict(extra=1)):
            with self.assertRaises(ProtocolError):
                validate(data | changed, peer, boot, session)

    def test_progress(self):
        p = Progress(0, 0)
        self.assertTrue(p.heartbeat(1, 10, 1))
        self.assertFalse(p.heartbeat(1, 10, 3))
        p.sent(1, 1)
        p.sent(2, 3)
        self.assertFalse(p.ack(1, 3))
        self.assertTrue(p.ack(2, 3))
        self.assertFalse(p.ack(2, 4))
        self.assertEqual(p.severity(5), "warning")
        self.assertEqual(p.severity(7), "alarm")

    def test_rate(self):
        bucket = Bucket(0)
        for _ in range(16):
            bucket.take(0)
        with self.assertRaises(ProtocolError):
            bucket.take(0)
        bucket.take(0.125)

    def test_sensor_and_battery(self):
        state = State()
        state.apply("sensor camera fail")
        self.assertFalse(state.healthy())
        state.apply("normal")
        self.assertTrue(state.healthy())
        state.apply("battery unknown")
        self.assertIsNone(state.snapshot()["battery"]["percent"])
        self.assertFalse(state.snapshot()["battery"]["measurement_valid"])
        state.apply("event motion on")
        self.assertTrue(state.snapshot()["event"]["motion"])
