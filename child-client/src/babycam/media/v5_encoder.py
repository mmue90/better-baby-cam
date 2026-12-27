"""IPC-v5-H.264-Slot: reservierter Token, kein Wiederanlauf unter alter Freigabe."""

import logging
from threading import Thread

from babycam.media.recovery import STABLE_SECONDS
from babycam.media.video_components import EncoderSlot


class V5EncoderSlot(EncoderSlot):
    def __init__(self, source, factory, clock, bridge, *, output=None):
        super().__init__(source, factory, clock)
        self._closing = None
        self._bridge = bridge
        self._output = output
        self._generation = 1
        self._epoch = None
        self._retry_reserved = False

    def _token(self):
        return self._source.token.source, self._generation

    def _permitted(self, epoch, generation):
        current, granted, _ = self._bridge.video_authorization()
        return (
            current == epoch
            and granted == generation
            and self._source.health.snapshot().state == "HEALTHY"
        )

    def _reserve(self, *, retry=False):
        self._generation += 1
        self._phase = "OFF"
        self._reason = None
        self._frames = 0
        self.last_snapshot = None
        self._retry_at = None
        self._epoch = None
        self._retry_reserved = retry

    def _finish_native(self):
        try:
            self._session.close()
        except Exception:
            logging.getLogger(__name__).error("h264_stop_failed")
            # Der Besitzer prüft den Abschluss erneut, bevor er OFF quittiert.
            self._session.cleanup_safe = False

    def close(self):
        if self._closing is not None:
            self._closing.join(3)
            if self._closing.is_alive():
                raise RuntimeError("Encoder-Stopp ausstehend")
        super().close()

    def poll(self, permitted):
        # Der alte boolesche Laborauftrag ist für v5 grundsätzlich irrelevant.
        if self._phase in ("BLOCKED", "EXHAUSTED"):
            return self.report()
        epoch, grant, spent = self._bridge.video_authorization()
        token = self._token()
        valid = grant == token and self._permitted(epoch, token)
        if self._phase == "STOPPING":
            if (
                self._output is not None
                and self._closing is None
                and self._session.detach_for_cleanup()
            ):
                # Der Besitzer pollt Kamera und VOX weiter. Kein paralleler Neustart.
                self._closing = Thread(target=self._finish_native, name="h264-stop", daemon=True)
                self._closing.start()
                return self.report()
            if self._closing is not None:
                if self._closing.is_alive():
                    return self.report()
                self._closing.join()
                self._closing = None
            if self._stop_session():
                self._reserve()
            return self.report()
        if self._session is not None:
            snapshot = self._session.snapshot()
            self.last_snapshot = snapshot
            self._frames = snapshot.count
            if snapshot.state == "FAILED":
                self._fail(snapshot.reason)
            elif not valid or epoch != self._epoch:
                # Vor dem blockierenden nativen Stopp einen Status publizieren.
                self._phase = "STOPPING"
            elif self._session.native_ready.is_set():
                # Schon vor dem ersten Drain-Poll anfordern, sobald V4L2 bereit ist.
                request = getattr(self._bridge, "request_idr", None)
                if request is not None and request.is_set():
                    request.clear()
                    try:
                        sent = self._session._encoder.request_idr()
                    except Exception:
                        sent = False
                    logging.getLogger(__name__).info("i46 request_idr=%s", sent)
                if snapshot.state != "HEALTHY":
                    return self.report()
                self._phase = "ACTIVE"
                now = self._clock()
                if self._healthy_since is None:
                    self._healthy_since = now
                if now - self._healthy_since >= STABLE_SECONDS:
                    self._retries = 0
            return self.report()
        if self._phase == "BACKOFF":
            if self._clock() >= self._retry_at:
                self._reserve(retry=True)
            return self.report()
        if valid:
            self._epoch = epoch
            if self._retry_reserved:
                self._retries += 1
                self._retry_reserved = False
            callbacks = {}
            if self._output is not None:
                callbacks = {
                    "on_frame": lambda frame, seq: self._output.publish_video(
                        epoch, token, frame, seq
                    ),
                    "on_retire": lambda: self._output.retire("video", epoch, token),
                }
            self._launch(
                permitted=lambda: self._permitted(epoch, token),
                background=getattr(self._bridge, "async_encoder", False) is True,
                **callbacks,
            )
            # Ein nativer Start kann länger dauern als eine gültige Lease.
            if self._session is not None and not self._permitted(epoch, token):
                if self._stop_session():
                    self._reserve()
        elif spent is not None and token <= spent:
            # Freigabe wurde bereits verbraucht, bevor der Besitzer sie sah.
            self._reserve(retry=self._retry_reserved)
        return self.report()

    def ack_off(self):
        if self._phase != "OFF" or self._session is not None or not self.cleanup_safe:
            return False
        epoch, _, _ = self._bridge.video_authorization()
        return self._bridge.ack_off(epoch, "video", self._token())
