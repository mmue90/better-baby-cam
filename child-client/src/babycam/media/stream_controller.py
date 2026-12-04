"""Lokale Encodersteuerung mit RAM-Verbraucher; keine Medienübertragung."""

from queue import Empty
from threading import Event, Thread
from time import monotonic


class StreamController:
    def __init__(self, encoder, health):
        self._encoder = encoder
        self._health = health
        self._stop = Event()
        self._consumer = None
        self._started = False
        self._attempted = False
        self._broken = False

    @property
    def cleanup_safe(self):
        return not self._broken and not self._attempted and not self._started

    @property
    def active(self):
        return self._started

    def _consume(self):
        try:
            while not self._stop.is_set():
                try:
                    frame = self._encoder.read(timeout=0.05)
                except Empty:
                    continue
                # Nur Metadaten auswerten, H.264-Nutzdaten sofort verwerfen.
                self._health.encoder_frame(
                    frame.timestamp_us, frame.keyframe, len(frame.data), monotonic()
                )
                del frame
        except Exception:
            self._health.fail("encoder_output_error")
            self._stop.set()

    def start(self):
        if self._broken:
            raise RuntimeError("Encodersteuerung erfordert Prozessneustart")
        if self._started:
            return
        if self._health.snapshot().state != "MONITORING":
            raise RuntimeError("Keine gültige lokale Analyse")
        self._stop.clear()
        self._health.encoder_starting()
        self._attempted = True
        try:
            self._encoder.start()
            self._started = True
            consumer = Thread(target=self._consume, name="babycam-encoder-drain", daemon=True)
            consumer.start()
            self._consumer = consumer
        except BaseException:
            self._broken = True
            self._health.fail("encoder_start_error")
            raise

    def stop(self):
        if not self._attempted:
            return
        # Kein wiederholter Stopp nach einem fehlgeschlagenen Hardware-Stopp.
        self._attempted = False
        self._stop.set()
        try:
            if self._consumer is not None:
                self._consumer.join(timeout=1)
                if self._consumer.is_alive():
                    raise RuntimeError("Encoder-Verbraucher blockiert")
            if self._encoder.failed.is_set():
                self._health.fail("encoder_output_error")
            self._health.encoder_stopping()
            self._encoder.stop()
            if self._encoder.failed.is_set():
                self._health.fail("encoder_output_error")
            self._health.encoder_stopped()
        except BaseException:
            self._broken = True
            self._health.fail("encoder_stop_error")
            raise
        finally:
            self._started = False
            self._consumer = None

    def reconcile(self, requested):
        # Start/Stopp ausschließlich im Medien-Steuerthread.
        if requested:
            self.start()
        else:
            self.stop()

    def close(self):
        self.stop()
