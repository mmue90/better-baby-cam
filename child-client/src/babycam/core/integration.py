# SPDX-License-Identifier: GPL-3.0-or-later
"""I1: passiver Nachweis zusammenhängender IPC-v5-Fortschritte im Labor."""

from babycam.common.protocol import STATUS_MAX_AGE
from babycam.common.protocol_v5 import CHANNELS, ENCODERS, NAMES, PATHS, current, fresh


class IntegrationWindow:
    """Nur validierte Statusmeldungen aus ComponentState verwenden. Keine Freigaben."""

    def __init__(self):
        self.best_ms = 0
        self.breaks = 0
        self.identity = None
        self.last = None
        self.start = None
        self.baseline = ()
        self.reason = "startup"

    def interrupt(self, reason):
        if self.identity is not None:
            self.breaks += 1
        self.identity = None
        self.reason = reason

    def observe(self, status, now):
        if not current(status, now):
            return self.interrupt("stale")
        records = status["components"]
        for name in NAMES:
            item = records[name]
            expected = "ACTIVE" if name in ENCODERS else "HEALTHY"
            if item["state"] != expected or not fresh(item, name, now):
                return self.interrupt(name)
        for channel in CHANNELS:
            grant = status["granted"][channel]
            if not grant or grant != records[PATHS[channel][1]]["generation"]:
                return self.interrupt(channel)
        identity = (status["epoch"], *(tuple(records[n]["generation"]) for n in NAMES))
        counts = tuple(records[n]["count"] for n in NAMES)
        if self.identity is not None:
            if identity != self.identity:
                self.interrupt("generation")
            elif not 0 <= now - self.last <= STATUS_MAX_AGE:
                self.interrupt("poll_gap")
        if self.identity is None:
            self.identity = identity
            self.start = now
            self.baseline = counts
        self.last = now
        if all(a > b for a, b in zip(counts, self.baseline, strict=True)):
            self.best_ms = max(self.best_ms, int((now - self.start) * 1000))
