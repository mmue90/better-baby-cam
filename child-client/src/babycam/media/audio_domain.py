"""Eigenständige Audio-Gesundheit ohne Abhängigkeit von der Kamera."""

from dataclasses import dataclass
from threading import Lock
from time import monotonic


@dataclass(frozen=True)
class AudioSnapshot:
    state: str
    reason: str | None
    active: bool | None
    last_event: float | None
    age: float | None
    blocks: int
    max_gap: float
    clipped: int


class AudioDomain:
    def __init__(self, *, startup_timeout=8.0, clock=monotonic):
        self._clock = clock
        self._start = clock()
        self._startup_timeout = startup_timeout
        self._lock = Lock()
        self._received = None
        self._completed = None
        self._result = None
        self._last_event = None
        self._fault = None
        self._blocks = 0
        self._max_gap = 0.0
        self._clipped = 0
        self._first_receive_ms = None
        self._completion_gap_ms = 0.0

    @property
    def fault_reason(self):
        with self._lock:
            return self._fault

    def fail(self, reason):
        with self._lock:
            self._fault = self._fault or reason

    def audio_analysis(self, result, received, completed, clipped=0):
        with self._lock:
            if self._fault is not None:
                return
            reference = self._start if self._completed is None else self._completed
            if self._completed is not None:
                self._completion_gap_ms = max(
                    self._completion_gap_ms, (completed - self._completed) * 1000
                )
            if self._received is None:
                self._first_receive_ms = (received - self._start) * 1000
            if not 0 <= completed - reference <= 1 or not 0 <= completed - received <= 1:
                self._fault = "audio_analysis_gap"
                return
            if self._received is not None:
                gap = received - self._received
                self._max_gap = max(self._max_gap, gap)
                if not 0 < gap <= 1:
                    self._fault = "audio_receive_gap"
                    return
            if self._result is not None and self._result.initialized and not result.initialized:
                self._fault = "audio_analysis_reset"
                return
            self._received = received
            self._completed = completed
            self._result = result
            self._blocks += 1
            self._clipped = clipped
            if result.initialized and result.active:
                self._last_event = completed

    def diagnostics(self):
        # Nur Zahlenwerte aus bereits beobachteten Daten; kein neuer Gesundheitsentscheid.
        with self._lock:
            return {
                "blocks": self._blocks,
                "receive_max_gap_ms": self._max_gap * 1000 if self._blocks > 1 else None,
                "completion_max_gap_ms": self._completion_gap_ms if self._blocks > 1 else None,
                "first_receive_ms": self._first_receive_ms,
                "clipped_samples": self._clipped,
                "fault": self._fault,
            }

    def snapshot(self):
        with self._lock:
            now = self._clock()
            age = None if self._completed is None else now - self._completed
            reference = self._start if self._completed is None else self._completed
            initialized = self._result is not None and self._result.initialized
            if self._fault is None:
                if not 0 <= now - reference <= 1:
                    self._fault = "audio_stale"
                elif not initialized and now - self._start > self._startup_timeout:
                    self._fault = "audio_startup_timeout"
            state = "FAILED" if self._fault else "MONITORING" if initialized else "STARTING"
            return AudioSnapshot(
                state,
                self._fault,
                self._result.active if state == "MONITORING" else None,
                self._last_event if state == "MONITORING" else None,
                age,
                self._blocks,
                self._max_gap,
                self._clipped,
            )
