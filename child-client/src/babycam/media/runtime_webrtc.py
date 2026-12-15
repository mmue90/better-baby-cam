"""D10c-Runtime: vorhandene Encoder-AUs in die echte WebRTC-Pipeline einspeisen."""

from collections import OrderedDict
from threading import Lock
from time import monotonic_ns

from babycam.media.real_backpressure import MAX_RETRY_AGE_NS, WAIT_NS
from babycam.media.real_media_profile import sps_profile
from babycam.media.real_media_sources import pipeline_running_time
from babycam.media.runtime_encoded import LIMITS
from babycam.media.webrtc_lab import LabError

# Nur Metadaten; selbst bei blockiertem RTP-Pfad keine unbegrenzte Historie.
LEDGER_LIMIT = 128


class RtpAuthorization:
    """Bindet jede native RTP-PTS an Sitzung, IPC-Generation und Aufnahmezeit."""

    def __init__(self, output, *, clock=monotonic_ns, expected_tokens=None):
        self.output = output
        self.clock = clock
        self.expected_tokens = None if expected_tokens is None else dict(expected_tokens)
        self.session = None
        self.lock = Lock()
        self.entries = {kind: OrderedDict() for kind in LIMITS}
        self.first_rejection = dict.fromkeys(LIMITS)
        self.rejection_token = dict.fromkeys(LIMITS)
        self.sampled_pts = dict.fromkeys(LIMITS)
        self.latency = {
            kind: {"first_rtp_samples": 0, "capture_to_rtp_max_ns": 0, "submit_to_rtp_max_ns": 0}
            for kind in LIMITS
        }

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
            entries[pts] = (token, earliest, self.clock())
            if len(entries) > LEDGER_LIMIT:
                entries.popitem(last=False)

    def allowed(self, kind, pts_group):
        # Aufruf vom RTP-Pad; keine Gst-Operation und keine Nutzdaten.
        with self.lock:
            session = self.session
            entries = self.entries[kind]
            points = set(pts_group)
            records = [entries.get(pts) for pts in points]
            last_sample = self.sampled_pts[kind]
        if session is None or any(record is None for record in records):
            raise LabError("RUNTIME_RTP_UNKNOWN_PTS")
        if self.expected_tokens is not None and any(
            token != self.expected_tokens[kind] for token, _, _ in records
        ):
            raise LabError("RUNTIME_RTP_GRANT_CHANGED")
        if self.output.current_group(session, kind, [(token, age) for token, age, _ in records]):
            # Genau die erste zugelassene RTP-Gruppe je neuer PTS messen; weitere
            # Fragmente derselben AU benötigen keinen zusätzlichen Diagnose-Lock.
            newest = max(points)
            if last_sample is None or newest > last_sample:
                fresh = [
                    record
                    for pts, record in zip(points, records, strict=True)
                    if last_sample is None or pts > last_sample
                ]
                now = self.clock()
                with self.lock:
                    self.sampled_pts[kind] = newest
                    metrics = self.latency[kind]
                    metrics["first_rtp_samples"] += len(fresh)
                    metrics["capture_to_rtp_max_ns"] = max(
                        metrics["capture_to_rtp_max_ns"], max(now - age for _, age, _ in fresh)
                    )
                    metrics["submit_to_rtp_max_ns"] = max(
                        metrics["submit_to_rtp_max_ns"], max(now - sent for _, _, sent in fresh)
                    )
            return True
        # Ein nicht mehr frischer Buffer darf keine abhängigen Frames hinterlassen.
        # Bei normalem Generationswiderruf ist producer_session bereits gesperrt.
        # Diagnose je zuletzt abgewiesener Generation; keine Medien oder absoluten PTS.
        now = self.clock()
        token, earliest, _ = min(records, key=lambda record: record[1])
        with self.lock:
            if self.rejection_token[kind] != token:
                self.rejection_token[kind] = token
                self.first_rejection[kind] = {
                    "age_ns": now - earliest,
                    "group_size": len(pts_group),
                }
        for token, _, _ in records:
            self.output.fail(session, kind, *token, "runtime_rtp_discard")
        return False

    def report(self):
        with self.lock:
            return self.first_rejection.copy()

    def latency_report(self):
        with self.lock:
            return {kind: metrics.copy() for kind, metrics in self.latency.items()}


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
        # Genau eine bereits entnommene AU pro Pfad während Kapazitätsretry.
        self.pending = dict.fromkeys(LIMITS)
        self.wait_started = dict.fromkeys(LIMITS)
        self.sources = {}
        self.metrics = {
            kind: {
                "appsrc_peak_items": 0,
                "appsrc_peak_bytes": 0,
                "capacity_waits": 0,
                "capacity_wait_max_ns": 0,
                "capture_to_push_max_ns": 0,
                "push_max_ns": 0,
                "last_capacity_failure": None,
            }
            for kind in LIMITS
        }
        self.last_pump_ns = None
        self.pump_gap_max_ns = 0

    def activate(self):
        if self.session is not None or not self.peer.connected():
            raise LabError("RUNTIME_WEBRTC_NOT_READY")
        # Eine gemeinsame Zeitachse auch bei späteren Encoder-Neustarts.
        for kind in LIMITS:
            src = self.peer.pipeline.get_by_name(kind + "_encoded")
            if src is None:
                raise LabError("RUNTIME_APPSRC_MISSING")
            self.sources[kind] = src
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
        src = self.sources[kind]
        earliest = unit.clock_low_ns if unit.clock_low_ns is not None else unit.capture_ns
        items = src.get_property("current-level-buffers")
        size = src.get_property("current-level-bytes")
        now = monotonic_ns()
        metrics = self.metrics[kind]
        metrics["appsrc_peak_items"] = max(metrics["appsrc_peak_items"], items)
        metrics["appsrc_peak_bytes"] = max(metrics["appsrc_peak_bytes"], size)
        max_items, max_bytes = LIMITS[kind]
        full = items >= max_items or size + len(unit.data) > max_bytes
        started = self.wait_started[kind]
        if full and started is None:
            started = self.wait_started[kind] = now
            metrics["capacity_waits"] += 1
        if started is not None:
            waited = now - started
            metrics["capacity_wait_max_ns"] = max(metrics["capacity_wait_max_ns"], waited)
            deadline = min(started + WAIT_NS[kind], earliest + MAX_RETRY_AGE_NS)
            if len(unit.data) > max_bytes or now >= deadline:
                metrics["last_capacity_failure"] = {
                    "items": items,
                    "bytes": size,
                    "incoming_bytes": len(unit.data),
                    "age_ns": now - earliest,
                    "waited_ns": waited,
                }
                self._discard(kind, token, "runtime_appsrc_full")
                return
            if full:
                # Kein sleep und kein Warten auf die andere Medienart.
                return False
        if not self._active(kind, token, unit):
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
        before = monotonic_ns()
        if src.emit("push-buffer", buffer) != gst.FlowReturn.OK:
            raise LabError("RUNTIME_APPSRC_PUSH")
        metrics["push_max_ns"] = max(metrics["push_max_ns"], monotonic_ns() - before)
        metrics["capture_to_push_max_ns"] = max(
            metrics["capture_to_push_max_ns"], before - earliest
        )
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
            now = monotonic_ns()
            if self.last_pump_ns is not None:
                self.pump_gap_max_ns = max(self.pump_gap_max_ns, now - self.last_pump_ns)
            self.last_pump_ns = now
            # Pro Pump höchstens vier AUs pro Track; blockierte Tracks erst beim
            # nächsten Pump prüfen. Die andere Medienart bleibt bedienbar.
            blocked = set()
            for _ in range(4):
                progress = False
                for kind in LIMITS:
                    if kind in blocked:
                        continue
                    if self.pending[kind] is None:
                        self.pending[kind] = self.output.take(self.session, kind)
                    item = self.pending[kind]
                    if item is None:
                        continue
                    if self._push(kind, *item) is False:
                        blocked.add(kind)
                        continue
                    self.pending[kind] = self.wait_started[kind] = None
                    progress = True
                if not progress:
                    break
        except BaseException:
            self.close()
            raise

    def close(self):
        # Erst das letzte RTP-Gate schließen, dann die lokale Ausgabe widerrufen.
        self.gate.clear()
        self.pending = dict.fromkeys(LIMITS)
        self.wait_started = dict.fromkeys(LIMITS)
        if self.session is not None:
            self.output.end(self.session)

    def report(self):
        return {
            "submitted": self.counts.copy(),
            "generations": self.generations.copy(),
            "transport": self.metrics,
            "pump_gap_max_ns": self.pump_gap_max_ns,
            "rtp_first_rejection": self.authorization.report(),
            "rtp_latency": self.authorization.latency_report(),
            "rtp": self.gate.report(),
            "output": self.output.report(),
        }
