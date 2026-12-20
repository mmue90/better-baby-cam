"""Expliziter I4.5-Laborbetrieb. IPC- und Empfängerrecht müssen gleichzeitig gelten."""

from threading import Event
from time import monotonic

from babycam.core.control_status import snapshot
from babycam.core.session_lease import candidate
from babycam.media.ipc_v5_bridge import ComponentBridge


class MediaStop(Event):
    """Jeder Transportversuch erhält eine eigene, endgültig widerrufbare Sperre."""

    def __init__(self, until):
        super().__init__()
        self.until = until

    def is_set(self):
        return super().is_set() or monotonic() >= self.until


class EventBridge(ComponentBridge):
    def __init__(self, *, network):
        super().__init__()
        self.network = network
        self.owner = self.attempt = None
        self.until = 0.0

    def poll_owner(self):
        event = snapshot(local=True)["_event_id"]
        now = monotonic()
        proof = candidate(event, now, with_expiry=True)
        owner = (*proof[:2], event) if proof else None
        self.update_owner(owner, min(now + 0.35, proof[2]) if proof else now)

    def update_owner(self, owner, until):
        with self._lock:
            if owner != self.owner or (self.owner and self._clock() >= self.until):
                self._revoke_all()
            self.owner, self.until = owner, until
            if self.attempt is not None and not self.attempt.is_set():
                self.attempt.until = until

    def _revoke_all(self):
        self._stop_attempt()
        super()._revoke_all()

    def _stop_attempt(self):
        if self.attempt is not None:
            self.attempt.set()
            self.attempt = None

    def attach(self, peer, session):
        with self._lock:
            if (
                not self.network
                or self.owner is None
                or self.owner[:2] != (peer, session)
                or self._clock() >= self.until
                or self.attempt is not None
            ):
                raise ValueError("Keine aktuelle Ereignissitzung")
            self.attempt = MediaStop(self.until)
            return self.attempt

    def detach(self, attempt):
        with self._lock:
            if attempt is self.attempt:
                self._revoke_all()

    def _allowed(self, now):
        if self.owner is None or now >= self.until:
            return False
        return not self.network or (self.attempt is not None and not self.attempt.is_set())

    def _prune(self, now):
        super()._prune(now)
        if not self._allowed(now):
            if any(self._granted.values()):
                self._revoke_all()

    def _permit_requests(self, now):
        return self._allowed(now)
