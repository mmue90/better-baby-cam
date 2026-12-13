"""Lokale D10b.3-Geräteprüfung mit separaten, rein zählenden Verbrauchern."""

from threading import Event, Thread

from babycam.media.component_health import ComponentGeneration
from babycam.media.d10b_clock import SECOND, TimingError
from babycam.media.encoded_handoff import LocalEncodedHandoff


class HandoffProbe:
    def __init__(self, seconds):
        self.gate = LocalEncodedHandoff(
            epoch=1,
            video_generation=ComponentGeneration(1, 1),
            audio_generation=ComponentGeneration(1, 1),
            lease_ns=(seconds + 20) * SECOND,
        )
        self.done = Event()
        self.workers = [
            Thread(target=self._consume, args=(kind,), name=f"d10b-local-{kind}", daemon=True)
            for kind in ("video", "audio")
        ]

    def _consume(self, kind):
        token = self.gate.token(kind)
        while True:
            claim = self.gate.claim(token)
            if claim is not None:
                self.gate.commit_local(claim)
                continue
            if self.done.wait(0.005):
                # Die Produzenten sind vor dem normalen Abschluss bereits beendet.
                claim = self.gate.claim(token)
                if claim is None:
                    return
                self.gate.commit_local(claim)

    def start(self):
        for worker in self.workers:
            worker.start()

    def offer(self, kind, unit, source_observed_ns):
        if not self.gate.offer(
            self.gate.token(kind), unit, source_observed_ns=source_observed_ns
        ):
            report = self.gate.report()[kind]
            if report["fault"] or report["closed"]:
                raise TimingError(report["fault"] or "handoff_closed")

    def close(self, *, success):
        if not success:
            self.gate.revoke()
        self.done.set()
        try:
            for worker in self.workers:
                if worker.ident is not None:
                    worker.join(1)
            if any(worker.is_alive() for worker in self.workers):
                raise TimingError("handoff_consumer_cleanup_unverified")
            report = self.gate.report()
            if success:
                for path in report.values():
                    if (
                        path["fault"]
                        or path["closed"]
                        or not path["offered"]
                        or path["offered"] != path["consumed"]
                        or path["queued"]
                        or path["queued_bytes"]
                    ):
                        raise TimingError("handoff_local_delivery_incomplete")
        finally:
            self.gate.revoke()
        return self.gate.report()
