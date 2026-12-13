"""Begrenzte, medienfreie Prozess- und Quellstatistik für alle Laufzeitprofile."""

import json
import resource
from pathlib import Path
from time import monotonic, process_time

from babycam.media.real_lab_profile import SAMPLE_SECONDS


def read_rss_kib():
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1])
    except (OSError, ValueError, IndexError):
        pass
    return None


def read_temperature_c():
    try:
        value = int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) / 1000
        return value if -20 <= value <= 150 else None
    except (OSError, ValueError):
        return None


class RealLabMetrics:
    def __init__(self, profile, *, clock=monotonic, cpu_clock=process_time):
        self.profile = profile
        self.clock = clock
        self.cpu_clock = cpu_clock
        self.start = self.last = clock()
        self.cpu_start = self.cpu_last = cpu_clock()

    def sample(self, sources, gate, *, force=False, reason="periodic"):
        now = self.clock()
        elapsed = now - self.last
        if not force and elapsed < SAMPLE_SECONDS:
            return None
        cpu = self.cpu_clock()
        total = now - self.start

        def percentage(cpu_seconds, wall_seconds):
            return round(100 * cpu_seconds / wall_seconds, 2) if wall_seconds > 0 else None

        report = {
            "schema": 1,
            "profile_s": self.profile.seconds,
            "reason": reason,
            "elapsed_s": round(total, 3),
            "cpu_percent_one_core_interval": percentage(cpu - self.cpu_last, elapsed),
            "cpu_percent_one_core_total": percentage(cpu - self.cpu_start, total),
            "rss_kib": read_rss_kib(),
            "max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "temperature_zone0_c": read_temperature_c(),
            "sources": sources.diagnostics(),
            "rtp_gate": gate.report(),
        }
        self.last, self.cpu_last = now, cpu
        return report

    def emit(self, sources, gate, **kwargs):
        report = self.sample(sources, gate, **kwargs)
        if report is not None:
            print("D10c METRICS " + json.dumps(report, separators=(",", ":")), flush=True)
