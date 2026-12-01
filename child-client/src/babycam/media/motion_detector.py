"""Adaptive Hintergrunddifferenz für den Y-Kanal, ohne Medienaufzeichnung."""
from dataclasses import dataclass
from math import isfinite

import numpy as np


@dataclass(frozen=True)
class MotionResult:
    score: float
    active: bool
    initialized: bool


class MotionDetector:
    def __init__(
        self, threshold=18, ratio=0.005, duration=0.2, learning_rate=0.02,
        roi=None, max_gap=0.35,
    ):
        if not (
            0 < threshold <= 255 and 0 < ratio <= 1
            and 0 <= duration < float("inf") and 0 < learning_rate <= 1
            and 0 < max_gap < float("inf")
        ):
            raise ValueError("Ungültige Bewegungsparameter")
        self.threshold = threshold
        self.ratio = ratio
        self.duration = duration
        self.learning_rate = learning_rate
        self.max_gap = max_gap
        self.roi = None if roi is None else np.array(roi, dtype=bool, copy=True)
        if self.roi is not None and (self.roi.shape != (180, 320) or not self.roi.any()):
            raise ValueError("ROI muss 180×320 groß und nicht leer sein")
        self.reset()

    def reset(self):
        # Bei IR-Umschaltung oder Kamera-Neustart explizit aufrufen.
        self._background = None
        self._since = None
        self._last = None

    def update(self, pixels, now):
        if pixels.shape != (180, 320) or pixels.dtype != np.uint8:
            raise ValueError("Y-Kanal muss 180×320 uint8 sein")
        if not isfinite(now) or (self._last is not None and now <= self._last):
            raise ValueError("Zeitstempel muss streng monoton steigen")
        if self._last is not None and now - self._last > self.max_gap:
            self.reset()
        self._last = now
        current = pixels.astype(np.float32)
        if self._background is None:
            self._background = current
            return MotionResult(0.0, False, False)

        delta = current - self._background
        # Globale additive Helligkeitsänderung robust über den Median abziehen.
        offset = float(np.median(delta))
        changed = np.abs(delta - offset) > self.threshold
        selected = changed if self.roi is None else changed[self.roi]
        score = float(np.mean(selected))

        # Bewegte Pixel nicht sofort in den Hintergrund übernehmen.
        # Gleichmäßige Helligkeitsänderungen dagegen adaptiv nachführen.
        self._background += self.learning_rate * np.where(changed, offset, delta)
        if score >= self.ratio:
            if self._since is None:
                self._since = now
        else:
            self._since = None
        active = self._since is not None and now - self._since >= self.duration
        return MotionResult(score, active, True)
