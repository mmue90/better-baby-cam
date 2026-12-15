"""Begrenzte Folge vollständig neuer, authentifizierter Laborsitzungen."""

import ssl
from time import monotonic

MAX_RECONNECTS = 3
RECONNECT_WINDOW_S = 60
TRANSIENT_CODES = frozenset(
    {
        "SIGNALING_EOF",
        "REAL_HEARTBEAT_TIMEOUT",
        "REAL_PEER_LOST",
        "REAL_ROUTE_CHANGED",
        "REAL_ROUTE_UNAVAILABLE",
        "ConnectionResetError",
        "ConnectionAbortedError",
        "BrokenPipeError",
        "TimeoutError",
    }
)


class ReconnectRequired(Exception):
    """Erst nach vollständig bestätigtem Medien-Cleanup auslösen."""


def transient_transport(exc):
    # Zertifikats-/TLS-Protokollfehler nicht als allgemeinen OSError behandeln.
    return isinstance(
        exc,
        (
            ConnectionResetError,
            ConnectionAbortedError,
            BrokenPipeError,
            TimeoutError,
            ssl.SSLEOFError,
        ),
    ) and not isinstance(exc, ssl.SSLCertVerificationError)


def after_cleanup(retry, source_clean, pipeline_clean, gate_clean):
    """Keine neue Sitzung bei ungeklärtem Ressourcen-/Gate-Zustand."""
    return retry and source_clean and pipeline_clean and gate_clean


class ReconnectBudget:
    def __init__(self, *, clock=monotonic):
        self.clock = clock
        self.origin = clock()
        self.peer = None
        self.count = 0
        self.until = None

    def elapsed(self):
        return self.clock() - self.origin

    def bind_peer(self, identity):
        # ID UND SPKI-Pin, nicht nur IP oder irgendein anderer Allowlist-Eintrag.
        if self.peer is None:
            self.peer = identity
        return self.peer == identity

    def media_ready(self):
        self.until = None

    def retry(self):
        now = self.clock()
        if self.peer is None or self.count >= MAX_RECONNECTS:
            return False
        if self.until is None:
            self.until = now + RECONNECT_WINDOW_S
        if now >= self.until:
            return False
        self.count += 1
        return True

    def remaining(self):
        return None if self.until is None else max(0.0, self.until - self.clock())
