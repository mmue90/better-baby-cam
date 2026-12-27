"""I4.6 – ein Encoderpaar, je Empfänger eigene RTP-Sperren und Fristen."""

import ctypes as ct
import logging
import struct
from threading import Event, Thread
from time import monotonic, monotonic_ns

from babycam.core.control_status import snapshot
from babycam.core.session_lease import candidate, slots
from babycam.media.encoded_handoff import MAX_AGE_NS
from babycam.media.ipc_v5_bridge import ComponentBridge
from babycam.media.native import encoded
from babycam.media.native.bindings import expiry
from babycam.media.real_media_profile import (
    real_caps,
    sender_pipeline,
    sps_profile,
    validate_real_sdp,
)
from babycam.media.real_media_sources import pipeline_running_time
from babycam.media.track_watch import TrackWatch
from babycam.media.webrtc_lab import LabError, Peer

LOG = logging.getLogger(__name__)
KINDS = ("video", "audio")
PROFILE = "42c028"
ALPN = "babycam-event-lab/2"


def proof(owner, now, event=None):
    for path in slots():
        result = candidate(event, now, path, with_expiry=True, transport=event is None)
        if result and result[:2] == owner:
            return result[2]
    return 0.0


def current_proof(owner):
    # Transport und aktuelle Ereignisbindung aus derselben Dateiversion prüfen.
    for path in slots():
        result = candidate(None, monotonic, path, transport=True, snapshot=True)
        if result and result[:2] == owner:
            return result[2:]
    return 0.0, None


def configure(lib):
    u, ptr = ct.c_uint64, ct.c_void_p
    for name, result, *args in (
        ("new", ptr, ptr, u),
        ("close", None, ptr),
        ("close_snapshot", None, ptr, ct.POINTER(u)),
        ("free", None, ptr),
        ("stat", u, ptr, u),
        ("stop", None, ptr),
        ("enqueue", ct.c_int, ptr, ptr, ct.c_char_p, u, u, u, u, u, u),
        ("push", ct.c_int, ptr, ptr, ct.c_char_p, u, u, u, u, u, u),
    ):
        fn = getattr(lib, "bc_lane_" + name)
        fn.argtypes = args
        fn.restype = result


class Viewer:
    def __init__(self, lib, peer, number, owner):
        from babycam.media.native.audio import pointer

        self.lib = lib
        self.number = number
        self.owner = owner
        self.event = None
        self.sequence = self.confirmed = self.floor = 0
        self.until = self.heartbeat = 0.0
        self.lanes = {}
        self.sources = {}
        self.started = set()
        self.tokens = {}
        self.dead = False
        self.watches = {}
        self.floors = {}
        try:
            for index, kind in enumerate(KINDS):
                pad = peer.pipeline.get_by_name(kind + "_rtp").get_static_pad("src")
                if pad.get_peer() != peer.peer.get_static_pad(f"sink_{index}"):
                    raise RuntimeError("RTP-Verknüpfung")
                lane = lib.bc_lane_new(pointer(pad), index)
                if not lane:
                    raise RuntimeError("RTP-Sperre")
                self.lanes[kind] = lane
                self.sources[kind] = peer.pipeline.get_by_name(kind + "_encoded")
        except Exception:
            self.release()
            raise

    def close_path(self, *kinds):
        snapshots = {}
        for kind in kinds:
            if kind in self.started:
                counters = (ct.c_uint64 * 10)()
                self.lib.bc_lane_close_snapshot(self.lanes[kind], counters)
                snapshots[kind] = counters
            else:
                self.lib.bc_lane_close(self.lanes[kind])
            self.started.discard(kind)
            self.tokens.pop(kind, None)
        for kind, counters in snapshots.items():
            LOG.info(
                "i46 closed run=%s window=%s kind=%s counters=%s",
                self.number,
                self.sequence,
                kind,
                list(counters),
            )

    def release(self):
        for kind, lane in self.lanes.items():
            self.close_path(kind)
            self.lib.bc_lane_stop(lane)
            self.lib.bc_lane_free(lane)
        self.lanes.clear()

    def change(self, event, until):
        if event != self.event:
            self.close_path(*KINDS)
            self.watches = {}
            self.floors = {}
            self.event = event
            self.confirmed = 0
            if event:
                self.sequence += 1
            LOG.info(
                "i46 event run=%s window=%s mono_ns=%s",
                self.number,
                self.sequence if event else 0,
                monotonic_ns(),
            )
        self.until = until

    def permitted(self, now):
        return (
            not self.dead
            and self.event is not None
            and self.confirmed == self.sequence
            and now < min(self.until, self.heartbeat)
        )

    def acknowledge(self, number, now):
        if number > self.sequence or self.dead or now >= self.heartbeat:
            raise RuntimeError("Ungültige Transportbestätigung")
        self.heartbeat = now + 1.5
        if self.event and number == self.sequence and now < self.until:
            if not self.confirmed:
                self.floor = monotonic_ns()
            self.confirmed = number
        elif self.confirmed:
            raise RuntimeError("Veraltete Bestätigung")
        return self.sequence if self.event and now < self.until else 0

    def send(self, kind, token, unit, earliest, limit):
        from babycam.media.native.audio import pointer

        if earliest < max(self.floor, self.floors.get(kind, 0)):
            return
        if self.tokens.get(kind) != token:
            self.close_path(kind)
            self.tokens[kind] = token
        if kind == "video":
            if not unit.keyframe and kind not in self.started:
                return
            if unit.keyframe:
                LOG.info(
                    "i46 idr run=%d window=%d bytes=%d",
                    self.number,
                    self.sequence,
                    len(unit.data),
                )
            if unit.keyframe and sps_profile(unit) != PROFILE:
                self.close_path(kind)
                return
            if kind not in self.started:
                LOG.info(
                    "i46 verified_idr run=%s window=%s after_ms=%d",
                    self.number,
                    self.sequence,
                    (monotonic_ns() - self.floor) // 1_000_000,
                )
        pts = unit.capture_ns - self.origin
        end = min(limit, int(min(self.until, self.heartbeat) * 1e9))
        if pts <= 0 or not self.lib.bc_lane_enqueue(
            self.lanes[kind],
            pointer(self.sources[kind]),
            unit.data,
            len(unit.data),
            pts,
            unit.duration_ns,
            int(unit.keyframe),
            end,
            earliest + MAX_AGE_NS,
        ):
            self.close_path(kind)
            LOG.warning("i46 path_reset run=%s kind=%s", self.number, kind)
            return False
        if kind not in self.started:
            LOG.info(
                "i46 first_submit run=%s window=%s kind=%s capture_age_ms=%d",
                self.number,
                self.sequence,
                kind,
                (monotonic_ns() - earliest) // 1_000_000,
            )
        self.started.add(kind)


