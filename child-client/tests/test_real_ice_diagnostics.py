"""Redigierte ICE-Diagnose, ohne GStreamer oder Netzwerk testbar."""

import json
from types import SimpleNamespace

from babycam.media.real_ice_diagnostics import RealIceDiagnostics, snapshot


class Element:
    def __init__(self):
        self.state = "connected"

    def get_property(self, name):
        if name == "connection-state":
            return SimpleNamespace(value_nick=self.state)
        raise AttributeError(name)


def test_snapshot_allowlists_state_and_marks_unavailable():
    element = Element()
    peer = SimpleNamespace(peer=element)
    assert snapshot(peer)["connection-state"] == "connected"
    assert snapshot(peer)["dtls_video"] == "unavailable"
    element.state = "192.168.1.5"
    assert snapshot(peer)["connection-state"] == "unknown"


def test_changes_only_and_final_even_after_limit():
    clock = SimpleNamespace(now=0.0)
    lines = []
    diag = RealIceDiagnostics(clock=lambda: clock.now, output=lambda line, **_: lines.append(line))
    peer = SimpleNamespace(peer=Element())
    diag.observe(peer)
    clock.now = 0.1
    peer.peer.state = "disconnected"
    diag.observe(peer)
    assert len(lines) == 1
    clock.now = 0.3
    diag.observe(peer)
    assert len(lines) == 2
    clock.now = 0.6
    diag.observe(peer)
    assert len(lines) == 2
    for i in range(140):
        clock.now += 1
        peer.peer.state = "connected" if i % 2 == 0 else "disconnected"
        diag.observe(peer)
    assert len(lines) == 128
    peer.peer.state = "failed"
    diag.observe(peer, phase="revoked_failure", final=True)
    row = json.loads(lines[-1].removeprefix("D10c ICE "))
    assert row["final"]
    assert row["phase"] == "revoked_failure"
    assert row["connection-state"] == "failed"
    assert row["suppressed"] > 0
