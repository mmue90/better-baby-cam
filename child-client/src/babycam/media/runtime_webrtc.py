"""D10c-Runtime: vorhandene Encoder-AUs in die echte WebRTC-Pipeline einspeisen."""

from collections import OrderedDict
from threading import Lock
from time import monotonic_ns, sleep

from babycam.media.real_backpressure import CapacityError, wait_capacity
from babycam.media.real_media_profile import sps_profile
from babycam.media.real_media_sources import pipeline_running_time
from babycam.media.runtime_encoded import LIMITS
from babycam.media.webrtc_lab import LabError

# Nur Metadaten; selbst bei blockiertem RTP-Pfad keine unbegrenzte Historie.
LEDGER_LIMIT = 128


class RtpAuthorization:
    """Bindet jede native RTP-PTS an Sitzung, IPC-Generation und Aufnahmezeit."""

    def __init__(self, output):
        self.output = output
        self.session = None
        self.lock = Lock()
        self.entries = {kind: OrderedDict() for kind in LIMITS}

    def bind(self, session):
        with self.lock:
            if self.session is not None or session is None:
                raise LabError("RUNTIME_RTP_BIND")
            self.session = session

    def register(self, kind, pts, token, earliest):
        with self.lock:
            entries = self.entries[kind]
            if self.session is None or (entries and pts <= next(reversed(entries))):
                raise LabError("RUNTIME_RTP_PTS")
            entries[pts] = (token, earliest)
            if len(entries) > LEDGER_LIMIT:
                entries.popitem(last=False)

    def allowed(self, kind, pts_group):
        # Aufruf vom RTP-Pad; keine Gst-Operation und keine Nutzdaten.
        with self.lock:
            session = self.session
            records = [self.entries[kind].get(pts) for pts in set(pts_group)]
        if session is None or any(record is None for record in records):
            raise LabError("RUNTIME_RTP_UNKNOWN_PTS")
        if self.output.current_group(session, kind, records):
            return True
        # Ein nicht mehr frischer Buffer darf keine abhängigen Frames hinterlassen.
        # Bei normalem Generationswiderruf ist producer_session bereits gesperrt.
        for token, _ in records:
            self.output.fail(session, kind, *token, "runtime_rtp_discard")
        return False


class RuntimeWebRtcOutput:
    """Ein Besitzerthread, keine Hardware, kein Signaling und kein eigener READY-Nachweis.

    activate() erst durch vertrauenswürdigen Sitzungsbesitzer nach erfolgreicher
    Authentifizierung/READY bzw. im expliziten isolierten Loopback-Labor.
    """

    def __init__(self, output, peer, gate, authorization, profile):
        self.output = output
        self.peer = peer
        self.gate = gate
        self.authorization = authorization
        self.profile = profile
        self.session = None
        self.origin_ns = None
        self.floor_ns = None
        self.last = dict.fromkeys(LIMITS)
        self.counts = dict.fromkeys(LIMITS, 0)
        self.generations = dict.fromkeys(LIMITS, 0)

    def activate(self):
        if self.session is not None or not self.peer.connected():
            raise LabError("RUNTIME_WEBRTC_NOT_READY")
        # Eine gemeinsame Zeitachse auch bei späteren Encoder-Neustarts.
        self.origin_ns = monotonic_ns()
        self.floor_ns = pipeline_running_time(self.peer)
        self.session = self.output.begin()
        try:
            self.authorization.bind(self.session)
            self.gate.open(self.floor_ns)
        except BaseException:
            self.close()
            raise

    def renew(self):
        if (
            self.session is None
            or not self.gate.is_set()
            or not self.peer.connected()
            or not self.output.renew(self.session)
        ):
            self.close()
            raise LabError("RUNTIME_WEBRTC_LEASE")

    def _active(self, kind, token, unit):
        return self.gate.is_set() and self.output.current(self.session, kind, token, unit)

    def _discard(self, kind, token, reason):
        self.output.fail(self.session, kind, *token, reason)

    def _push(self, kind, token, unit):
        if not self._active(kind, token, unit):
            self._discard(kind, token, "runtime_appsrc_stale")
            return
        previous = self.last[kind]
        if kind == "video" and (previous is None or previous[0] != token or unit.keyframe):
            try:
                valid = unit.keyframe and sps_profile(unit) == self.profile
            except (ValueError, RuntimeError):
                valid = False
            if not valid:
                self._discard(kind, token, "runtime_video_profile_changed")
                return
        pts = self.floor_ns + unit.capture_ns - self.origin_ns
        if not self.floor_ns <= pts < 2**63 or (previous and pts <= previous[1]):
            self._discard(kind, token, "runtime_appsrc_pts")
            return
        src = self.peer.pipeline.get_by_name(kind + "_encoded")
        earliest = unit.clock_low_ns if unit.clock_low_ns is not None else unit.capture_ns

        def sample():
            return (
                src.get_property("current-level-buffers"),
                src.get_property("current-level-bytes"),
            )

        try:
            capacity = wait_capacity(
                kind,
                len(unit.data),
                LIMITS[kind],
                earliest,
                sample,
                lambda: self._active(kind, token, unit),
                sleep,
            )
        except CapacityError:
            self._discard(kind, token, "runtime_appsrc_full")
            return
        if capacity is None or not self._active(kind, token, unit):
            self._discard(kind, token, "runtime_appsrc_stale")
            return
        gst = self.peer.gst
        buffer = gst.Buffer.new_allocate(None, len(unit.data), None)
        if buffer.fill(0, unit.data) != len(unit.data):
            raise LabError("RUNTIME_APPSRC_COPY")
        buffer.pts = buffer.dts = pts
        buffer.duration = unit.duration_ns
        if kind == "video" and not unit.keyframe:
            buffer.set_flags(gst.BufferFlags.DELTA_UNIT)
        if not self._active(kind, token, unit):
            self._discard(kind, token, "runtime_appsrc_stale")
            return
        # Registrierung vor push-buffer, da die RTP-Probe asynchron laufen kann.
        self.authorization.register(kind, pts, token, earliest)
        if src.emit("push-buffer", buffer) != gst.FlowReturn.OK:
            raise LabError("RUNTIME_APPSRC_PUSH")
        self.last[kind] = (token, pts)
        self.counts[kind] += 1
        if previous is None or previous[0] != token:
            self.generations[kind] += 1

    def pump(self):
        try:
            self.peer.tick()
            self.gate.check()
            if not self.gate.is_set() or not self.peer.connected():
                raise LabError("RUNTIME_WEBRTC_DISCONNECTED")
            # Abwechselnd beide Pfade bedienen, begrenzte Arbeit pro Pump.
            for _ in range(4):
                for kind in LIMITS:
                    item = self.output.take(self.session, kind)
                    if item is not None:
                        self._push(kind, *item)
        except BaseException:
            self.close()
            raise

    def close(self):
        # Erst das letzte RTP-Gate schließen, dann die lokale Ausgabe widerrufen.
        self.gate.clear()
        if self.session is not None:
            self.output.end(self.session)

    def report(self):
        return {
            "submitted": self.counts.copy(),
            "generations": self.generations.copy(),
            "rtp": self.gate.report(),
            "output": self.output.report(),
        }
