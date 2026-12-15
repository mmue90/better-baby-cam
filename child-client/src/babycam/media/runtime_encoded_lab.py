"""Beaufsichtigte lokale Prüfsenke: zählen und verwerfen, niemals übertragen."""

from threading import Event, Thread
from time import monotonic

from babycam.media.runtime_encoded import LIMITS


class LocalRuntimeSink:
    def __init__(self, output):
        self.output = output
        self.stop = Event()
        self.thread = None
        self.session = None
        self.failed = False
        self.counts = dict.fromkeys(LIMITS, 0)
        self.bytes = dict.fromkeys(LIMITS, 0)

    def start(self):
        if self.thread is not None:
            raise RuntimeError("Lokale Prüfsenke nicht erneut startbar")
        self.session = self.output.begin()
        self.thread = Thread(target=self._run, name="babycam-encoded-sink", daemon=True)
        self.thread.start()

    def _run(self):
        next_renew = monotonic()
        try:
            while not self.stop.is_set():
                now = monotonic()
                if now >= next_renew:
                    if not self.output.renew(self.session):
                        self.failed = not self.stop.is_set()
                        return
                    next_renew = now + 1
                for kind, (limit, _) in LIMITS.items():
                    for _ in range(limit):
                        if self.stop.is_set():
                            return
                        item = self.output.take(self.session, kind)
                        if item is None:
                            break
                        token, unit = item
                        if self.output.current(self.session, kind, token, unit):
                            self.counts[kind] += 1
                            self.bytes[kind] += len(unit.data)
                        del item, unit
                self.stop.wait(0.01)
        except Exception:
            self.failed = True
        finally:
            self.output.end(self.session)

    def close(self):
        self.stop.set()
        if self.session is not None:
            self.output.end(self.session)
        if self.thread is not None and self.thread.ident is not None:
            self.thread.join(timeout=2)
            if self.thread.is_alive():
                raise RuntimeError("Lokale Prüfsenke nicht beendet")

    def report(self):
        # Nur nach bestätigtem Threadende lesen. Keine Medien oder Zeitbasen loggen.
        if self.thread is not None and self.thread.is_alive():
            raise RuntimeError("Lokale Prüfsenke läuft noch")
        return {
            "sink_failed": self.failed,
            "counts": self.counts.copy(),
            "bytes": self.bytes.copy(),
            "output": self.output.report(),
        }

    def passed(self):
        report = self.report()
        return (
            not report["sink_failed"]
            and all(report["counts"].values())
            and all(not path["faults"] for path in report["output"].values())
        )
