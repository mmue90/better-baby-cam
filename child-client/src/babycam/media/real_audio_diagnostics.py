"""D10c: begrenzte Zeitmessungen, keine PCM-Daten oder zusätzlichen ALSA-Abfragen."""

import errno
from contextlib import contextmanager
from threading import Lock
from time import monotonic_ns

from babycam.media.d10b_clock import TimingError
from babycam.media.webrtc_lab import LabError

DEFAULT_BUFFER_MS = 160
BUFFER_CHOICES = (80, 160, 240)
START_TIMEOUT_NS = 7_000_000_000

STAGES = (
    "camera_start",
    "encoder_start",
    "opus_start",
    "video_start_wait",
    "alsa_start",
    "alsa_read",
    "audio_health",
    "opus_push",
    "opus_pull",
    "audio_handoff",
    "audio_appsrc",
)


def wait_video_start(ready, stop, active, deadline, *, clock=monotonic_ns):
    """Kein ALSA-Start während der Kamera-/Encoderinitialisierung."""
    while not stop.is_set():
        if not active():
            raise LabError("REAL_REVOKED")
        remaining = deadline - clock()
        if remaining <= 0:
            raise LabError("REAL_SOURCE_START_TIMEOUT")
        if ready.is_set():
            return True
        stop.wait(min(0.02, remaining / 1e9))
    return False


class AudioDiagnostics:
    def __init__(self, buffer_ms, *, clock=monotonic_ns):
        self._clock = clock
        self._origin = clock()
        self._lock = Lock()
        self._stages = {
            name: {"calls": 0, "max_ns": 0, "total_ns": 0, "first_end_ns": None}
            for name in STAGES
        }
        self._requested = buffer_ms
        self._confirmed = None
        self._last_read_start = None
        self._last_read_end = None
        self._read_start_gap = 0
        self._read_idle = 0
        self._blocks = 0
        self._peak_avail = None
        self._last_avail = None
        self._xrun = 0
        self._read_failure = None

    @contextmanager
    def measure(self, name):
        start = self._clock()
        try:
            yield
        finally:
            end = self._clock()
            with self._lock:
                stage = self._stages[name]
                stage["calls"] += 1
                stage["max_ns"] = max(stage["max_ns"], end - start)
                stage["total_ns"] += end - start
                if stage["first_end_ns"] is None:
                    stage["first_end_ns"] = end - self._origin

    def confirmed_geometry(self, frames):
        with self._lock:
            self._confirmed = frames

    def read(self, source):
        now = self._clock()
        with self._lock:
            if self._last_read_start is not None:
                self._read_start_gap = max(self._read_start_gap, now - self._last_read_start)
            if self._last_read_end is not None:
                self._read_idle = max(self._read_idle, now - self._last_read_end)
            self._last_read_start = now
        with self.measure("alsa_read"):
            try:
                samples, timing = source.read()
            except Exception as exc:
                end = self._clock()
                # Nur bekannte numerische ALSA-Codes, keine Fremdfehlertexte.
                code = str(exc) if isinstance(exc, TimingError) else ""
                xrun = code in (
                    f"alsa_read_{errno.EPIPE}",
                    f"alsa_wait_{errno.EPIPE}",
                    f"alsa_htimestamp_{errno.EPIPE}",
                    "alsa_status_xrun",
                )
                with self._lock:
                    self._xrun += int(xrun)
                    self._read_failure = {
                        "elapsed_ns": end - self._origin,
                        "read_duration_ns": end - now,
                        "since_last_success_ns": (
                            end - self._last_read_end if self._last_read_end is not None else None
                        ),
                        "xrun": xrun,
                    }
                raise
            end = self._clock()
            with self._lock:
                self._last_read_end = end
                self._blocks += 1
                self._last_avail = timing.avail_frames
                self._peak_avail = max(self._peak_avail or 0, timing.avail_frames)
            return samples, timing

    def report(self):
        with self._lock:
            return {
                "requested_buffer_ms": self._requested,
                "confirmed_buffer_frames": self._confirmed,
                "read_blocks": self._blocks,
                "max_read_start_gap_ns": self._read_start_gap,
                "max_between_reads_ns": self._read_idle,
                "post_read_avail_frames_last": self._last_avail,
                "post_read_avail_frames_peak_sampled": self._peak_avail,
                "xrun_count": self._xrun,
                "read_failure": self._read_failure.copy() if self._read_failure else None,
                "stages": {name: stage.copy() for name, stage in self._stages.items()},
            }
