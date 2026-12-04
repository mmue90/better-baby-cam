import pytest

from babycam.core.event_manager import EventManager


def decide(manager, now, last=None, active=False, healthy=True, permitted=True):
    return manager.decide(
        now=now,
        last_event_at=last,
        event_active=active,
        healthy=healthy,
        permitted=permitted,
    )


def test_idle_and_active():
    manager = EventManager()
    assert decide(manager, 0).state == "IDLE"
    assert decide(manager, 2, 2, True).encoding_requested
    assert decide(manager, 2, 2, True).state == "ACTIVE"


def test_hold_and_exact_expiry():
    manager = EventManager(30)
    decision = decide(manager, 20, 10)
    assert decision.state == "HOLD"
    assert decision.hold_remaining == 20
    assert decide(manager, 39.999, 10).encoding_requested
    assert not decide(manager, 40, 10).encoding_requested


def test_retrigger_and_event_during_transition():
    manager = EventManager()
    assert decide(manager, 40, 10).state == "IDLE"
    # Ein inzwischen abgeschlossenes Ereignis darf nicht verloren gehen.
    assert decide(manager, 40.5, 40.2).state == "HOLD"
    assert decide(manager, 55, 55, True).state == "ACTIVE"
    assert decide(manager, 84.9, 55).encoding_requested
    assert not decide(manager, 85, 55).encoding_requested


def test_permission_and_health_override_hold():
    manager = EventManager()
    assert not decide(manager, 2, 2, True, permitted=False).encoding_requested
    assert not decide(manager, 3, 2, healthy=False).encoding_requested
    assert not manager.decide(
        now=2,
        last_event_at=2,
        event_active=True,
        healthy=True,
    ).encoding_requested


@pytest.mark.parametrize("value", [0, -1, float("nan"), float("inf")])
def test_bad_hold(value):
    with pytest.raises(ValueError):
        EventManager(value)


def test_future_timestamp_rejected():
    with pytest.raises(ValueError):
        decide(EventManager(), 1, 2)