class StandbyBridge(ComponentBridge):
    async_encoder = True

    def __init__(self):
        super().__init__()
        self.viewers = set()
        self.blocked = {}
        self.request_idr = Event()
        self.wake = Event()
        self.stop = Event()
        self.worker = Thread(target=self.dispatch, name="i46-encoder", daemon=True)

    def start(self, output):
        self.output = output
        configure(output.native_audio.lib)
        output.ring_lib = encoded.bind(output.native_audio.lib)
        output.distribute = self.distribute
        self.worker.start()

    def update_owner(self, owner, until):
        self.stop.set()
        self.wake.set()
        with self._lock:
            for viewer in self.viewers:
                viewer.dead = True
                viewer.change(None, 0)
        if self.worker.ident is not None:
            self.worker.join(3)

    def _revoke(self, channel):
        for viewer in self.viewers:
            viewer.close_path(channel)
        super()._revoke(channel)

    def _permit_requests(self, now):
        return any(v.permitted(now) for v in self.viewers)

    def poll_owner(self):
        if not self.worker.is_alive():
            raise RuntimeError("Medienverteiler beendet")
        state = snapshot(local=True)
        event = state["_event_id"]
        with self._lock:
            for v in self.viewers:
                expires, bound = current_proof(v.owner)
                now = monotonic()
                reason = None
                if v.dead or not expires or expires <= now:
                    reason = "control"
                elif state["supervision"] != "MONITORING":
                    reason = "supervision"
                elif now >= v.heartbeat:
                    reason = "heartbeat"
                if reason:
                    v.dead = True
                elif not event:
                    reason = "event_end"
                elif bound != event:
                    reason = "event_mismatch"
                elif v.event and now >= v.until:
                    reason = "expired"
                elif v.event and event != v.event:
                    reason = "event_changed"
                if reason and v.event:
                    v.change(None, 0)
                    LOG.info("i46 revoke run=%s window=%s reason=%s", v.number, v.sequence, reason)
                if not v.dead and event and bound == event:
                    v.change(event, min(now + 0.35, expires))
            if any(self._granted.values()) and not self._permit_requests(monotonic()):
                self._revoke_all()

    def block_track(self, kind, token):
        with self._lock:
            if token != (self._epoch, self._granted[kind]):
                return
            self.blocked[kind] = token
            for viewer in self.viewers:
                viewer.close_path(kind)

    def resume_track(self, kind, token):
        with self._lock:
            now = monotonic()
            self._prune(now)
            if token != (self._epoch, self._granted[kind]) or not self._permit_requests(now):
                return None
            floor = monotonic_ns()
            self.blocked.pop(kind, None)
            for viewer in self.viewers:
                viewer.close_path(kind)
                viewer.floors[kind] = floor
            if kind == "video":
                self.request_idr.set()
            return floor

    def watch_tracks(self):
        with self._lock:
            now = monotonic_ns()
            self._prune(now / 1e9)
            for viewer in self.viewers:
                if not viewer.permitted(now / 1e9):
                    continue
                for kind, lane in viewer.lanes.items():
                    if self._granted[kind] is None:
                        viewer.watches.pop(kind, None)
                        continue
                    field = 1 if kind == "video" else 0
                    counter = viewer.lib.bc_lane_stat(lane, field)
                    watch = viewer.watches.get(kind)
                    if watch is None:
                        viewer.watches[kind] = TrackWatch(kind, now, counter)
                        continue
                    action, age = watch.observe(now, counter)
                    if not action:
                        continue
                    LOG.log(
                        logging.INFO if action == "recovered" else logging.WARNING,
                        "i4611 watch run=%s window=%s kind=%s state=%s age_ms=%s revision=%s",
                        viewer.number,
                        viewer.sequence,
                        kind,
                        action,
                        age,
                        watch.revision,
                    )
                    if action == "retry":
                        viewer.close_path(kind)
                        viewer.floors[kind] = now
                        if kind == "video":
                            self.request_idr.set()

    def distribute(self, kind, token, unit, earliest, session_end):
        # Aufruf unter der Ausgabesperre. Nur begrenzte Übergabe, nie auf Gst warten.
        with self._lock:
            now = monotonic()
            self._prune(now)
            if token != (self._epoch, self._granted[kind]) or self.blocked.get(kind) == token:
                return
            limit = min(session_end, expiry(self._status, kind, self._expires))
            for viewer in self.viewers:
                if viewer.permitted(now):
                    try:
                        sent = viewer.send(kind, token, unit, earliest, limit)
                        if sent is False and kind == "video":
                            self.request_idr.set()
                    except Exception as exc:
                        viewer.close_path(kind)
                        LOG.warning("i46 path=%s fault=%s", kind, type(exc).__name__)

    def dispatch(self):
        session = None
        try:
            while not self.stop.is_set():
                self.wake.wait(0.020 if session else 0.025)
                self.wake.clear()
                if self.stop.is_set():
                    break
                with self._lock:
                    wanted = self._permit_requests(monotonic())
                if not wanted:
                    if session:
                        self.output.end(session)
                        session = None
                    continue
                if not session:
                    with self._lock:
                        self.blocked.clear()
                    session = self.output.begin()
                    check_at = sample_at = 0
                    renew = monotonic() + 1
                if monotonic() >= renew:
                    if not self.output.renew(session):
                        self.output.end(session)
                        session = None
                        continue
                    renew = monotonic() + 1
                at = monotonic()
                if at >= check_at:
                    self.watch_tracks()
                    for kind in KINDS:
                        self.output.supervise(session, kind, at >= sample_at)
                    if at >= sample_at:
                        sample_at = at + 2
                    check_at = at + 0.02
        finally:
            if session:
                self.output.end(session)


