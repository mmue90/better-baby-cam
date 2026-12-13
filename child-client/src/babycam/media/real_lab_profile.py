"""Wiederverwendbare D10c-Laufzeitprofile; keine Produktfreigabe."""

from dataclasses import dataclass

PROFILES = (15, 60, 600, 3600)
HEARTBEAT_FIRST_TIMEOUT = 10
HEARTBEAT_TIMEOUT = 5
LEASE_SECONDS = 15
SAMPLE_SECONDS = 10


@dataclass(frozen=True)
class RealLabProfile:
    seconds: int = 15

    def __post_init__(self):
        if type(self.seconds) is not int or self.seconds not in PROFILES:
            raise ValueError("REAL_LAB_DURATION")

    @property
    def ready(self):
        return f"ready{self.seconds}"

    @property
    def media_limit(self):
        return self.seconds + 30

    @property
    def outer_limit(self):
        return self.seconds + 145
