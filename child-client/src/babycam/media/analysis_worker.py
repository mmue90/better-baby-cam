"""Kontinuierliche Lores-Auswertung mit begrenzter Frame-Queue."""

from queue import Empty, Full, Queue
from threading import Event, Thread
from time import monotonic_ns


class AnalysisWorker:
    def __init__(self, camera, detector, health):
        self._camera = camera
        self._detector = detector
        self._health = health
        self._queue = Queue(maxsize=2)
        self._shutdown = Event()
        self._thread = None
        self._next_sensor = None
        self._last_sensor = None
        self._device = None

    def _fail(self, reason):
        self._health.fail(reason)
        self._shutdown.set()

    def _on_frame(self, request):
        if self._shutdown.is_set():
            return
        try:
            sensor = int(request.get_metadata()["SensorTimestamp"])
            if self._last_sensor is not None and sensor <= self._last_sensor:
                self._fail("sensor_timestamp")
                return
            self._last_sensor = sensor
            received = monotonic_ns()
            self._health.camera_frame(received / 1e9, sensor / 1e9)
            if self._next_sensor is None:
                self._next_sensor = sensor
            if sensor < self._next_sensor:
                return
            # 10 Hz im Mittel bei 25 FPS, ohne nachträgliche Aufarbeitung.
            period = 100_000_000
            self._next_sensor += ((sensor - self._next_sensor) // period + 1) * period
            pixels = request.make_array("lores")[:180, :320].copy()
            if pixels.shape != (180, 320):
                raise RuntimeError("Unerwartete Lores-Auflösung")
            if not self._shutdown.is_set():
                self._queue.put_nowait((received, pixels))
        except Full:
            self._fail("analysis_queue_overflow")
        except Exception:
            self._fail("camera_callback_error")

    def _run(self):
        try:
            while not self._shutdown.is_set():
                try:
                    received, pixels = self._queue.get(timeout=0.1)
                except Empty:
                    continue
                result = self._detector.update(pixels, received / 1e9)
                self._health.analysis(result, received / 1e9, monotonic_ns() / 1e9)
        except Exception:
            self._fail("analysis_error")

    def start(self):
        if self._thread is not None or self._shutdown.is_set():
            raise RuntimeError("Analyseworker nicht erneut startbar")
        device = self._camera.device
        if device.post_callback is not None:
            raise RuntimeError("Kamera-Callback bereits belegt")
        self._device = device
        self._thread = Thread(target=self._run, name="babycam-analysis", daemon=True)
        self._thread.start()
        device.post_callback = self._on_frame

    def close(self):
        # Lebenszyklus im Steuerthread; keine Kamerapuffer im Worker halten.
        self._shutdown.set()
        if self._device is not None:
            self._device.post_callback = None
            self._device = None
        if self._thread is not None:
            self._thread.join(timeout=2)
            if self._thread.is_alive():
                self._health.fail("analysis_join_timeout")
                raise RuntimeError("Analyseworker nicht beendet")
        while True:
            try:
                self._queue.get_nowait()
            except Empty:
                break
