"""Lokaler Steuerungszustand, ausdrücklich keine globale Betriebsbereitschaft."""

from babycam.core.event_manager import EventManager


class StateManager:
    def __init__(self, hold_seconds):
        self.events = EventManager(hold_seconds)
        self.reset()

    def reset(self):
        self.status = None
        self.synced = False

    def update(self, status):
        self.status = status
        # Nach Reconnect erst den tatsächlich abgeschalteten Encoder beobachten.
        if status["encoder_state"] == "OFF":
            self.synced = True

    def decision(self, now):
        status = self.status
        return self.events.decide(
            now=now,
            last_event_at=None if status is None else status["last_motion_at"],
            event_active=status is not None and status["motion_active"] is True,
            healthy=status is not None and status["state"] == "MONITORING",
            permitted=self.synced,
        )
