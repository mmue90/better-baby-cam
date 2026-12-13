"""Lokale D10b.3-Geräteprüfung mit separaten, rein zählenden Verbrauchern."""

from threading import Event, Thread

from babycam.media.component_health import ComponentGeneration
from babycam.media.d10b_clock import SECOND, TimingError
from babycam.media.encoded_handoff import LocalEncodedHandoff


class HandoffProbe:
    def __init__(self, seconds, *, local_rtp=False):
        self.gate = LocalEncodedHandoff(
            epoch=1,
            video_generation=ComponentGeneration(1, 1),
            audio_generation=ComponentGeneration(1, 1),
            lease_ns=(seconds + 20) * SECOND,
        )
        self.done = Event()
        self.local_rtp = local_rtp
        self.normal_end = False
        self.ready = {kind: Event() for kind in ("video", "audio")}
        self.errors = {}
        self.decoder_reports = {}
        self.workers = [
            Thread(target=self._consume, args=(kind,), name=f"d10b-local-{kind}", daemon=True)
            for kind in ("video", "audio")
        ]

    def _consume(self, kind):
        decoder = None
        token = self.gate.token(kind)
        try:
            if self.local_rtp:
                from babycam.media.d10b_rtp_local import LocalRtpDecoder

                decoder = LocalRtpDecoder(self.gst, kind)
                decoder.start()
            self.ready[kind].set()
            while True:
                if decoder is not None:
                    decoder.check()
                claim = self.gate.claim(token)
                if claim is not None:
                    if decoder is None:
                        self.gate.commit_local(claim)
                    else:
                        self.gate.dispatch_local(claim, decoder.submit)
                    continue
                path = self.gate.report()[kind]
                if path["fault"]:
                    raise TimingError(path["fault"])
                if path["closed"]:
                    break
                if self.done.wait(0.005):
                    # Produzenten sind vor normalem Abschluss bereits beendet.
                    claim = self.gate.claim(token)
                    if claim is None:
                        if decoder is not None and self.normal_end:
                            if not self.gate.finish_local(token, decoder.finish):
                                raise TimingError("local_rtp_finish_revoked")
                        break
                    if decoder is None:
                        self.gate.commit_local(claim)
                    else:
                        self.gate.dispatch_local(claim, decoder.submit)
        except Exception as exc:
            self.errors[kind] = str(exc) if isinstance(exc, TimingError) else type(exc).__name__
            self.gate.revoke()
        finally:
            self.ready[kind].set()
            if decoder is not None:
                try:
                    decoder.close()
                    self.decoder_reports[kind] = decoder.report()
                except Exception:
                    self.errors[kind] = "local_rtp_cleanup_unverified"
                    self.gate.revoke()

    def start(self):
        if self.local_rtp:
            from babycam.media.d10b_rtp_local import prepare_gst

            self.gst = prepare_gst()
        for worker in self.workers:
            worker.start()
        for ready in self.ready.values():
            if not ready.wait(5):
                raise TimingError("handoff_consumer_start_timeout")
        if self.errors:
            raise TimingError("handoff_consumer_start_failed_" + repr(self.errors))

    def offer(self, kind, unit, source_observed_ns):
        if not self.gate.offer(self.gate.token(kind), unit, source_observed_ns=source_observed_ns):
            report = self.gate.report()[kind]
            if report["fault"] or report["closed"]:
                raise TimingError(report["fault"] or "handoff_closed")

    def close(self, *, success):
        if not success:
            self.gate.revoke()
        self.normal_end = success
        self.done.set()
        try:
            for worker in self.workers:
                if worker.ident is not None:
                    worker.join(5 if self.local_rtp else 1)
            if any(worker.is_alive() for worker in self.workers):
                raise TimingError("handoff_consumer_cleanup_unverified")
            report = self.gate.report()
            if success:
                if self.errors:
                    raise TimingError("handoff_consumer_failed_" + repr(self.errors))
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
