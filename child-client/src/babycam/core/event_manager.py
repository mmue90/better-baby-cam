"""Reine Ereignislogik; keine Hardware, kein Netzwerk."""

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class EventDecision:
    state: str
    encoding_requested: bool
    hold_remaining: float


@dataclass(frozen=True)
class EventDemand:
    state: str
    hold_remaining: float

    @property
    def requested(self):
        return self.state in ("ACTIVE", "HOLD")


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
        demand = self.demand(now=now, last_event_at=last_event_at, event_active=event_active)
        return EventDecision(demand.state, demand.requested, demand.hold_remaining)

    def demand(self, *, now, last_event_at, event_active):
        """Gemeinsamer Bedarf vor der getrennten Autorisierung je Empfänger."""
        if event_active:
            return EventDemand("ACTIVE", self.hold_seconds)
        if last_event_at is None:
            return EventDemand("IDLE", 0.0)
        if not isfinite(now) or not isfinite(last_event_at) or last_event_at > now:
            raise ValueError("Ungültige monotone Ereigniszeit")
        remaining = max(0.0, self.hold_seconds - (now - last_event_at))
        if remaining > 0:
            return EventDemand("HOLD", remaining)
        return EventDemand("IDLE", 0.0)
