"""Lokale D10b.3/4a-Geräteprüfung mit getrennten Verbrauchern."""

import json
from threading import Event, Lock, Thread

from babycam.media.component_health import ComponentGeneration
from babycam.media.d10b_clock import SECOND, TimingError
from babycam.media.encoded_handoff import LocalEncodedHandoff


class HandoffProbe:
    def __init__(self, seconds, *, local_rtp=False, video_decoder="openh264dec"):
        self.gate = LocalEncodedHandoff(
            epoch=1,
            video_generation=ComponentGeneration(1, 1),
            audio_generation=ComponentGeneration(1, 1),
            lease_ns=(seconds + 20) * SECOND,
        )
        self.done = Event()
        self.local_rtp = local_rtp
        self.video_decoder = video_decoder
        self.normal_end = False
        self.ready = {kind: Event() for kind in ("video", "audio")}
        self.errors = {}
        self.cleanup_errors = {}
        self.decoder_reports = {}
        self.diagnostic_lock = Lock()
        self.workers = [
            Thread(target=self._consume, args=(kind,), name=f"d10b-local-{kind}", daemon=True)
            for kind in ("video", "audio")
        ]

    def _record_failure(self, kind, stage, exc, *, cleanup=False):
        reason = str(exc) if isinstance(exc, TimingError) else type(exc).__name__
        detail = {"stage": stage, "reason": reason}
        with self.diagnostic_lock:
            target = self.cleanup_errors if cleanup else self.errors
            target.setdefault(kind, detail)
            # Vor Widerruf protokollieren: auch bei blockierendem nativen Cleanup.
            print("D10b consumer failure: " + json.dumps({kind: detail}), flush=True)

    def diagnostics(self):
        with self.diagnostic_lock:
            return {
                "consumers": dict(self.errors),
                "consumer_cleanup": dict(self.cleanup_errors),
                "partial_decoder_reports": dict(self.decoder_reports),
                "handoff": self.gate.report(),
            }

    def _consume(self, kind):
        decoder = None
        stage = "start"
        token = self.gate.token(kind)
        try:
            if self.local_rtp:
                from babycam.media.d10b_rtp_local import LocalRtpDecoder

                decoder = LocalRtpDecoder(self.gst, kind, self.video_decoder)
                decoder.start()
            self.ready[kind].set()
            while True:
                stage = "check"
                if decoder is not None:
                    decoder.check()
                stage = "claim"
                claim = self.gate.claim(token)
                if claim is not None:
                    stage = "dispatch"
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
                            stage = "finish"
                            if not self.gate.finish_local(token, decoder.finish):
                                raise TimingError("local_rtp_finish_revoked")
                        break
                    stage = "dispatch"
                    if decoder is None:
                        self.gate.commit_local(claim)
                    else:
                        self.gate.dispatch_local(claim, decoder.submit)
        except Exception as exc:
            self._record_failure(kind, stage, exc)
            self.gate.revoke()
        finally:
            self.ready[kind].set()
            if decoder is not None:
                try:
                    decoder.close()
                except Exception as exc:
                    self._record_failure(kind, "cleanup", exc, cleanup=True)
                    self.gate.revoke()
                finally:
                    with self.diagnostic_lock:
                        self.decoder_reports[kind] = decoder.report()

    def start(self):
        if self.local_rtp:
            from babycam.media.d10b_rtp_local import prepare_gst

            self.gst = prepare_gst(self.video_decoder)
        for worker in self.workers:
            worker.start()
        for ready in self.ready.values():
            if not ready.wait(5):
                raise TimingError("handoff_consumer_start_timeout")
        if self.errors or self.cleanup_errors:
            raise TimingError("handoff_consumer_start_failed")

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
                if self.errors or self.cleanup_errors:
                    raise TimingError("handoff_consumer_failed")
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
