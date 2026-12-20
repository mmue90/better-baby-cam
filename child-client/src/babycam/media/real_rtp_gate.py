"""D10c: RTP-Vorlauf verwerfen, Zeitgrenze für neue Livequellen erzwingen."""

from threading import Lock

from babycam.media.lab_affinity import bind_worker
from babycam.media.rtp_fragment_trace import install_fragment_sink
from babycam.media.runtime_transport_profile import span, timed_lock
from babycam.media.webrtc_lab import LabError

PAYLOAD = {"video": 96, "audio": 97}
MAX_GROUP = 4096
PRIME_PTS_NS = 0


class RealRtpGate:
    """Einmaliger Gate vor webrtcbin; keine Freigabe durch den CAPS-Vorlauf."""

    def __init__(self, *, live_check=None):
        self.fragments = None
        self._live_check = live_check
        self._live_discarded = dict.fromkeys(PAYLOAD, 0)
        self._lock = Lock()
        self._closed = False
        self._fault = None
        self._floor = None
        self._primed = dict.fromkeys(PAYLOAD, False)
        self._discarded = dict.fromkeys(PAYLOAD, 0)
        self._admitted = dict.fromkeys(PAYLOAD, 0)

    def _fail_locked(self, code):
        self._fault = self._fault or code
        self._closed = True

    def fail(self):
        with self._lock:
            self._fail_locked("REAL_RTP_GATE_CALLBACK")

    def check(self):
        with self._lock:
            if self._fault:
                raise LabError(self._fault)

    def primed(self):
        self.check()
        with self._lock:
            return not self._closed and all(self._primed.values())

    def open(self, floor_ns):
        with self._lock:
            if (
                self._closed
                or self._floor is not None
                or not all(self._primed.values())
                or type(floor_ns) is not int
                or not PRIME_PTS_NS < floor_ns < 2**63
            ):
                raise LabError("REAL_RTP_GATE_OPEN")
            self._floor = floor_ns
        if self.fragments is not None:
            self.fragments.mark("gate_open")

    def is_set(self):
        with self._lock:
            return not self._closed and self._floor is not None

    def clear(self):
        # Widerruf ist endgültig; bereits zugelassene native Daten nicht rückholbar.
        with self._lock:
            self._closed = True
        if self.fragments is not None:
            self.fragments.revoke()

    def admit(self, kind, packets):
        # Ein Buffer-List-Ereignis vollständig prüfen, bevor es freigegeben wird.
        # Nur PTS und die ersten 12 RTP-Headerbytes, keine Payload behalten.
        with timed_lock(self._lock, "gate_lock"):
            if self._closed:
                return False
            if kind not in PAYLOAD or not 1 <= len(packets) <= MAX_GROUP:
                self._fail_locked("REAL_RTP_GATE_GROUP")
                return False
            for pts, header in packets:
                if (
                    type(pts) is not int
                    or not 0 <= pts < 2**63
                    or type(header) is not bytes
                    or len(header) != 12
                    or header[0] >> 6 != 2
                    or header[1] & 127 != PAYLOAD[kind]
                ):
                    self._fail_locked("REAL_RTP_GATE_METADATA")
                    return False
            if self._floor is None:
                if any(pts != PRIME_PTS_NS for pts, _ in packets):
                    self._fail_locked("REAL_RTP_GATE_PRIME_PTS")
                    return False
                self._discarded[kind] += len(packets)
                # H.264-Marker kennzeichnet das Ende der einen Vorlauf-AU.
                if kind == "audio" or any(header[1] & 128 for _, header in packets):
                    self._primed[kind] = True
                return False
            if any(pts < self._floor for pts, _ in packets):
                # Auch nach READY niemals Vorlauf- oder gemischte alte Listen zulassen.
                self._fail_locked("REAL_RTP_GATE_OLD_PTS")
                return False
            # Optionaler Runtime-Vertrag: alle PTS der Liste vor Ausgabe prüfen.
            if self._live_check is not None and not self._live_check(
                kind, tuple(pts for pts, _ in packets)
            ):
                self._live_discarded[kind] += len(packets)
                return False
            self._admitted[kind] += 1
            return True

    def report(self):
        with self._lock:
            return {
                "prime_packets_discarded": dict(self._discarded),
                "prime_complete": dict(self._primed),
                "admitted_buffer_events": dict(self._admitted),
                "live_packets_discarded": dict(self._live_discarded),
                "fault": self._fault,
                "closed": self._closed,
            }


