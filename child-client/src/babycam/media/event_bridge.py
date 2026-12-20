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
        self.native = None
        self.shadow = False
        self.reason = None

    def set(self):
        if self.native is not None:
            self.native.bc_close()
        super().set()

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
                if self.attempt is not None:
                    self.attempt.reason = "owner_changed" if owner != self.owner else "expired"
                self._revoke_all()
            self.owner, self.until = owner, until
            if self.attempt is not None and not self.attempt.is_set():
                self.attempt.until = until

    def _revoke_all(self):
        self._stop_attempt()
        super()._revoke_all()

    def _stop_attempt(self):
        if self.attempt is not None:
            stop = self.attempt
            stop.reason = stop.reason or ("expired" if self._clock() >= stop.until else "ipc")
            stop.set()
            self.attempt = None
            self.fragment_trace = None

    def attach(self, peer, session, *, trace=None):
        with self._lock:
            if (
                not self.network
                or self.owner is None
                or self.owner[:2] != (peer, session)
                or self._clock() >= self.until
                or self.attempt is not None
            ):
                raise ValueError("Keine aktuelle Ereignissitzung")
            self.fragment_trace = trace
            self.attempt = MediaStop(self.until)
            return self.attempt

    def diagnostics(self, attempt):
        with self._lock:
            now = self._clock()
            return {
                "attached": self.attempt is attempt,
                "connected": self._connected,
                "proof_remaining_ms": round((attempt.until - now) * 1000),
                "ipc_remaining_ms": round((self._expires - now) * 1000) if self._expires else 0,
                "grants": {kind: token is not None for kind, token in self._granted.items()},
            }

    def begin_native(self, attempt, lib):
        from ctypes import c_int, c_uint64

        from babycam.media.encoded_handoff import MAX_AGE_NS

        with self._lock:
            if attempt is not self.attempt or attempt.is_set():
                raise RuntimeError("Ereignis abgelaufen")
            lib.bc_event_begin.argtypes = [c_uint64]
            lib.bc_event_begin.restype = c_int
            lib.bc_av_disable.restype = None
            if not lib.bc_event_begin(MAX_AGE_NS):
                raise RuntimeError("Native Sitzung belegt")
            attempt.native = lib

    def bind_gate(self, attempt, gate):
        with self._lock:
            if attempt is not self.attempt or attempt.is_set():
                gate.clear()
                raise RuntimeError("Ereignis widerrufen")
            self.native_gate = gate
            self._sync_native()

    def detach(self, attempt):
        with self._lock:
            if attempt is self.attempt:
                attempt.reason = "transport"
                self._revoke_all()
            if attempt.native is not None:
                attempt.native.bc_close()
                attempt.native.bc_av_disable()
                attempt.native = None
                self.native_gate = None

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
