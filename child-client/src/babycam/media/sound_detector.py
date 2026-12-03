"""Lokale adaptive Pegelerkennung; keine Klassifikation oder Aufzeichnung."""

from collections import deque
from dataclasses import dataclass
from math import isfinite, log10

import numpy as np


@dataclass(frozen=True)
class SoundResult:
    initialized: bool
    active: bool
    rms_dbfs: float
    noise_dbfs: float
    threshold_dbfs: float


class SoundDetector:
    """20-ms-Blöcke bei 48 kHz, 100-ms-RMS und 200-ms-Bestätigung."""

    def __init__(self, *, absolute_dbfs=-35.0):
        if not isfinite(absolute_dbfs) or not -90 <= absolute_dbfs <= -10:
            raise ValueError("Absolute Schwelle außerhalb des Laborbereichs")
        self.absolute_dbfs = absolute_dbfs
        self._energy = deque(maxlen=5)
        self._noise = None
        self._blocks = 0
        self._above = 0
        self._active = False

    def update(self, samples):
        if samples.shape != (960,) or samples.dtype != np.dtype("<i4"):
            raise ValueError("Erwartet 960 vorzeichenbehaftete 32-Bit-Monosamples")
        # S32_LE normieren; Gleichanteil innerhalb des Blocks entfernen.
        values = samples.astype(np.float64) / 2147483648.0
        values -= values.mean()
        self._energy.append(float(np.mean(values * values)))
        level = 10 * log10(max(sum(self._energy) / len(self._energy), 1e-12))
        self._blocks += 1
        if self._noise is None:
            self._noise = level
        if self._blocks <= 100:
            # Warmup in ruhiger Szene; schnelle Anpassung der Baseline.
            self._noise += 0.05 * (level - self._noise)
            threshold = max(self.absolute_dbfs, self._noise + 10)
            return SoundResult(False, False, level, self._noise, threshold)
        threshold = max(self.absolute_dbfs, self._noise + 10)
        if self._active:
            self._active = level >= threshold - 5
            self._above = 0
        elif level >= threshold:
            self._above += 1
            self._active = self._above >= 10
        else:
            self._above = 0
            # Langsames Lernen nur unterhalb der Auslöseschwelle.
            self._noise += 0.01 * (level - self._noise)
        return SoundResult(True, self._active, level, self._noise, threshold)