def install_rtp_gate(peer, gate, probes, *, profile=None):
    # Source-Pad-Datenproben laufen vor den Proben des nachfolgenden Sink-Pads.
    # Der interne WebRTC-Verbindungsaufbau darf die Vorlauf-Verwerfung nicht
    # blockieren. CAPS-/Segment-Events bleiben von dieser Probe unberührt.
    gst = peer.gst
    for index, kind in enumerate(PAYLOAD):
        element = peer.pipeline.get_by_name(kind + "_rtp")
        pad = element.get_static_pad("src") if element is not None else None
        sink = peer.peer.get_static_pad(f"sink_{index}")
        if pad is None or sink is None or pad.get_peer() != sink:
            raise LabError("REAL_RTP_GATE_LINK")

        if hasattr(gate, "attach"):
            native_id = gate.attach(pad, kind)
            if not native_id:
                raise LabError("RUNTIME_NATIVE_PROBE")
            probes.append((pad, native_id))
            if not gate.shadow:
                if kind == "video" and gate.fragments is not None:
                    install_fragment_sink(peer, gate, sink, probes, gate.fragments)
                continue

        def guard(_pad, info, media=kind):
            try:
                bind_worker(media + "-rtp")
                if info.type & gst.PadProbeType.BUFFER_LIST:
                    buffers = info.get_buffer_list()
                    if not 1 <= buffers.length() <= MAX_GROUP:
                        raise LabError("REAL_RTP_GATE_GROUP")
                    packets = []
                    for i in range(buffers.length()):
                        buffer = buffers.get(i)
                        packets.append((int(buffer.pts), buffer.extract_dup(0, 12)))
                else:
                    buffer = info.get_buffer()
                    packets = [(int(buffer.pts), buffer.extract_dup(0, 12))]
                if profile is not None:
                    profile.mark(media, "rtp_entry", [pts for pts, _ in packets])
                trace = gate.fragments if media == "video" else None
                if trace is not None:
                    trace.observe("gate_entry", packets)
                with span("gate_admit"):
                    admitted = gate.admit(media, packets)
                if trace is not None:
                    trace.observe("gate_admit" if admitted else "gate_drop", packets)
                if admitted:
                    if gate.fragments is not None:
                        gate.fragments.mark("first_" + media + "_rtp")
                    if profile is not None:
                        profile.mark(media, "rtp_admit", [pts for pts, _ in packets])
                    return gst.PadProbeReturn.OK
            except Exception:
                gate.fail()
            return gst.PadProbeReturn.DROP

        def measured_guard(_pad, info, media=kind, original=guard):
            try:
                with profile.callback(media):
                    return original(_pad, info)
            except Exception:
                gate.fail()
                return gst.PadProbeReturn.DROP

        callback = guard if profile is None else measured_guard
        probe_id = pad.add_probe(gst.PadProbeType.BUFFER | gst.PadProbeType.BUFFER_LIST, callback)
        if not probe_id:
            raise LabError("REAL_RTP_GATE")
        probes.append((pad, probe_id))
        if kind == "video" and gate.fragments is not None:
            install_fragment_sink(peer, gate, sink, probes, gate.fragments)


def prime_diagnostics(peer, gate):
    # Nur skalare Zustandsdaten; keine Caps-Strings (SPS/PPS), SDP oder Medien.
    report = gate.report()
    paths = {}
    for index, kind in enumerate(PAYLOAD):
        src = peer.pipeline.get_by_name(kind + "_encoded")
        upstream = peer.pipeline.get_by_name(kind + "_rtp").get_static_pad("src")
        downstream = peer.peer.get_static_pad(f"sink_{index}")
        paths[kind] = {
            "appsrc_items": int(src.get_property("current-level-buffers")),
            "appsrc_bytes": int(src.get_property("current-level-bytes")),
            "rtp_src_caps": upstream.get_current_caps() is not None,
            "webrtc_sink_caps": downstream.get_current_caps() is not None,
            "rtp_src_blocking": bool(upstream.is_blocking()),
            "webrtc_sink_blocking": bool(downstream.is_blocking()),
        }
    report["paths"] = paths
    return report
