"""Deterministische Kapazitätsprüfung: kurzzeitig frei, dauerhaft voll, Widerruf."""

import pytest

from babycam.media.real_backpressure import CapacityError, wait_capacity


class FakeClock:
    def __init__(self):
        self.now = 100_000_000

    def __call__(self):
        return self.now

    def pause(self, seconds):
        self.now += round(seconds * 1e9)


def test_temporary_backpressure_recovers_in_order():
    clock = FakeClock()
    samples = iter([(4, 100), (4, 100), (3, 80)])
    result = wait_capacity(
        "video", 20, (4, 200), 0, lambda: next(samples), lambda: True, clock.pause, clock=clock
    )
    assert result == (3, 80, 10_000_000)


@pytest.mark.parametrize("kind,limit", [("video", 40_000_000), ("audio", 20_000_000)])
def test_persistent_backpressure_remains_fatal(kind, limit):
    clock = FakeClock()
    with pytest.raises(CapacityError) as error:
        wait_capacity(
            kind, 20, (4, 200), 0, lambda: (4, 100), lambda: True, clock.pause, clock=clock
        )
    assert error.value.waited_ns == limit


def test_revoke_stops_retry_without_submission():
    clock = FakeClock()
    result = wait_capacity(
        "video",
        20,
        (4, 200),
        0,
        lambda: (4, 100),
        lambda: clock.now < 105_000_000,
        clock.pause,
        clock=clock,
    )
    assert result is None


def test_old_unit_not_retried():
    clock = FakeClock()
    clock.now = 150_000_000
    with pytest.raises(CapacityError) as error:
        wait_capacity(
            "video", 20, (4, 200), 0, lambda: (4, 100), lambda: True, clock.pause, clock=clock
        )
    assert error.value.waited_ns == 0
