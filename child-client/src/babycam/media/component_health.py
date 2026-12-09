"""D8-Laborbaustein: Fortschritt einer einzelnen Komponentengeneration."""

from dataclasses import dataclass
from math import isfinite
from threading import Lock
from time import monotonic


@dataclass(frozen=True)
class ComponentGeneration:
    source: int
    component: int

    def __post_init__(self):
        if any(type(n) is not int or n < 1 for n in (self.source, self.component)):
            raise ValueError("Generation muss positiv und ganzzahlig sein")


@dataclass(frozen=True)
class ComponentSnapshot:
    generation: ComponentGeneration
    state: str
    reason: str | None
    age: float | None
    count: int
    observed_at: float | None = None
    progress_at: float | None = None


class ComponentHealth:
    """Eine Instanz je Generation; Fehler verriegelt, kein impliziter Reset."""

    def __init__(self, generation, *, startup_timeout, max_gap, clock=monotonic):
        if not all(isfinite(n) and n > 0 for n in (startup_timeout, max_gap)):
            raise ValueError("Ungültige Fortschrittsgrenzen")
        self.generation = generation
        self._clock = clock
        self._start = clock()
        self._startup_timeout = startup_timeout
        self._max_gap = max_gap
        self._lock = Lock()
        self._last = None
        self._count = 0
        self._initialized = False
        self._fault = None

    def _check(self, now):
        if self._fault is not None:
            return
        if not isfinite(now) or now < self._start:
            self._fault = "component_clock_invalid"
        elif self._last is not None and not 0 <= now - self._last <= self._max_gap:
            self._fault = "component_stale"
        elif not self._initialized and now - self._start > self._startup_timeout:
            self._fault = "component_startup_timeout"

    def observe(self, generation, observed_at, *, initialized):
        # Alte Callbacks dürfen weder Fortschritt noch Fehler der neuen Instanz ändern.
        if generation != self.generation:
            return False
        with self._lock:
            now = self._clock()
            self._check(now)
            if self._fault is not None:
                return False
            if (
                not isfinite(observed_at)
                or not self._start <= observed_at <= now
                or now - observed_at > self._max_gap
                or (self._last is not None and observed_at <= self._last)
                or type(initialized) is not bool
            ):
                self._fault = "component_progress_invalid"
                return False
            if self._initialized and not initialized:
                self._fault = "component_initialization_reset"
                return False
            self._last = observed_at
            self._count += 1
            self._initialized = initialized
            return True

    def fail(self, generation, reason):
        if generation != self.generation:
            return False
        if not isinstance(reason, str) or not reason:
            raise ValueError("Fehlergrund fehlt")
        with self._lock:
            self._fault = self._fault or reason
        return True

    def snapshot(self):
        with self._lock:
            now = self._clock()
            self._check(now)
            return ComponentSnapshot(
                self.generation,
                "FAILED" if self._fault else "HEALTHY" if self._initialized else "STARTING",
                self._fault,
                None if self._last is None else now - self._last,
                self._count,
                now,
                self._last,
            )
