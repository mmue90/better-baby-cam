"""Fortschrittsüberwachung der lokalen Audioanalyse."""

from time import monotonic

import numpy as np


class AudioHealth:
    def __init__(self, clock=monotonic):
        self.clock = clock
        self.started = clock()
        self.last = None
        self.constant_blocks = 0
        self.blocks = 0
        self.max_gap = 0.0
        self.clipped_samples = 0
        self.reason = None

    def observe(self, samples):
        now = self.clock()
        reference = self.started if self.last is None else self.last
        gap = now - reference
        if self.last is not None:
            self.max_gap = max(self.max_gap, gap)
        if gap > 1 or gap < 0:
            self.reason = self.reason or "audio_timeout"
        self.last = now
        self.blocks += 1
        self.clipped_samples += int(
            np.count_nonzero((samples >= 2147483392) | (samples <= -2147483648))
        )
        # Ein dauerhaft konstanter digitaler Kanal ist beim MEMS-Mikrofon verdächtig.
        self.constant_blocks = self.constant_blocks + 1 if samples.min() == samples.max() else 0
        if self.constant_blocks >= 50:
            self.reason = self.reason or "audio_constant"

    def check(self):
        if self.clock() - (self.started if self.last is None else self.last) > 1:
            self.reason = self.reason or "audio_timeout"
        if self.reason:
            raise RuntimeError(self.reason)
