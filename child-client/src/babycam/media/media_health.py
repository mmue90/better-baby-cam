"""Thread-sichere Zustandsüberwachung anhand tatsächlich verarbeiteter Frames."""

from dataclasses import dataclass
from threading import Lock
from time import monotonic


@dataclass(frozen=True)
class HealthSnapshot:
    state: str
    reason: str | None
    camera_age: float | None
    analysis_age: float | None
    initialized: bool
    motion_active: bool | None
    samples: int
    max_gap: float


class MediaHealth:
    def __init__(self, *, startup_timeout=8.0, camera_timeout=2.0,
                 analysis_timeout=0.35, clock=monotonic):
        self._clock = clock
        self._start = clock()
        self._startup_timeout = startup_timeout
        self._camera_timeout = camera_timeout
        self._analysis_timeout = analysis_timeout
        self._lock = Lock()
        self._camera = None
        self._sensor = None
        self._analysis = None
        self._initialized = False
        self._active = False
        self._ever_initialized = False
        self._fault = None
        self._samples = 0
        self._max_gap = 0.0

    def fail(self, reason):
        with self._lock:
            if self._fault is None:
                self._fault = reason

    def camera_frame(self, received, sensor=None):
        with self._lock:
            if self._camera is not None and received <= self._camera:
                self._fault = self._fault or "camera_timestamp"
            self._camera = received
            if sensor is not None:
                if self._sensor is not None:
                    gap = sensor - self._sensor
                    if gap <= 0 or (self._ever_initialized and gap > self._analysis_timeout):
                        self._fault = self._fault or "sensor_gap"
                self._sensor = sensor

    def analysis(self, result, received, completed):
        with self._lock:
            if self._analysis is not None:
                gap = completed - self._analysis
                self._max_gap = max(self._max_gap, gap)
                if self._ever_initialized and (gap > self._analysis_timeout or gap <= 0):
                    self._fault = self._fault or "analysis_gap"
            if completed - received > self._analysis_timeout:
                self._fault = self._fault or "analysis_latency"
            if self._ever_initialized and not result.initialized:
                self._fault = self._fault or "analysis_reset"
            self._analysis = completed
            self._initialized = result.initialized
            self._ever_initialized |= result.initialized
            self._active = result.active
            self._samples += 1

    def snapshot(self):
        with self._lock:
            now = self._clock()
            camera_age = None if self._camera is None else now - self._camera
            analysis_age = None if self._analysis is None else now - self._analysis
            reason = self._fault
            if reason is None:
                if camera_age is not None and camera_age > self._camera_timeout:
                    reason = "camera_stale"
                elif self._ever_initialized and (
                    analysis_age is None or analysis_age > self._analysis_timeout
                ):
                    reason = "analysis_stale"
                elif not self._ever_initialized and now - self._start > self._startup_timeout:
                    reason = "startup_timeout"
            if reason is not None:
                self._fault = reason
                state = "FAILED"
            elif not self._initialized:
                state = "STARTING"
            else:
                state = "MONITORING"
            return HealthSnapshot(
                state, reason, camera_age, analysis_age, self._initialized,
                self._active if state == "MONITORING" else None,
                self._samples, self._max_gap,
            )
