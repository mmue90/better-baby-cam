"""Begrenzte kodierte Übergabe aus IPC-v5-Encoderzyklen, ohne Netzwerkzugriff."""

import logging
from collections import deque
from dataclasses import dataclass, field
from threading import Condition, Lock
from time import monotonic_ns

from babycam.media.d10b_clock import sample_clocks
from babycam.media.encoded_handoff import (
    AUDIO_CLOCK,
    MAX_AGE_NS,
    VIDEO_CLOCK,
    EncodedUnit,
    LocalEncodedHandoff,
)
from babycam.media.gst_opus import FRAME_NS
from babycam.media.native.encoded import EncodedRing
from babycam.media.real_media_profile import opus_packet_samples
from babycam.media.runtime_transport_profile import span, timed_lock

LOG = logging.getLogger(__name__)
LIMITS = {"video": (4, 4 * 1024**2), "audio": (8, 32 * 1024)}
LEASE_NS = 5_000_000_000


@dataclass
class _Path:
    token: tuple | None = None
    queue: deque = field(default_factory=deque, repr=False)
    size: int = 0
    last: tuple[int, int, int] | None = None
    waiting_idr: bool = True
    fault: str | None = None
    faults: int = 0
    last_fault: str | None = None
    accepted: int = 0
    consumed: int = 0
    floor: int = 0
    fault_at: int = 0
    revision: int = 0
    offered: int = 0
    first_fault: str | None = None


def video_unit(frame, sequence):
    if type(frame.sensor_timestamp_ns) is not int:
        raise ValueError("runtime_sensor_timestamp_missing")
    clock = sample_clocks()
    low, high = clock.map_sensor(frame.sensor_timestamp_ns)
    return EncodedUnit(
        sequence,
        frame.timestamp_us * 1000,
        40_000_000,
        (low + high) // 2,
        clock.after_ns,
        VIDEO_CLOCK,
        frame.data,
        frame.keyframe,
        low,
        high,
        frame.sensor_timestamp_ns,
    )


def audio_unit(packet, sequence, first_capture_ns, observed_ns):
    opus_packet_samples(packet.data)
    if packet.info.size != len(packet.data) or type(first_capture_ns) is not int:
        raise ValueError("runtime_audio_packet_invalid")
    return EncodedUnit(
        sequence,
        packet.info.pts,
        FRAME_NS,
        first_capture_ns + sequence * FRAME_NS,
        observed_ns,
        AUDIO_CLOCK,
        packet.data,
    )


