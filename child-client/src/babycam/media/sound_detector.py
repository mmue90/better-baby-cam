"""Lokale adaptive Pegelerkennung; keine Klassifikation oder Aufzeichnung."""

from collections import deque
from dataclasses import dataclass
from math import isfinite, log10
from statistics import median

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

    # Laborparameter: 50 Blöcke/s, maximal 0,5 dB/s Aufwärtsanpassung.
    _MAX_RISE_PER_BLOCK = 0.01
    _LEARNING_PAUSE_BLOCKS = 100

    def __init__(self, *, absolute_dbfs=-35.0):
        if not isfinite(absolute_dbfs) or not -90 <= absolute_dbfs <= -10:
            raise ValueError("Absolute Schwelle außerhalb des Laborbereichs")
        self.absolute_dbfs = absolute_dbfs
        self._energy = deque(maxlen=5)
        self._noise = None
        self._blocks = 0
        self._warmup_levels = []
        self._learning_pause = 0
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
        if self._blocks <= 100:
            # Erste 200 ms aus der Hintergrundschätzung auslassen.
            # Median statt Mittelwert: kurze Starttransienten nicht einlernen.
            if self._blocks > 10:
                self._warmup_levels.append(level)
            # Maximal 90 skalare Werte. Keine verzögerte NumPy-Initialisierung in Block 11.
            self._noise = float(median(self._warmup_levels)) if self._warmup_levels else level
            if self._blocks == 100:
                self._warmup_levels.clear()
            threshold = max(self.absolute_dbfs, self._noise + 10)
            return SoundResult(False, False, level, self._noise, threshold)
        threshold = max(self.absolute_dbfs, self._noise + 10)
        if self._active:
            self._active = level >= threshold - 5
            self._above = 0
            self._learning_pause = self._LEARNING_PAUSE_BLOCKS
        elif level >= threshold:
            self._above += 1
            self._active = self._above >= 10
            self._learning_pause = self._LEARNING_PAUSE_BLOCKS
        else:
            self._above = 0
            delta = level - self._noise
            # Abwärts weiter nachführen; aufwärts nur fern der Auslöseschwelle
            # und nach zwei Sekunden ohne aktives Ereignis/Schwellenüberschreitung.
            if delta < 0:
                self._noise += 0.01 * delta
            elif self._learning_pause == 0 and level < threshold - 5:
                self._noise += min(0.01 * delta, self._MAX_RISE_PER_BLOCK)
            if self._learning_pause:
                self._learning_pause -= 1
        return SoundResult(True, self._active, level, self._noise, threshold)
