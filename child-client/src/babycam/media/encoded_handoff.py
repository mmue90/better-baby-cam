"""D10b.3: einmalige lokale Laborfreigabe; keine Netzwerk-Ausgabeschnittstelle."""

from collections import deque
from dataclasses import dataclass, field
from threading import Lock
from time import monotonic_ns
from uuid import uuid4

from babycam.media.component_health import ComponentGeneration
from babycam.media.d10b_sources import MAX_AU_BYTES, SourceProbeError, validate_video_au
from babycam.media.gst_opus import FRAME_NS, MAX_ENCODED_PACKET_BYTES

MAX_AGE_NS = 500_000_000
MAX_LEASE_NS = 90_000_000_000
VIDEO_CLOCK = "sensor_boottime_mapped"
AUDIO_CLOCK = "alsa_ring_estimate_unvalidated_opus_mapping"


@dataclass(frozen=True)
class PathToken:
    session: str
    epoch: int
    kind: str
    generation: ComponentGeneration


@dataclass(frozen=True)
class EncodedUnit:
    sequence: int
    codec_pts_ns: int
    duration_ns: int
    capture_ns: int
    received_ns: int
    clock_basis: str
    data: bytes = field(repr=False)
    keyframe: bool = False
    clock_low_ns: int | None = None
    clock_high_ns: int | None = None
    sensor_ns: int | None = None


@dataclass(frozen=True)
class Claim:
    token: PathToken
    sequence: int


@dataclass(frozen=True)
class LocalReceipt:
    sequence: int
    session_pts_ns: int
    codec_pts_ns: int
    size: int
    clock_basis: str


class _Path:
    def __init__(self, token, max_items, max_bytes):
        self.token = token
        self.dispatch_lock = Lock()
        self.max_items = max_items
        self.max_bytes = max_bytes
        self.queue = deque()
        self.bytes = 0
        self.peak_items = 0
        self.peak_bytes = 0
        self.offered = 0
        self.consumed = 0
        self.consumed_bytes = 0
        self.waiting_idr = token.kind == "video"
        self.skipped = 0
        self.pregrant = 0
        self.last = None
        self.source_at = None
        self.claim = None
        self.closed = False
        self.fault = None


