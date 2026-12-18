"""Begrenzte PCM-Übergabe für einen einzelnen D8-Verbraucher."""

from collections import deque
from dataclasses import dataclass
from threading import Condition, Lock

from babycam.media.component_health import ComponentGeneration

BLOCK_SAMPLES = 960
BLOCK_BYTES = BLOCK_SAMPLES * 4
QUEUE_BLOCKS = 4
VOX_QUEUE_BLOCKS = 10


@dataclass(frozen=True)
class PcmBlock:
    source_generation: int
    sample_index: int
    data: bytes
    capture_ns: int | None = None
    received_ns: int | None = None

    def __post_init__(self):
        if type(self.source_generation) is not int or self.source_generation < 1:
            raise ValueError("Ungültige Quellgeneration")
        if (
            type(self.sample_index) is not int
            or self.sample_index < 0
            or self.sample_index % BLOCK_SAMPLES
        ):
            raise ValueError("Ungültige Sampleposition")
        if type(self.data) is not bytes or len(self.data) != BLOCK_BYTES:
            raise ValueError("Erwartet unveränderlichen S32LE-Monoblock")
        if self.capture_ns is not None or self.received_ns is not None:
            if (
                type(self.capture_ns) is not int
                or type(self.received_ns) is not int
                or not 0 < self.capture_ns <= self.received_ns < 2**63
            ):
                raise ValueError("Ungültige PCM-Aufnahmezeit")

    @property
    def pts_ns(self):
        return self.sample_index * 1_000_000_000 // 48_000


class PcmHandoff:
    """Kein Warten auf freien Platz; Überlauf verriegelt nur diese Übergabe."""

    def __init__(self, generation: ComponentGeneration, *, vox=False):
        self._capacity = VOX_QUEUE_BLOCKS if vox else QUEUE_BLOCKS
        self.generation = generation
        self._lock = Lock()
        self._ready = Condition(self._lock)
        self._blocks = deque()
        self._next_sample = None
        self._closed = False
        self._fault = None
        self._peak = 0
        self._offered = 0
        self._taken = 0

    @property
    def fault(self):
        with self._lock:
            return self._fault

    @property
    def closed(self):
        with self._lock:
            return self._closed

    def diagnostics(self):
        with self._lock:
            return {
                "pcm_peak_blocks": self._peak,
                "pcm_offered": self._offered,
                "pcm_taken": self._taken,
                "pcm_fault": self._fault,
            }

    def _fail(self, reason):
        self._fault = reason
        self._blocks.clear()
        self._ready.notify_all()

    def offer(self, generation, block: PcmBlock):
        # Der Token bindet auch die Verbrauchergeneration, nicht nur die Quelle.
        if generation != self.generation or block.source_generation != self.generation.source:
            return False
        with self._lock:
            if self._closed or self._fault is not None:
                return False
            if self._next_sample is not None and block.sample_index != self._next_sample:
                self._fail("pcm_sequence_gap")
                return False
            if len(self._blocks) >= self._capacity:
                self._fail("pcm_queue_overflow")
                return False
            self._blocks.append(block)
            self._offered += 1
            self._peak = max(self._peak, len(self._blocks))
            self._next_sample = block.sample_index + BLOCK_SAMPLES
            self._ready.notify()
            return True

    def take(self, generation, *, timeout=0):
        if generation != self.generation:
            return None
        with self._ready:
            if timeout:
                self._ready.wait_for(
                    lambda: self._closed or self._fault is not None or bool(self._blocks),
                    timeout=timeout,
                )
            if self._closed or self._fault is not None or not self._blocks:
                return None
            self._taken += 1
            return self._blocks.popleft()

    def close(self):
        # Bereits entnommene Daten muss der spätere Ausgabe-Gate separat invalidieren.
        with self._lock:
            self._closed = True
            self._blocks.clear()
            self._ready.notify_all()
