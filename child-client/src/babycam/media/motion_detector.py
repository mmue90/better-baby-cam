"""Adaptive Hintergrunddifferenz mit zeitlicher Bewegungsbestätigung."""

from dataclasses import dataclass
from math import isfinite

import numpy as np

from babycam.common.video_format import LUMA_SHAPE


@dataclass(frozen=True)
class MotionResult:
    score: float
    active: bool
    initialized: bool
    temporal_score: float = 0.0
    background_score: float = 0.0


class MotionDetector:
    def __init__(
        self,
        threshold=18,
        ratio=0.005,
        duration=0.2,
        learning_rate=0.02,
        roi=None,
        max_gap=0.35,
        warmup=2.0,
        temporal_window=0.5,
    ):
        if not (
            0 < threshold <= 255
            and 0 < ratio <= 1
            and 0 <= duration < float("inf")
            and 0 < learning_rate <= 1
            and 0 < max_gap < float("inf")
            and 0 <= warmup < float("inf")
            and duration < temporal_window < float("inf")
        ):
            raise ValueError("Ungültige Bewegungsparameter")
        self.threshold = threshold
        self.ratio = ratio
        self.duration = duration
        self.learning_rate = learning_rate
        self.max_gap = max_gap
        self.warmup = warmup
        self.temporal_window = temporal_window
        self.roi = None if roi is None else np.array(roi, dtype=bool, copy=True)
        if self.roi is not None and (self.roi.shape != LUMA_SHAPE or not self.roi.any()):
            raise ValueError("ROI muss 240×320 groß und nicht leer sein")
        self.reset()

    def reset(self):
        # Bei IR-Umschaltung oder Kamera-Neustart explizit aufrufen.
        self._background = None
        self._previous = None
        self._started = None
        self._since = None
        self._last = None
        self._last_temporal = None

    def _difference(self, current, reference):
        delta = current - reference
        offset = float(np.median(delta))
        changed = np.abs(delta - offset) > self.threshold
        selected = changed if self.roi is None else changed[self.roi]
        return float(np.mean(selected)), changed

    def update(self, pixels, now):
        if pixels.shape != LUMA_SHAPE or pixels.dtype != np.uint8:
            raise ValueError("Y-Kanal muss 240×320 uint8 sein")
        if not isfinite(now) or (self._last is not None and now <= self._last):
            raise ValueError("Zeitstempel muss streng monoton steigen")
        if self._last is not None and now - self._last > self.max_gap:
            self.reset()
        self._last = now
        current = pixels.astype(np.float32)
        if self._started is None:
            self._started = now
        if self._background is None or now - self._started < self.warmup:
            # Während des Einschwingens kein gültiges Erkennungsergebnis liefern.
            self._background = current.copy()
            self._previous = current
            return MotionResult(0.0, False, False)

        temporal, _ = self._difference(current, self._previous)
        background, changed = self._difference(current, self._background)
        self._previous = current
        if temporal >= self.ratio:
            self._last_temporal = now
        recent = (
            self._last_temporal is not None and now - self._last_temporal < self.temporal_window
        )
        # Hintergrundabweichung allein darf keinen dauerhaften Alarm erzeugen.
        candidate = temporal >= self.ratio or (recent and background >= self.ratio)
        if candidate:
            if self._since is None:
                self._since = now
        else:
            self._since = None

        # Auch statisch veränderte Bereiche lernen; während Bewegung langsamer.
        rate = np.where(changed & candidate, self.learning_rate * 0.1, self.learning_rate)
        self._background += rate * (current - self._background)
        active = self._since is not None and now - self._since >= self.duration
        return MotionResult(
            max(temporal, background) if candidate else 0.0,
            active,
            True,
            temporal,
            background,
        )
