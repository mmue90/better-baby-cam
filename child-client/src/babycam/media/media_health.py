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
    last_motion_at: float | None = None
    encoder_state: str = "OFF"
    encoder_frames: int = 0
    encoder_age: float | None = None
    encoder_first_frame_ms: float | None = None
    encoder_max_gap_ms: float = 0.0
    encoder_cycles: int = 0
    audio_required: bool = False
    audio_initialized: bool = False
    sound_active: bool | None = None
    last_sound_at: float | None = None
    audio_age: float | None = None
    audio_blocks: int = 0
    audio_max_gap: float = 0.0
    audio_clipped: int = 0
    rms_dbfs: float | None = None
    noise_dbfs: float | None = None
    threshold_dbfs: float | None = None


class MediaHealth:
    def __init__(
        self,
        *,
        startup_timeout=8.0,
        camera_timeout=2.0,
        analysis_timeout=0.35,
        audio_required=False,
        clock=monotonic,
    ):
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
        self._last_motion = None
        self._audio_required = audio_required
        self._audio_received = None
        self._audio_completed = None
        self._audio_initialized = False
        self._sound_active = False
        self._last_sound = None
        self._audio_blocks = 0
        self._audio_max_gap = 0.0
        self._audio_clipped = 0
        self._audio_result = None
        self._encoder_state = "OFF"
        self._encoder_started_at = None
        self._encoder_received = None
        self._encoder_pts = None
        self._encoder_frames = 0
        self._encoder_first_ms = None
        self._encoder_max_gap_ms = 0.0
        self._encoder_cycles = 0
        self._camera_receive_max_gap_ms = None
        self._camera_first_receive_ms = None
        self._encoder_generation_frames = 0
        self._encoder_generation_pts_max_gap_ms = None
        self._encoder_generation_receive_max_gap_ms = None
        # Vorläufige Laborgrenzen, nicht die Ende-zu-Ende-Latenz.
        self._encoder_timeout = 1.0
        self._encoder_pts_limit_us = 120_000

    @property
    def fault_reason(self):
        # Auswertung beim Cleanup ohne neue zeitbasierte Fehler zu erzeugen.
        with self._lock:
            return self._fault

    def fail(self, reason):
        with self._lock:
            if self._fault is None:
                self._fault = reason

    def camera_frame(self, received, sensor=None):
        with self._lock:
            if self._camera is not None:
                gap = (received - self._camera) * 1000
                self._camera_receive_max_gap_ms = max(
                    self._camera_receive_max_gap_ms or 0.0, gap
                )
                if received <= self._camera:
                    self._fault = self._fault or "camera_timestamp"
            else:
                self._camera_first_receive_ms = (received - self._start) * 1000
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
            if result.initialized and result.active and self._fault is None:
                self._last_motion = completed
            self._samples += 1

    def audio_analysis(self, result, received, completed, clipped=0):
        with self._lock:
            if not self._audio_required:
                self._fault = self._fault or "unexpected_audio"
                return
            reference = self._start if self._audio_completed is None else self._audio_completed
            if (
                completed - reference > 1
                or completed < reference
                or not 0 <= completed - received <= 1
            ):
                self._fault = self._fault or "audio_analysis_gap"
            if self._audio_received is not None:
                gap = received - self._audio_received
                self._audio_max_gap = max(self._audio_max_gap, gap)
                if gap <= 0 or gap > 1:
                    self._fault = self._fault or "audio_receive_gap"
            if self._audio_initialized and not result.initialized:
                self._fault = self._fault or "audio_analysis_reset"
            self._audio_received = received
            self._audio_completed = completed
            self._audio_initialized = result.initialized
            self._sound_active = result.active
            self._audio_blocks += 1
            self._audio_clipped = clipped
            self._audio_result = result
            if result.initialized and result.active and self._fault is None:
                self._last_sound = completed

    def encoder_starting(self):
        with self._lock:
            if self._encoder_state != "OFF" or self._fault is not None:
                raise RuntimeError("Encoderstart nicht zulässig")
            self._encoder_state = "STARTING"
            self._encoder_started_at = self._clock()
            self._encoder_received = None
            self._encoder_pts = None
            self._encoder_frames = 0
            self._encoder_first_ms = None
            self._encoder_max_gap_ms = 0.0
            self._encoder_cycles += 1

    def encoder_frame(self, timestamp_us, keyframe, size, received):
        with self._lock:
            if self._encoder_state not in ("STARTING", "ACTIVE"):
                self._fault = self._fault or "unexpected_encoder_frame"
                return
            if type(timestamp_us) is not int or timestamp_us < 0 or size <= 0:
                self._fault = self._fault or "encoder_frame_invalid"
                return
            previous = self._encoder_received
            reference = self._encoder_started_at if previous is None else previous
            if previous is not None:
                self._encoder_generation_receive_max_gap_ms = max(
                    self._encoder_generation_receive_max_gap_ms or 0.0,
                    (received - previous) * 1000,
                )
            if received - reference > self._encoder_timeout or received < reference:
                self._fault = self._fault or "encoder_timeout"
            if self._encoder_pts is None:
                if not keyframe:
                    self._fault = self._fault or "encoder_first_keyframe"
                self._encoder_first_ms = (received - self._encoder_started_at) * 1000
            else:
                gap = timestamp_us - self._encoder_pts
                if gap <= 0 or gap > self._encoder_pts_limit_us:
                    self._fault = self._fault or "encoder_pts_gap"
                self._encoder_max_gap_ms = max(self._encoder_max_gap_ms, gap / 1000)
                self._encoder_generation_pts_max_gap_ms = max(
                    self._encoder_generation_pts_max_gap_ms or 0.0, gap / 1000
                )
            self._encoder_pts = timestamp_us
            self._encoder_received = received
            self._encoder_frames += 1
            self._encoder_generation_frames += 1
            if self._fault is None:
                self._encoder_state = "ACTIVE"

    def encoder_stopping(self):
        with self._lock:
            self._encoder_state = "STOPPING"

    def encoder_stopped(self):
        with self._lock:
            self._encoder_state = "OFF"

    def diagnostics(self):
        with self._lock:
            return {
                "samples": self._samples,
                "camera_first_receive_ms": self._camera_first_receive_ms,
                "camera_receive_max_gap_ms": self._camera_receive_max_gap_ms,
                "analysis_max_gap_ms": self._max_gap * 1000 if self._samples > 1 else None,
                "encoder_cycles": self._encoder_cycles,
                "encoder_frames_last_cycle": self._encoder_frames,
                "encoder_frames_generation": self._encoder_generation_frames,
                "encoder_first_frame_ms": self._encoder_first_ms,
                "encoder_pts_max_gap_ms": self._encoder_generation_pts_max_gap_ms,
                "encoder_receive_max_gap_ms": self._encoder_generation_receive_max_gap_ms,
                "fault": self._fault,
            }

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
            audio_age = None if self._audio_completed is None else now - self._audio_completed
            if reason is None and self._audio_required:
                reference = self._start if self._audio_completed is None else self._audio_completed
                if now - reference > 1:
                    reason = "audio_stale"
                elif not self._audio_initialized and now - self._start > self._startup_timeout:
                    reason = "audio_startup_timeout"
            if reason is None and self._encoder_state in ("STARTING", "ACTIVE"):
                reference = self._encoder_received
                if reference is None:
                    reference = self._encoder_started_at
                if now - reference > self._encoder_timeout:
                    reason = "encoder_timeout"
            if reason is not None:
                self._fault = reason
                state = "FAILED"
            elif not self._initialized or (self._audio_required and not self._audio_initialized):
                state = "STARTING"
            else:
                state = "MONITORING"
            return HealthSnapshot(
                state,
                reason,
                camera_age,
                analysis_age,
                self._initialized,
                self._active if state == "MONITORING" else None,
                self._samples,
                self._max_gap,
                self._last_motion if state == "MONITORING" else None,
                self._encoder_state,
                self._encoder_frames,
                None
                if self._encoder_state == "OFF" or self._encoder_received is None
                else now - self._encoder_received,
                self._encoder_first_ms,
                self._encoder_max_gap_ms,
                self._encoder_cycles,
                self._audio_required,
                self._audio_initialized,
                self._sound_active if self._audio_required and state == "MONITORING" else None,
                self._last_sound if state == "MONITORING" else None,
                audio_age,
                self._audio_blocks,
                self._audio_max_gap,
                self._audio_clipped,
                None if self._audio_result is None else self._audio_result.rms_dbfs,
                None if self._audio_result is None else self._audio_result.noise_dbfs,
                None if self._audio_result is None else self._audio_result.threshold_dbfs,
            )
