"""Begrenzte, nicht blockierende Wiederanlaufsteuerung je Medienpfad."""

import logging
from dataclasses import dataclass, replace
from time import monotonic

LOG = logging.getLogger(__name__)
BACKOFF = (1, 2, 4, 8, 16)
STABLE_SECONDS = 60
CLEANUP_TIMEOUT = 6


@dataclass(frozen=True)
class PathReport:
    snapshot: object
    observed_at: float
    generation: int
    recovery_phase: str
    retry_count: int
    retry_in: float | None
    recovered_at: float | None


class RecoveryPath:
    def __init__(
        self,
        name,
        factory,
        *,
        clock=monotonic,
        backoff=BACKOFF,
        stable_seconds=STABLE_SECONDS,
        on_generation_end=None,
    ):
        self.name = name
        self.factory = factory
        self.clock = clock
        self.backoff = backoff
        self.stable_seconds = stable_seconds
        self.generation = 0
        self.retry_count = 0
        self.phase = "INITIAL"
        self.worker = None
        self.health = None
        self.failure_seen = False
        self.last_fault = None
        self.failure_at = None
        self.retry_at = None
        self.recovered_at = None
        self.healthy_since = None
        self.stopping = False
        self.on_generation_end = on_generation_end

    def start(self):
        if self.worker is not None or self.stopping:
            raise RuntimeError("Medienpfad bereits gestartet oder beendet")
        self._launch()

    def _launch(self):
        self.generation += 1
        self.worker, self.health = self.factory(self.generation)
        self.phase = "INITIAL" if self.generation == 1 else "RESTARTING"
        self.recovered_at = self.healthy_since = self.failure_at = self.retry_at = None
        LOG.info(
            "recovery path=%s generation=%d phase=%s retry_count=%d",
            self.name,
            self.generation,
            self.phase,
            self.retry_count,
        )
        try:
            self.worker.start()
        except Exception:
            self.health.fail("worker_start_error")
            self.phase = "BLOCKED"
            self.failure_seen = True
            LOG.exception("Worker-Start nicht sicher abgeschlossen: %s", self.name)

    def inject_fault(self, reason):
        if self.health is not None:
            self.health.fail(reason)

    def poll(self):
        if self.worker is None:
            raise RuntimeError("Medienpfad nicht gestartet")
        observed = self.clock()
        snapshot = self.health.snapshot()
        now = self.clock()
        if self.worker.finished and snapshot.state != "FAILED" and not self.stopping:
            self.health.fail("worker_ended")
            observed = self.clock()
            snapshot = self.health.snapshot()
            now = self.clock()
        if snapshot.state == "FAILED":
            self.failure_seen = True
            if self.phase not in ("BACKOFF", "BLOCKED", "EXHAUSTED"):
                self.last_fault = snapshot.reason
                self.failure_at = now
                self.healthy_since = None
                self.worker.request_stop()
                if self.retry_count >= len(self.backoff):
                    self.phase = "EXHAUSTED"
                else:
                    self.phase = "BACKOFF"
                    self.retry_at = now + self.backoff[self.retry_count]
                LOG.warning(
                    "recovery path=%s generation=%d phase=%s reason=%s retry_count=%d",
                    self.name,
                    self.generation,
                    self.phase,
                    self.last_fault,
                    self.retry_count,
                )
                # Mindestens diese Fehlermeldung publizieren, bevor ein neuer Versuch beginnt.
            elif self.phase == "BACKOFF" and not self.stopping:
                if self.worker.finished and not self.worker.cleanup_safe.is_set():
                    self.phase = "BLOCKED"
                elif not self.worker.finished and now - self.failure_at >= CLEANUP_TIMEOUT:
                    self.phase = "BLOCKED"
                elif self.worker.finished and now >= self.retry_at:
                    if self.on_generation_end is not None:
                        self.on_generation_end(self, "restart")
                    self.retry_count += 1
                    self._launch()
                    return self.poll()
                if self.phase == "BLOCKED":
                    self.retry_at = None
                    LOG.error("recovery path=%s phase=BLOCKED cleanup_not_verified", self.name)
        elif snapshot.state == "MONITORING":
            if self.phase != "HEALTHY":
                self.phase = "HEALTHY"
                self.healthy_since = now
                if self.generation > 1:
                    self.recovered_at = now
                    LOG.info(
                        "recovery path=%s generation=%d phase=HEALTHY", self.name, self.generation
                    )
            if self.retry_count and now - self.healthy_since >= self.stable_seconds:
                self.retry_count = 0
                LOG.info(
                    "recovery path=%s generation=%d retry_budget_reset", self.name, self.generation
                )
        elif self.phase == "RESTARTING":
            # Während des Warmups bleibt der Ausfall des Pfads sichtbar.
            snapshot = replace(snapshot, state="RECOVERING", reason=self.last_fault)
        return PathReport(
            snapshot,
            observed,
            self.generation,
            self.phase,
            self.retry_count,
            min(self.backoff[self.retry_count], max(0.0, self.retry_at - now))
            if self.phase == "BACKOFF"
            else None,
            self.recovered_at,
        )

    def request_stop(self):
        self.stopping = True
        if self.worker is not None:
            self.worker.request_stop()

    def close(self):
        self.request_stop()
        if self.worker is not None:
            # Bekannte Betriebsfehler nicht erneut werfen; Cleanup separat prüfen.
            if self.name == "audio":
                self.worker.close(raise_on_failure=False)
            else:
                self.worker.close()
            if not self.worker.cleanup_safe.is_set():
                raise RuntimeError(f"Cleanup nicht bestätigt: {self.name}")
