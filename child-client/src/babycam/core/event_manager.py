"""Reine Ereignislogik; keine Hardware, kein Netzwerk."""

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class EventDecision:
    state: str
    encoding_requested: bool
    hold_remaining: float


class EventManager:
    def __init__(self, hold_seconds=30.0):
        if not isfinite(hold_seconds) or hold_seconds <= 0:
            raise ValueError("Nachlauf muss positiv und endlich sein")
        self.hold_seconds = hold_seconds

    def decide(self, *, now, last_event_at, event_active, healthy, permitted=False):
        # Eine Freigabe ist zwingend; im Labormodus gilt sie nur für RAM-Verwerfen.
        if not healthy:
            return EventDecision("UNAVAILABLE", False, 0.0)
        if not permitted:
            return EventDecision("BLOCKED", False, 0.0)
        if event_active:
            return EventDecision("ACTIVE", True, self.hold_seconds)
        if last_event_at is None:
            return EventDecision("IDLE", False, 0.0)
        if not isfinite(now) or not isfinite(last_event_at) or last_event_at > now:
            raise ValueError("Ungültige monotone Ereigniszeit")
        remaining = max(0.0, self.hold_seconds - (now - last_event_at))
        if remaining > 0:
            return EventDecision("HOLD", True, remaining)
        return EventDecision("IDLE", False, 0.0)
