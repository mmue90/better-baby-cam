"""Native Ereignisfreigabe und Diagnose ohne Hardware."""

import unittest
from time import monotonic
from types import SimpleNamespace
from unittest.mock import Mock

from babycam.media.event_bridge import EventBridge
from babycam.media.event_diagnostics import error_code
from babycam.media.native.bindings import NativeGate
from babycam.media.webrtc_lab import LabError


class EventNativeTest(unittest.TestCase):
    def setUp(self):
        self.bridge = EventBridge(network=True)
        self.until = monotonic() + 1
        self.bridge.update_owner(("peer", "session", "event"), self.until)
        self.stop = self.bridge.attach("peer", "session")
        self.lib = Mock()
        self.bridge.begin_native(self.stop, self.lib)

    def test_owner_deadline_caps_native_grant(self):
        gate = SimpleNamespace(lib=self.lib, owner=SimpleNamespace(stop=self.stop))
        NativeGate.grant(gate, "video", 1, (2, 3), 2**63)
        self.lib.bc_grant.assert_called_once_with(0, 1, 2, 3, int(self.until * 1e9))
        NativeGate.grant(gate, "audio", 1, (2, 3), 5)
        self.lib.bc_grant.assert_called_with(1, 1, 2, 3, 5)

    def test_change_closes_gate_and_detaches_old_stop(self):
        self.bridge.bind_gate(self.stop, Mock())
        self.bridge.update_owner(None, monotonic())
        self.lib.bc_close.assert_called_once()
        self.assertTrue(self.stop.is_set())
        self.assertEqual(self.stop.reason, "owner_changed")
        self.bridge.detach(self.stop)
        self.assertIsNone(self.bridge.native_gate)
        self.lib.reset_mock()
        self.stop.set()
        self.lib.bc_close.assert_not_called()

    def test_closed_attempt_cannot_rebind(self):
        self.bridge.detach(self.stop)
        with self.assertRaises(RuntimeError):
            self.bridge.bind_gate(self.stop, Mock())

    def test_diagnostics(self):
        self.assertEqual(error_code(LabError("SIGNALING_EOF")), "SIGNALING_EOF")
        self.assertEqual(error_code(ValueError("secret")), "ValueError")
        self.assertNotIn("secret", error_code(LabError("RUNTIME_ secret")))
        self.assertNotIn("session", str(self.bridge.diagnostics(self.stop)))
