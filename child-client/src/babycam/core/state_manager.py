"""Lokaler Steuerungszustand, ausdrücklich keine globale Betriebsbereitschaft."""

from babycam.common.protocol import STATUS_MAX_AGE
from babycam.core.event_manager import EventManager


class StateManager:
    def __init__(self, hold_seconds):
        self.events = EventManager(hold_seconds)
        self.reset()

    def reset(self):
        self.status = None
        self.synced = False

    def update(self, status):
        if self.status is not None and (
            status["published_at"] < self.status["published_at"]
            or status["samples"] < self.status["samples"]
            or status.get("audio_blocks", 0) < self.status.get("audio_blocks", 0)
        ):
            self.reset()
            raise ValueError("IPC-Status rückläufig")
        self.status = status
        # Nach Reconnect erst den tatsächlich abgeschalteten Encoder beobachten.
        if status["encoder_state"] == "OFF":
            self.synced = True

    def decision(self, now):
        status = self.status
        if status is not None and (
            not 0 <= now - status["published_at"] <= STATUS_MAX_AGE
            or (
                status.get("audio_age") is not None
                and status["state"] == "MONITORING"
                and status["audio_age"] + now - status["published_at"] > 1
            )
        ):
            self.reset()
            status = None
        last_event = None
        if status is not None:
            timestamps = (status["last_motion_at"], status.get("last_sound_at"))
            last_event = max((value for value in timestamps if value is not None), default=None)
        return self.events.decide(
            now=now,
            last_event_at=last_event,
            event_active=(
                status is not None
                and (status["motion_active"] is True or status.get("sound_active") is True)
            ),
            healthy=status is not None and status["state"] == "MONITORING",
            permitted=self.synced,
        )