class RouteWatch:
    """Prüfung außerhalb der ACK-Schleife. Ein veralteter Nachweis sperrt den Pfad."""

    def __init__(self, check):
        self.check = check
        self.stop = Event()
        self.valid_until = 0.0

    def refresh(self):
        started = monotonic()
        try:
            self.check()
        except Exception:
            self.valid_until = 0.0
            LOG.warning("i46 route_failed")
            return False
        self.valid_until = started + 1
        return True

    def run(self):
        while not self.stop.wait(0.5):
            if not self.refresh():
                break

    def verify(self):
        if monotonic() >= self.valid_until:
            raise LabError("STANDBY_ROUTE_EXPIRED")


def read_ack(channel, tick):
    # Nach READY ausschließlich feste Binärrahmen, keine unbeschränkten Puffer.
    end = monotonic() + 1.5
    while len(channel.pending) < 4:
        tick()
        if monotonic() >= end:
            raise TimeoutError
        channel.conn.settimeout(0.1)
        try:
            data = channel.conn.recv(4 - len(channel.pending))
        except TimeoutError:
            continue
        if not data:
            raise EOFError
        channel.pending.extend(data)
    if len(channel.pending) != 4:
        raise LabError("STANDBY_PIPELINED_ACK")
    value = int.from_bytes(channel.pending, "big")
    channel.pending.clear()
    return value


def prepare_sender(peer):
    caps = real_caps(PROFILE)
    caps["video"] += ",packetization-mode=(string)1,profile-level-id=(string)" + PROFILE
    for index, kind in enumerate(KINDS):
        pad = peer.peer.get_static_pad(f"sink_{index}")
        transceiver = pad.get_property("transceiver")
        transceiver.set_property("codec-preferences", peer.gst.Caps.from_string(caps[kind]))
        if transceiver.find_property("do-nack"):
            transceiver.set_property("do-nack", False)