class RuntimeEncodedOutput:
    """Nur lokale Besitzer. begin/renew sind keine Peer-Authentifizierung.

    Der spätere Transport muss zuvor die Gegenstelle authentifizieren und
    unmittelbar vor RTP-Ausgabe erneut Freigabe und Generation prüfen.
    Der native Ring arbeitet unter dem Queue-Schloss. Keine wartende Senke dort.
    """

    def __init__(self, bridge, *, clock=monotonic_ns):
        self.bridge = bridge
        self.native_gate = None
        self.ring_lib = None
        self.distribute = None
        self.clock = clock
        self.lock = Lock()
        self.available = {kind: Condition(self.lock) for kind in LIMITS}
        self.session = None
        self.closed = False
        self.retired = dict.fromkeys(LIMITS)
        self.started = self.expires = None
        self.paths = {kind: _Path() for kind in LIMITS}

    def begin(self):
        with self.lock:
            if self.closed or self._live(self.clock()):
                raise RuntimeError("runtime_session_unavailable")
            self.session = object()
            self.started = self.clock()
            self.expires = self.started + LEASE_NS
            self.paths = {kind: _Path() for kind in LIMITS}
            return self.session

    def _live(self, now):
        if self.session is None:
            return False
        if not self.started <= now < self.expires:
            self._end()
            return False
        return True

    def session_active(self, session):
        with self.lock:
            return session is not None and session is self.session and self._live(self.clock())

    def renew(self, session):
        with self.lock:
            now = self.clock()
            if session is not self.session or not self._live(now):
                return False
            if self.native_gate is not None:
                if not self.native_gate.lib.bc_renew(now + LEASE_NS):
                    return False
            self.expires = now + LEASE_NS
            return True

    def _end(self):
        if self.native_gate is not None:
            self.native_gate.lib.bc_close()
        self.session = None
        for kind, path in self.paths.items():
            if self.distribute is not None and path.token is not None:
                self.bridge.block_track(kind, path.token)
            if isinstance(path.queue, EncodedRing):
                LOG.info(
                    "i4611 end kind=%s faults=%d first=%s last=%s stats=%s",
                    kind,
                    path.faults,
                    path.first_fault,
                    path.last_fault,
                    path.queue.stats(),
                )
            path.queue.clear()
            path.size = 0
            path.last = None
        self._wake_locked()

    def _wake_locked(self):
        for condition in self.available.values():
            condition.notify_all()

    def wake_waiters(self):
        # Stop-Event muss der Aufrufer vor diesem Weckruf setzen.
        with self.lock:
            self._wake_locked()

    def end(self, session):
        with self.lock:
            if session is self.session:
                self._end()

    def close(self):
        with self.lock:
            self.closed = True
            self._end()

    def retire(self, kind, epoch, generation):
        # Auch vor dem nächsten IPC-Poll darf ein beendeter Worker nicht liefern.
        token = (epoch, tuple(generation))
        with self.lock:
            previous = self.retired[kind]
            if previous is None or token > previous:
                self.retired[kind] = token
            path = self.paths[kind]
            if path.token == token:
                if self.distribute is not None:
                    self.bridge.block_track(kind, token)
                if self.native_gate is not None:
                    self.native_gate.lib.bc_close()
                path.queue.clear()
                path.size = 0
                path.last = None

    def _path(self, kind, now):
        path = self.paths[kind]
        if not self._live(now):
            return None
        with span("bridge_authorization"):
            epoch, grant, _ = self.bridge.authorization(kind)
        token = None if grant is None else (epoch, tuple(grant))
        if token != path.token:
            # Neue Generation: alte AUs/Pakete und Fehler sind nicht übertragbar.
            if isinstance(path.queue, EncodedRing):
                LOG.info("i4611 retired kind=%s stats=%s", kind, path.queue.stats())
            path = self.paths[kind] = _Path(
                queue=EncodedRing(self.ring_lib, kind) if self.ring_lib else deque(),
                token=token,
                accepted=path.accepted,
                consumed=path.consumed,
                faults=path.faults,
                last_fault=path.last_fault,
                first_fault=path.first_fault,
            )
        retired = self.retired[kind]
        if token is None or (retired is not None and token <= retired):
            return None
        if self.ring_lib:
            oldest = path.queue.oldest() if path.queue else None
        else:
            oldest = self._earliest(path.queue[0]) if path.queue else None
        if oldest is not None and now - oldest > MAX_AGE_NS:
            self._fail(path, "runtime_queue_stale")
        return path

    @staticmethod
    def _earliest(unit):
        return unit.capture_ns if unit.clock_low_ns is None else unit.clock_low_ns

    def _fail(self, path, reason, kind=None):
        if self.native_gate is not None:
            if reason == "runtime_appsrc_full" and kind is not None:
                self.native_gate.capacity_close(kind)
            else:
                self.native_gate.lib.bc_close()
        if path.fault is None:
            path.fault = path.last_fault = reason
            path.faults += 1
            if self.ring_lib:
                path.fault_at = self.clock()
                path.first_fault = path.first_fault or reason
                track = "video" if path is self.paths["video"] else "audio"
                self.bridge.block_track(track, path.token)
                LOG.warning(
                    "i4611 fault kind=%s reason=%s revision=%d previous=%s stats=%s",
                    track,
                    reason,
                    path.revision,
                    path.last,
                    path.queue.stats(),
                )
        path.queue.clear()
        path.size = 0
        path.last = None

    def producer_session(self, kind, epoch, generation):
        with self.lock:
            path = self._path(kind, self.clock())
            if path is None or path.fault or path.token != (epoch, tuple(generation)):
                return None
            return self.session

    def fail(self, session, kind, epoch, generation, reason):
        with self.lock:
            if session is not self.session:
                return
            path = self._path(kind, self.clock())
            if path is not None and path.token == (epoch, tuple(generation)):
                self._fail(path, reason, kind)

    def publish_video(self, epoch, generation, frame, sequence):
        session = self.producer_session("video", epoch, generation)
        if session is None:
            return False
        try:
            unit = video_unit(frame, sequence)
        except (ValueError, RuntimeError, TypeError):
            self.fail(session, "video", epoch, generation, "runtime_video_timing")
            return False
        return self.offer(session, "video", epoch, generation, unit)

    def publish_audio(
        self, session, epoch, generation, packet, sequence, first_capture_ns, observed_ns
    ):
        if session is None:
            return False
        try:
            unit = audio_unit(packet, sequence, first_capture_ns, observed_ns)
        except (ValueError, RuntimeError, TypeError):
            self.fail(session, "audio", epoch, generation, "runtime_audio_timing")
            return False
        return self.offer(session, "audio", epoch, generation, unit)

    def offer(self, session, kind, epoch, generation, unit):
        token = (epoch, tuple(generation))
        # Die bereits in D10b getestete Strukturprüfung wiederverwenden.
        try:
            idr = LocalEncodedHandoff._validate(unit, kind)
        except (ValueError, RuntimeError):
            self.fail(session, kind, epoch, generation, "runtime_unit_invalid")
            return False
        with self.lock:
            if session is not self.session:
                return False
            now = self.clock()
            path = self._path(kind, now)
            if path is None or path.token != token or path.fault:
                return False
            earliest = self._earliest(unit)
            if self.ring_lib:
                path.offered += 1
                empty = not path.queue
                reason = path.queue.offer(unit, earliest, now, max(path.floor, self.started), idr)
                if reason:
                    if reason not in ("before_floor", "waiting_idr"):
                        LOG.warning(
                            "i4611 rejected kind=%s seq=%d pts=%d capture=%d age_ns=%d",
                            kind,
                            unit.sequence,
                            unit.codec_pts_ns,
                            unit.capture_ns,
                            now - earliest,
                        )
                        self._fail(path, reason)
                    return False
                path.last = (unit.sequence, unit.codec_pts_ns, unit.capture_ns)
                path.accepted += 1
                if self.distribute is not None:
                    # Der C-Worker übernimmt die Bytes vor Rückkehr in einen eigenen Puffer.
                    ready = path.queue.take(self.clock())
                    if ready is None:
                        self._fail(path, "runtime_queue_stale")
                        return False
                    self.distribute(kind, token, ready, self._earliest(ready), self.expires)
                    path.consumed += 1
                elif empty:
                    self.available[kind].notify()
                return True
            if earliest < self.started:
                # Bereits vor Sitzungsbeginn erfasste Medien nie übernehmen.
                return False
            if not earliest <= unit.capture_ns <= unit.received_ns <= now:
                self._fail(path, "runtime_clock_invalid")
                return False
            if now - earliest > MAX_AGE_NS:
                self._fail(path, "runtime_unit_stale")
                return False
            previous = path.last
            if previous is not None and (
                unit.sequence != previous[0] + 1
                or not 0
                < unit.codec_pts_ns - previous[1]
                <= (120_000_000 if kind == "video" else 2 * FRAME_NS)
                or unit.capture_ns <= previous[2]
            ):
                self._fail(path, "runtime_sequence_invalid")
                return False
            if kind == "video" and path.waiting_idr:
                if not idr:
                    return False
                path.waiting_idr = False
            max_items, max_bytes = LIMITS[kind]
            if len(path.queue) >= max_items or path.size + len(unit.data) > max_bytes:
                self._fail(path, "runtime_queue_overflow")
                return False
            was_empty = not path.queue
            if was_empty and self.native_gate is not None:
                self.native_gate.queue(kind, earliest)
            path.queue.append(unit)
            path.size += len(unit.data)
            # Nur die Sequenzmetadaten werden benötigt; die AU bleibt begrenzt.
            path.last = (unit.sequence, unit.codec_pts_ns, unit.capture_ns)
            path.accepted += 1
            if was_empty:
                self.available[kind].notify()
            return True

    def wait_for_data(self, session, kind, stop, *, timeout):
        """Nur Weckhinweis; take/current prüfen weiterhin sämtliche Freigaben.

        Queue-Prädikat und Benachrichtigung unter demselben Schloss verhindern
        verlorene Weckrufe zwischen leerem take und Beginn des Wartens.
        """
        if session is None:
            return False

        def ready():
            return stop.is_set() or session is not self.session or bool(self.paths[kind].queue)

        with self.available[kind]:
            self.available[kind].wait_for(ready, timeout=timeout)
            return not stop.is_set() and session is self.session and bool(self.paths[kind].queue)

    def take(self, session, kind):
        with self.lock:
            if session is not self.session:
                return None
            path = self._path(kind, self.clock())
            if path is None or path.fault or not path.queue:
                return None
            if self.ring_lib:
                unit = path.queue.take(self.clock())
                if unit is None:
                    self._fail(path, "runtime_queue_stale")
                    return None
                path.consumed += 1
                return path.token, unit
            unit = path.queue.popleft()
            if self.native_gate is not None:
                self.native_gate.queue(kind, self._earliest(path.queue[0]) if path.queue else 0)
            path.size -= len(unit.data)
            path.consumed += 1
            return path.token, unit

    def current(self, session, kind, token, unit):
        return self.current_capture(session, kind, token, self._earliest(unit))

    def current_capture(self, session, kind, token, earliest):
        return self.current_group(session, kind, ((token, earliest),))

    def current_group(self, session, kind, records):
        # Eine RTP-BufferList unter derselben Freigabe und Uhrprobe prüfen.
        # Keine AU-Referenzen oder Gst-Aufrufe unter dem Schloss.
        with timed_lock(self.lock, "encoded_current_group_lock"):
            now = self.clock()
            reason = "allowed"
            if session is None or session is not self.session or not records:
                reason = "session_or_empty"
            else:
                path = self._path(kind, now)
                if path is None:
                    reason = "lease_or_grant"
                elif path.fault:
                    reason = path.fault
                else:
                    for token, earliest in records:
                        if path.token != token:
                            reason = "token"
                        elif not max(self.started, path.floor) <= earliest <= now:
                            reason = "timestamp"
                        elif now - earliest > MAX_AGE_NS:
                            reason = "stale"
                        if reason != "allowed":
                            break
            if self.native_gate is not None and self.native_gate.shadow:
                origin = min((age for _, age in records), default=None)
                self.native_gate.samples.group = (now, origin, reason)
            return reason == "allowed"

    def supervise(self, session, kind, sample):
        # Sperrreihenfolge wie bei offer: Ausgabe vor Bridge. Niemals umkehren.
        with self.lock:
            now = self.clock()
            if session is not self.session:
                return
            path = self._path(kind, now)
            if path is None:
                return
            if sample:
                LOG.info(
                    "i4611 track kind=%s revision=%d offered=%d first=%s last=%s stats=%s",
                    kind,
                    path.revision,
                    path.offered,
                    path.first_fault,
                    path.last_fault,
                    path.queue.stats(),
                )
            if not path.fault:
                return
            delay = 250_000_000 if kind == "audio" else 500_000_000
            if now - path.fault_at < delay:
                return
            floor = self.bridge.resume_track(kind, path.token)
            if not floor:
                return
            path.queue.clear()
            path.floor = floor
            path.revision += 1
            path.fault = None
            LOG.info(
                "i4611 restart kind=%s revision=%d reason=%s delay_ms=%d",
                kind,
                path.revision,
                path.last_fault,
                (floor - path.fault_at) // 1_000_000,
            )

    def report(self):
        with self.lock:
            for kind in LIMITS:
                self._path(kind, self.clock())
            return {
                kind: {
                    "accepted": path.accepted,
                    "consumed": path.consumed,
                    "queued": len(path.queue),
                    "fault": path.fault,
                    "faults": path.faults,
                    "last_fault": path.last_fault,
                }
                for kind, path in self.paths.items()
            }
