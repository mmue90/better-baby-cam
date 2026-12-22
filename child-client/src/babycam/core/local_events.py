"""Ereignisfenster im dauerhaften Core, ohne Medien- oder Sitzungsrechte."""

import logging

from babycam.common.protocol_v5 import ANALYSES
from babycam.core.event_manager import EventDemand, EventManager

LOG = logging.getLogger(__name__)


class LocalEvents:
    def __init__(self, hold_seconds, started, *, network=False):
        self.network = network
        self.manager = EventManager(hold_seconds)
        self.since = started
        self.last_trigger = None
        self.window = 0
        self.opened = None
        self.previous = None
        self.sources = set()
        self.current = EventDemand("UNAVAILABLE", 0.0)

    def update(self, records, now, *, monitoring):
        active = ()
        if not monitoring:
            self.last_trigger = None
            if self.current.state != "UNAVAILABLE":
                self.since = now
            demand = EventDemand("UNAVAILABLE", 0.0)
        else:
            active = tuple(n for n in ANALYSES if records[n]["active"])
            # Auch kurze, zwischen zwei IPC-Abfragen beendete Ereignisse berücksichtigen.
            recent = {
                n: records[n]["last_event_at"]
                for n in ANALYSES
                if records[n]["last_event_at"] is not None
                and records[n]["last_event_at"] >= self.since
            }
            # Ein fehlender Einzelwert darf den Nachlauf nicht verkürzen.
            # Nur echte, neuere Analysezeitpunkte verlängern das Fenster.
            latest = max(recent.values(), default=None)
            if latest is not None and (self.last_trigger is None or latest > self.last_trigger):
                self.last_trigger = latest
            demand = self.manager.demand(
                now=now, last_event_at=self.last_trigger, event_active=bool(active)
            )
            if demand.requested:
                if self.opened is None:
                    self.window += 1
                    self.opened = now
                    self.sources.clear()
                self.sources.update(active)
                for name, timestamp in recent.items():
                    if now - timestamp < self.manager.hold_seconds:
                        self.sources.add(name)
        if not demand.requested and self.opened is not None:
            LOG.info(
                "event_end window=%d reason=%s duration_s=%.3f sources=%s",
                self.window,
                demand.state,
                now - self.opened,
                ",".join(sorted(self.sources)),
            )
            self.opened = None
            self.sources.clear()
        key = (demand.state, active, tuple(sorted(self.sources)))
        if key != self.previous:
            LOG.info(
                "event_demand state=%s window=%d active=%s remaining_s=%.3f transmission=%s",
                demand.state,
                self.window if demand.requested else 0,
                ",".join(active) or "none",
                demand.hold_remaining,
                "GATED" if self.network else "LOCKED",
            )
            self.previous = key
        self.current = demand
        return demand