def negotiate(host, channel, owner, number, ip, route, local_sdp):
    bridge = host.bridge
    start = monotonic()
    if not current_proof(owner)[0]:
        raise LabError("STANDBY_NO_CONTROL")
    lib = host.output.native_audio.lib
    peer = Peer(True, sender_pipeline=sender_pipeline(PROFILE))
    viewer = None
    watch = RouteWatch(route)
    sequence = 0
    phase_start = start

    def phase(name):
        LOG.info("i46 run=%d stage=%s ms=%d", number, name, (monotonic() - start) * 1000)

    def tick():
        if host.stop.is_set() or not current_proof(owner)[0] or (viewer and viewer.dead):
            raise LabError("STANDBY_CONTROL_LOST")
        if sequence:
            watch.verify()
        peer.tick()

    try:
        viewer = Viewer(lib, peer, number, owner)
        peer.bind_local_ice(host.bind)
        prepare_sender(peer)
        phase("authenticated")
        peer.start()
        description = peer.local("offer", prepared=True, phase=phase)
        offer = local_sdp(description, host.bind, "sendonly")
        validate_real_sdp(offer, PROFILE)
        tick()
        phase("offer")
        channel.send("offer", offer)
        answer = local_sdp(channel.receive("answer", 30, tick), ip, "recvonly")
        validate_real_sdp(answer, PROFILE)
        phase("answer")
        peer.remote("answer", answer)
        ice_ready = False

        def connected():
            nonlocal ice_ready
            tick()
            state = peer.peer.get_property("ice-connection-state")
            if not ice_ready and state.value_nick in ("connected", "completed"):
                ice_ready = True
                phase("ice")
            return peer.connected()

        peer.wait(connected, 15, "REAL_NOT_CONNECTED")
        phase("connected")
        channel.receive("ready60", 8, tick)
        tick()
        if not peer.connected():
            raise LabError("STANDBY_DISCONNECTED")
        viewer.origin = monotonic_ns() - pipeline_running_time(peer)
        watch.refresh()
        watch.verify()
        Thread(target=watch.run, name="i46-route", daemon=True).start()
        viewer.heartbeat = monotonic() + 1.5
        with bridge._lock:
            bridge.viewers.add(viewer)
        phase("ready")
        next_log = 0
        while not host.stop.is_set():
            sequence += 1
            phase_start = monotonic()
            ack = read_ack(channel, tick)
            received = monotonic()
            tick()
            if not peer.connected():
                raise LabError("STANDBY_DISCONNECTED")
            checked = monotonic()
            if not bridge._lock.acquire(timeout=0.15):
                raise LabError("STANDBY_LOCK_TIMEOUT")
            try:
                now = monotonic()
                watch.verify()
                previous = viewer.confirmed
                window = viewer.acknowledge(ack, monotonic())
                if viewer.confirmed and not previous:
                    bridge.request_idr.set()
                    bridge.wake.set()
                    LOG.info("i46 grant run=%s window=%s mono_ns=%s", number, window, viewer.floor)
                mask = 0
                for index, kind in enumerate(KINDS):
                    until = lib.bc_lane_stat(viewer.lanes[kind], 11)
                    if kind in viewer.started and until > monotonic_ns():
                        mask |= 1 << index
            finally:
                bridge._lock.release()
            sending = monotonic()
            channel.conn.settimeout(0.5)
            channel.conn.sendall(struct.pack("!IIB", number, window, mask))
            done = monotonic()
            LOG.info(
                "i46 reply run=%d seq=%d ack=%d window=%d paths=%d wait_ms=%.2f "
                "check_ms=%.2f lock_ms=%.2f send_ms=%.2f total_ms=%.2f",
                number,
                sequence,
                ack,
                window,
                mask,
                (received - phase_start) * 1000,
                (checked - received) * 1000,
                (now - checked) * 1000,
                (done - sending) * 1000,
                (done - received) * 1000,
            )
            if now >= next_log:
                for kind, lane in viewer.lanes.items():
                    counters = [lib.bc_lane_stat(lane, i) for i in range(10)]
                    LOG.info(
                        "i46 run=%s window=%s kind=%s counters=%s",
                        number,
                        window,
                        kind,
                        counters,
                    )
                next_log = now + 5
    except Exception as exc:
        LOG.warning(
            "i46 signal_end run=%d seq=%d elapsed_ms=%.2f cause=%s",
            number,
            sequence,
            (monotonic() - phase_start) * 1000,
            type(exc).__name__,
        )
        raise
    finally:
        watch.stop.set()
        if viewer is not None:
            with bridge._lock:
                bridge.viewers.discard(viewer)
                viewer.change(None, 0)
            viewer.release()
        try:
            peer.close()
        except Exception:
            host.failed = True
            raise
