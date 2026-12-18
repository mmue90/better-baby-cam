"""I4.1 – gemeinsamer Bedarf, Nachlauf und Widerruf."""

import pytest

from babycam.core.event_manager import EventManager
from babycam.core.local_events import LocalEvents


def sample(motion=None, vox=None, active=()):
    return {
        "motion": dict(active="motion" in active, last_event_at=motion),
        "vox": dict(active="vox" in active, last_event_at=vox),
    }


def test_joint_window(caplog):
    caplog.set_level("INFO")
    events = LocalEvents(30, 1)
    assert events.update(sample(), 1, monitoring=True).state == "IDLE"
    events.update(sample(2, active=("motion",)), 2, monitoring=True)
    assert events.current.state == "ACTIVE"
    assert events.update(sample(2), 5, monitoring=True).hold_remaining == 27
    events.update(sample(2, 20, ("vox",)), 20, monitoring=True)
    assert events.window == 1 and events.sources == {"motion", "vox"}
    events.update(sample(21, 21, ("vox", "motion")), 21, monitoring=True)
    assert events.update(sample(21, 21), 50.99, monitoring=True).requested
    assert not events.update(sample(21, 21), 51, monitoring=True).requested
    assert events.opened is None
    assert "event_end window=1 reason=IDLE duration_s=49.000 sources=motion,vox" in caplog.text
    events.update(sample(21, 55), 55.1, monitoring=True)
    assert events.window == 2 and events.sources == {"vox"}


@pytest.mark.parametrize("kind", ["motion", "vox"])
def test_short_event_and_disconnect(kind):
    events = LocalEvents(30, 10)
    records = sample(**{kind: 10.01})
    assert events.update(records, 10.1, monitoring=True).state == "HOLD"
    assert events.sources == {kind}
    assert not events.update(None, 11, monitoring=False).requested
    assert events.update(records, 12, monitoring=True).state == "IDLE"
    assert not events.sources


def test_preexisting_event_and_permission():
    events = LocalEvents(30, 100)
    assert not events.update(sample(99), 101, monitoring=True).requested
    assert events.update(sample(102), 103, monitoring=True).requested
    manager = EventManager(30)
    for healthy in (True, False):
        result = manager.decide(now=103, last_event_at=102, event_active=True, healthy=healthy)
        assert not result.encoding_requested
