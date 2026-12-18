"""Zeitlich begrenzte I4.1-Diagnose ohne Rohdaten oder Freigaben."""

import logging
from pathlib import Path
from time import monotonic

LOG = logging.getLogger(__name__)


def trace_enabled():
    try:
        info = Path("/run/babycam-i41-trace").lstat()
    except OSError:
        return False
    return info.st_uid == 0 and info.st_mode == 0o40700


class DetectorTrace:
    """Je Worker nur skalare Maxima und Zähler für ein Sekundenintervall."""

    def __init__(self, kind, detector, now):
        self.kind = kind
        self.detector = detector
        self.until = now + 120
        self.reset(now)

    def reset(self, now):
        self.next_report = now + 1
        self.count = self.active = self.above = 0
        self.peak = self.secondary = self.margin = float("-inf")
        self.longest = self.run = 0

    def observe(self, result, now):
        if now >= self.until or not result.initialized:
            return
        self.count += 1
        self.active += int(result.active)
        if self.kind == "vox":
            self.peak = max(self.peak, result.rms_dbfs)
            delta = result.rms_dbfs - result.threshold_dbfs
        else:
            self.peak = max(self.peak, result.temporal_score)
            self.secondary = max(self.secondary, result.background_score)
            delta = result.score - self.detector.ratio
        self.margin = max(self.margin, delta)
        self.above += int(delta >= 0)
        self.run = self.run + 1 if delta >= 0 else 0
        self.longest = max(self.run, self.longest)
        if now < self.next_report:
            return
        if self.kind == "vox":
            values = (
                f"peak_dbfs={self.peak:.2f} noise_dbfs={result.noise_dbfs:.2f} "
                f"threshold_dbfs={result.threshold_dbfs:.2f} margin_db={self.margin:.2f}"
            )
        else:
            values = (
                f"temporal_max={self.peak:.6f} background_max={self.secondary:.6f} "
                f"ratio={self.detector.ratio:.6f} duration_s={self.detector.duration:.3f} "
                f"pixel_threshold={self.detector.threshold}"
            )
        LOG.info(
            "i41_detector kind=%s samples=%d above=%d longest=%d active=%d %s",
            self.kind,
            self.count,
            self.above,
            self.longest,
            self.active,
            values,
        )
        self.reset(now)


class EventTrace:
    def __init__(self, role):
        self.role = role
        self.until = monotonic() + 120 if trace_enabled() else 0
        self.next_report = 0
        self.previous = None

    def observe(self, records, now):
        if now >= self.until:
            return
        motion, vox = records["motion"], records["vox"]
        key = tuple((r["active"], r["last_event_at"] is not None) for r in (motion, vox))
        if now < self.next_report and key == self.previous:
            return
        self.previous = key
        self.next_report = now + 1
        LOG.info(
            "i41_path role=%s motion=%s motion_at=%s motion_n=%d vox=%s vox_at=%s vox_n=%d",
            self.role,
            motion["active"],
            motion["last_event_at"],
            motion["count"],
            vox["active"],
            vox["last_event_at"],
            vox["count"],
        )
