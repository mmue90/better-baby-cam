"""Unabhängige Audioanalyse; keine PCM-Weitergabe oder Speicherung."""

import logging
from threading import Event, Thread
from time import monotonic

from babycam.media.audio import AlsaCapture
from babycam.media.audio_health import AudioHealth
from babycam.media.sound_detector import SoundDetector

LOG = logging.getLogger(__name__)


class AudioWorker:
    def __init__(self, config, health, *, source_factory=AlsaCapture):
        self._source_factory = source_factory
        self._config = config
        self._health = health
        self._stop = Event()
        self.failed = Event()
        self.cleanup_safe = Event()
        self._thread = None

    @property
    def finished(self):
        return self._thread is not None and not self._thread.is_alive()

    def _record_failure(self, capture):
        reason = capture.reason if capture and capture.reason else "audio_worker_error"
        self._health.fail(reason)
        self.failed.set()
        LOG.exception("Audioaufnahme oder Analyse fehlgeschlagen")

    def _run(self):
        capture = None
        try:
            detector = SoundDetector(absolute_dbfs=self._config.absolute_dbfs)
            with self._source_factory(self._config.device, self._config.channel) as source:
                capture = AudioHealth()
                try:
                    while not self._stop.is_set():
                        samples = source.read()
                        if self._stop.is_set():
                            break
                        capture.observe(samples)
                        capture.check()
                        result = detector.update(samples)
                        self._health.audio_analysis(
                            result, capture.last, monotonic(), capture.clipped_samples
                        )
                        del samples
                except Exception:
                    self._record_failure(capture)
            # Erst nach erfolgreichem __exit__ ist die Quelle freigegeben.
            self.cleanup_safe.set()
        except Exception:
            self._record_failure(capture)

    def start(self):
        if self._thread is not None:
            raise RuntimeError("Audio-Worker nicht erneut startbar")
        self._thread = Thread(target=self._run, name="babycam-audio", daemon=True)
        self._thread.start()

    def request_stop(self):
        self._stop.set()

    def close(self, *, raise_on_failure=True):
        self.request_stop()
        if self._thread is not None:
            self._thread.join(timeout=6)
            if self._thread.is_alive():
                self._health.fail("audio_shutdown_timeout")
                raise RuntimeError("Audio-Worker konnte nicht beendet werden")
            if raise_on_failure and self.failed.is_set():
                raise RuntimeError("Audio-Worker fehlgeschlagen")
