"""Kurze, begrenzte Kapazitätsnachprüfung ohne Vergrößerung oder Frame-Drop."""

from time import monotonic_ns

from babycam.media.webrtc_lab import LabError

WAIT_NS = {"video": 40_000_000, "audio": 20_000_000}
MAX_RETRY_AGE_NS = 150_000_000
POLL_NS = 5_000_000


class CapacityError(LabError):
    def __init__(self, items, size, waited_ns):
        super().__init__("REAL_APPSRC_FULL")
        self.items = items
        self.size = size
        self.waited_ns = waited_ns


def wait_capacity(
    kind, incoming, limits, capture_ns, sample, active, pause, *, clock=monotonic_ns, on_wait=None
):
    """Erneut abtasten; keine neuen Queues, kein Löschen abhängiger H.264-Frames."""
    start = clock()
    max_items, max_bytes = limits
    deadline = min(start + WAIT_NS[kind], capture_ns + MAX_RETRY_AGE_NS)
    waited = False
    while True:
        if not active():
            return None
        items, size = sample()
        now = clock()
        full = items >= max_items or size + incoming > max_bytes
        if not full and (not waited or now < deadline):
            return items, size, now - start if waited else 0
        if not waited and on_wait is not None:
            on_wait(items, size, start, now)
        if incoming > max_bytes or now >= deadline:
            raise CapacityError(items, size, now - start)
        waited = True
        pause(min(POLL_NS, deadline - now) / 1e9)
