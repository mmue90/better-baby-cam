"""D10b.2: lokale Zeitkorrelation, ausdrücklich keine freigegebene AV-Zeitbasis."""

from dataclasses import dataclass
from threading import Lock
from time import CLOCK_BOOTTIME, clock_gettime_ns, monotonic_ns

SECOND = 1_000_000_000
AUDIO_RATE = 48_000


class TimingError(RuntimeError):
    """Fester Diagnosecode, keine Medien- oder Fremdfehlertexte."""


class SensorTimestampMatcher:
    """Zuordnung über den tatsächlich vom Encoder erzeugten PTS, nicht per FIFO."""

    def __init__(self, limit=32):
        self._lock = Lock()
        self._limit = limit
        self._pending = {}
        self._origin_us = None
        self._last_sensor = None

    def record(self, pts_us, sensor_ns):
        with self._lock:
            if (
                type(pts_us) is not int
                or type(sensor_ns) is not int
                or pts_us < 0
                or sensor_ns <= 0
                or (self._last_sensor is not None and sensor_ns <= self._last_sensor)
                or pts_us in self._pending
                or len(self._pending) >= self._limit
            ):
                raise TimingError("video_timestamp_input")
            if self._origin_us is None:
                if pts_us != 0:
                    raise TimingError("video_timestamp_origin")
                self._origin_us = sensor_ns // 1000
            if abs(sensor_ns // 1000 - self._origin_us - pts_us) > 1:
                raise TimingError("video_timestamp_relation")
            self._pending[pts_us] = sensor_ns
            self._last_sensor = sensor_ns

    def take(self, pts_us):
        with self._lock:
            if pts_us not in self._pending:
                raise TimingError("video_timestamp_unmatched")
            return self._pending.pop(pts_us)


@dataclass(frozen=True)
class ClockBracket:
    before_ns: int
    boot_ns: int
    after_ns: int

    def __post_init__(self):
        if not 0 <= self.before_ns <= self.after_ns or self.boot_ns < self.before_ns:
            raise TimingError("clock_bracket_invalid")

    @property
    def offset_low_ns(self):
        return self.boot_ns - self.after_ns

    @property
    def offset_high_ns(self):
        return self.boot_ns - self.before_ns

    def map_sensor(self, sensor_ns):
        # Grenzen für BOOTTIME -> MONOTONIC, nicht für Sensor-/Belichtungslatenz.
        low = sensor_ns - self.offset_high_ns
        high = sensor_ns - self.offset_low_ns
        if not 0 < low <= high <= self.after_ns:
            raise TimingError("video_sensor_clock_invalid")
        return low, high


def sample_clocks():
    before = monotonic_ns()
    boot = clock_gettime_ns(CLOCK_BOOTTIME)
    return ClockBracket(before, boot, monotonic_ns())


def sample_time_ns(sample_index):
    return sample_index * SECOND // AUDIO_RATE


def estimate_pcm_start(status_ns, avail, frames, buffer_frames, received_ns):
    # Nach dem Lesen verbleiben avail Frames im Ring. Dies ist eine Schätzung
    # anhand der ALSA-Position, kein physischer ADC-Zeitstempel.
    if (
        not 0 <= avail < buffer_frames
        or not 0 < frames <= buffer_frames
        or not 0 < status_ns <= received_ns
        or received_ns - status_ns > sample_time_ns(buffer_frames) + 100_000_000
    ):
        raise TimingError("audio_status_invalid")
    estimate = status_ns - sample_time_ns(avail + frames)
    if estimate <= 0:
        raise TimingError("audio_status_origin")
    return estimate


class Range:
    def __init__(self):
        self.low = None
        self.high = None

    def add(self, value):
        self.low = value if self.low is None else min(self.low, value)
        self.high = value if self.high is None else max(self.high, value)

    def report(self):
        return {"min": self.low, "max": self.high}
