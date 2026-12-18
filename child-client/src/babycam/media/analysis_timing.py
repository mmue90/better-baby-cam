# SPDX-License-Identifier: GPL-3.0-or-later
"""Begrenzte Zeitdiagnose je Analyse-Worker ohne Medieninhalte."""

from time import monotonic, thread_time


class AnalysisTiming:
    def __init__(self):
        self.created = monotonic()
        self.started = None
        self.init_ms = None
        self.first_ms = None
        self.ready_ms = None
        self.count = 0
        self.age_max = None
        self.peak = 0
        self.slowest = 0
        self.max_ms = 0.0
        self.cpu_ms = 0.0

    def begin(self):
        self.started = monotonic()

    def initialized(self):
        self.init_ms = (monotonic() - self.started) * 1000

    def measure(self, received, depth=1):
        self.before = monotonic()
        self.peak = max(self.peak, depth)
        if received is not None:
            age = (self.before - received) * 1000
            if age >= 0:
                self.age_max = max(self.age_max or 0, age)
        self.cpu_start = thread_time()

    def finish(self, ready):
        self.cpu_ms += (thread_time() - self.cpu_start) * 1000
        now = monotonic()
        self.count += 1
        elapsed = (now - self.before) * 1000
        if elapsed > self.max_ms:
            self.max_ms = elapsed
            self.slowest = self.count
        if self.first_ms is None:
            self.first_ms = (now - self.created) * 1000
        if ready and self.ready_ms is None:
            self.ready_ms = (now - self.created) * 1000

    def report(self, log, kind, token, queue=None):
        def ms(value):
            return "?" if value is None else round(value, 3)

        log.info(
            "I1.1 %s generation=%s thread_ms=%s init_ms=%s first_ms=%s ready_ms=%s "
            "updates=%d update_max_ms=%s slowest_index=%d update_cpu_ms=%s "
            "age_max_ms=%s queue_peak=%d fault=%s",
            kind,
            token,
            ms((self.started - self.created) * 1000),
            ms(self.init_ms),
            ms(self.first_ms),
            ms(self.ready_ms),
            self.count,
            ms(self.max_ms),
            self.slowest,
            ms(self.cpu_ms),
            ms(self.age_max),
            queue["pcm_peak_blocks"] if queue else self.peak,
            queue["pcm_fault"] if queue else None,
        )
