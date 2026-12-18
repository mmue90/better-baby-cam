"""Bedarfsgesteuerte GStreamer-Vorbereitung ohne Encoderfreigabe."""

import logging
from time import monotonic

from babycam.media.gst_opus import GstPreparation

LOG = logging.getLogger(__name__)


class LocalPreparation:
    def __init__(self, prepare, *, clock=monotonic, factory=GstPreparation):
        self.prepare = prepare
        self.clock = clock
        self.factory = factory
        self.job = None
        self.reason = "opus_idle"
        self.requested = False
        self.attempt = 0
        self.retry_at = None

    def request(self):
        self.requested = True

    def poll(self, *, start_allowed):
        if not self.requested:
            return "IDLE"
        if self.retry_at is not None:
            # Auch nach Timeout darf kein zweiter Thread parallel Gst.init aufrufen.
            thread = self.job.thread
            if self.attempt >= 3 or (thread is not None and thread.is_alive()):
                return "FAILED"
            if self.clock() < self.retry_at or not start_allowed:
                return "FAILED"
            self.job.close()
            self.job = None
            self.retry_at = None
        if self.job is None:
            if not start_allowed:
                return "IDLE"
            self.attempt += 1
            self.job = self.factory(self.prepare, clock=self.clock)
            self.reason = "opus_preparing"
            LOG.info("local_prepare attempt=%d", self.attempt)
        state = self.job.poll(start_allowed=start_allowed)
        if state == "FAILED":
            self.reason = self.job.reason
            self.retry_at = self.clock() + 2**self.attempt
            LOG.warning(
                "local_prepare attempt=%d reason=%s exhausted=%s",
                self.attempt,
                self.reason,
                self.attempt >= 3,
            )
        return state

    def close(self):
        if self.job is not None:
            self.job.close()