class LocalEncodedHandoff:
    """Nur vertrauenswürdige lokale Besitzer; kein Ersatz für Peer-Authentifizierung.

    Keine externen Callbacks unter dem Queue-Schloss, kein Warten auf freien Platz.
    Claim enthält keine Medien. Commit und Widerruf sind atomar gegeneinander.
    Die lokale Senke zählt und verwirft; appsrc benötigt eine eigene Ausgabebarriere.
    """

    def __init__(
        self,
        *,
        epoch,
        video_generation,
        audio_generation,
        lease_ns,
        clock=monotonic_ns,
        renewable=False,
    ):
        if (
            type(epoch) is not int
            or epoch < 1
            or not isinstance(video_generation, ComponentGeneration)
            or not isinstance(audio_generation, ComponentGeneration)
            or type(renewable) is not bool
            or type(lease_ns) is not int
            or not 0 < lease_ns <= MAX_LEASE_NS
        ):
            raise ValueError("handoff_grant_invalid")
        self._clock = clock
        self._renewable = renewable
        self._lock = Lock()
        self._start = clock()
        self._last_now = self._start
        self._expires = self._start + lease_ns
        session = uuid4().hex
        self._paths = {
            "video": _Path(PathToken(session, epoch, "video", video_generation), 8, 4 * 1024**2),
            "audio": _Path(PathToken(session, epoch, "audio", audio_generation), 16, 64 * 1024),
        }

    def renew(self, lease_ns):
        # Nur expliziter Laborbesitzer nach authentifiziertem Lebenszeichen.
        # Keine Wiederbelebung abgelaufener, widerrufener oder veralteter Pfade.
        if not self._renewable or type(lease_ns) is not int or not 0 < lease_ns <= MAX_LEASE_NS:
            return False
        with self._lock:
            now = self._now()
            if now is None or not all(self._fresh(path, now) for path in self._paths.values()):
                return False
            self._expires = now + lease_ns
            return True

    def token(self, kind):
        return self._paths[kind].token

    def _path(self, token):
        if not isinstance(token, PathToken):
            return None
        path = self._paths.get(token.kind)
        return path if path is not None and path.token == token else None

    @staticmethod
    def _close(path, fault=None):
        path.closed = True
        path.fault = path.fault or fault
        path.queue.clear()
        path.bytes = 0
        path.claim = None
        path.last = None

    def _now(self):
        now = self._clock()
        if type(now) is not int or now < self._last_now:
            for path in self._paths.values():
                self._close(path, "handoff_clock_regression")
            return None
        self._last_now = now
        if now >= self._expires:
            for path in self._paths.values():
                if not path.closed:
                    self._close(path, "handoff_lease_expired")
            return None
        return now

    def _fresh(self, path, now):
        if path.closed or now is None:
            return False
        if path.source_at is not None and now - path.source_at > MAX_AGE_NS:
            self._close(path, "handoff_source_stale")
            return False
        if path.queue and now - self._earliest(path.queue[0]) > MAX_AGE_NS:
            self._close(path, "handoff_queue_stale")
            return False
        return True

    @staticmethod
    def _earliest(unit):
        return unit.clock_low_ns if unit.clock_low_ns is not None else unit.capture_ns

    @staticmethod
    def _validate(unit, kind):
        if not isinstance(unit, EncodedUnit):
            raise ValueError("handoff_unit_invalid")
        limit = MAX_AU_BYTES if kind == "video" else MAX_ENCODED_PACKET_BYTES
        if (
            any(
                type(value) is not int or not 0 <= value < 2**63
                for value in (
                    unit.sequence,
                    unit.codec_pts_ns,
                    unit.duration_ns,
                    unit.capture_ns,
                    unit.received_ns,
                )
            )
            or not 0 < unit.duration_ns <= (40_000_000 if kind == "video" else FRAME_NS)
            or type(unit.data) is not bytes
            or not 0 < len(unit.data) <= limit
            or type(unit.keyframe) is not bool
            or unit.capture_ns > unit.received_ns
        ):
            raise ValueError("handoff_unit_invalid")
        if kind == "video":
            if (
                unit.clock_basis != VIDEO_CLOCK
                or type(unit.clock_low_ns) is not int
                or type(unit.clock_high_ns) is not int
                or not 0 < unit.clock_low_ns <= unit.capture_ns <= unit.clock_high_ns
                or unit.clock_high_ns > unit.received_ns
            ):
                raise ValueError("handoff_video_clock")
            return validate_video_au(unit, first=False)
        if (
            unit.clock_basis != AUDIO_CLOCK
            or unit.clock_low_ns is not None
            or unit.clock_high_ns is not None
            or unit.keyframe
        ):
            raise ValueError("handoff_audio_clock")
        return False

    def offer(self, token, unit, *, source_observed_ns):
        # Strukturprüfung außerhalb des Schlosses. Nachher Freigabe erneut prüfen.
        path = self._path(token)
        if path is None:
            return False
        try:
            idr = self._validate(unit, token.kind)
        except (ValueError, SourceProbeError):
            with self._lock:
                if not path.closed:
                    self._close(path, "handoff_unit_invalid")
            return False
        with self._lock:
            now = self._now()
            if not self._fresh(path, now):
                return False
            if self._earliest(unit) < self._start:
                path.pregrant += 1
                if path.last is not None:
                    self._close(path, "handoff_capture_before_grant")
                return False
            if (
                type(source_observed_ns) is not int
                or not self._start <= source_observed_ns <= unit.received_ns <= now
                or source_observed_ns < unit.capture_ns
                or now - source_observed_ns > MAX_AGE_NS
                or now - self._earliest(unit) > MAX_AGE_NS
                or (path.source_at is not None and source_observed_ns < path.source_at)
            ):
                self._close(path, "handoff_source_or_unit_stale")
                return False
            if path.last is not None:
                previous_sequence, previous_pts, previous_capture = path.last
                max_gap = 120_000_000 if token.kind == "video" else 2 * FRAME_NS
                if (
                    unit.sequence != previous_sequence + 1
                    or not 0 < unit.codec_pts_ns - previous_pts <= max_gap
                    or not previous_capture < unit.capture_ns
                ):
                    self._close(path, "handoff_sequence_or_pts")
                    return False
            path.last = (unit.sequence, unit.codec_pts_ns, unit.capture_ns)
            path.source_at = source_observed_ns
            if path.waiting_idr:
                if not idr:
                    path.skipped += 1
                    return False
                path.waiting_idr = False
            if len(path.queue) >= path.max_items or path.bytes + len(unit.data) > path.max_bytes:
                self._close(path, "handoff_overflow")
                return False
            path.queue.append(unit)
            path.bytes += len(unit.data)
            path.offered += 1
            path.peak_items = max(path.peak_items, len(path.queue))
            path.peak_bytes = max(path.peak_bytes, path.bytes)
            return True

    def claim(self, token):
        with self._lock:
            path = self._path(token)
            now = self._now()
            if path is None or not path.queue or not self._fresh(path, now) or path.claim:
                return None
            path.claim = Claim(token, path.queue[0].sequence)
            return path.claim

    def commit_local(self, claim):
        admitted = self._admit(claim)
        return None if admitted is None else admitted[1]

    def _admit(self, claim):
        # Atomare Aufnahme in einen lokalen Consumer; kein nativer Aufruf
        # unter dem kurzen Queue-Schloss.
        if not isinstance(claim, Claim):
            return None
        with self._lock:
            path = self._path(claim.token)
            now = self._now()
            if (
                path is None
                or not self._fresh(path, now)
                or path.claim is not claim
                or not path.queue
            ):
                return None
            unit = path.queue.popleft()
            path.claim = None
            path.bytes -= len(unit.data)
            path.consumed += 1
            path.consumed_bytes += len(unit.data)
            return unit, LocalReceipt(
                unit.sequence,
                unit.capture_ns - self._start,
                unit.codec_pts_ns,
                len(unit.data),
                unit.clock_basis,
            )

    def dispatch_local(self, claim, submit):
        # Ausschließlich vertrauenswürdige lokale Decoder-Senke. Kein Netzwerk.
        # Ein bereits zugelassener nativer Aufruf kann nicht zurückgerufen werden.
        if not isinstance(claim, Claim):
            return None
        path = self._path(claim.token)
        if path is None:
            return None
        with path.dispatch_lock:
            admitted = self._admit(claim)
            if admitted is None:
                return None
            unit, receipt = admitted
            submit(unit, receipt)
            return receipt

    def dispatch_current(self, token, unit):
        # Nur der vertrauenswürdige Consumer innerhalb seines dispatch_lock.
        # Bei einer Kapazitätsnachprüfung die ursprüngliche Lease und Frische
        # erneut prüfen; keine Wiederbelebung und keine Verlängerung.
        with self._lock:
            path = self._path(token)
            now = self._now()
            return (
                path is not None
                and self._fresh(path, now)
                and path.last is not None
                and path.last[0] == unit.sequence
                and now - self._earliest(unit) <= MAX_AGE_NS
            )

    def finish_local(self, token, finish):
        # Auch EOS benötigt eine gültige Freigabe und einen leeren Übergabepfad.
        path = self._path(token)
        if path is None:
            return False
        with path.dispatch_lock:
            with self._lock:
                now = self._now()
                if now is None or path.closed or path.queue or path.claim:
                    return False
            finish()
            return True

    def revoke_path(self, token):
        path = self._path(token)
        if path is not None:
            # Zuerst neue Ausgaben sperren, danach laufenden Dispatch abwarten.
            with self._lock:
                self._close(path)
            with path.dispatch_lock:
                pass

    def revoke(self):
        with self._lock:
            for path in self._paths.values():
                self._close(path)
        for path in self._paths.values():
            with path.dispatch_lock:
                pass

    def report(self):
        with self._lock:
            self._now()
            return {
                kind: {
                    "offered": path.offered,
                    "consumed": path.consumed,
                    "consumed_bytes": path.consumed_bytes,
                    "queued": len(path.queue),
                    "queued_bytes": path.bytes,
                    "peak_items": path.peak_items,
                    "peak_bytes": path.peak_bytes,
                    "skipped_until_idr": path.skipped,
                    "pregrant_discarded": path.pregrant,
                    "closed": path.closed,
                    "fault": path.fault,
                }
                for kind, path in self._paths.items()
            }
