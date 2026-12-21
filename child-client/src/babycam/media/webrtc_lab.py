"""D10a: ausschließlich synthetischer WebRTC-Labortest mit vertrauenswürdigem Signaling."""

import argparse
import ctypes
import faulthandler
import json
import os
import re
import select
import subprocess
import sys
import threading
import time

MAX_MESSAGE = 65536
NEGOTIATION_TIMEOUT = 30
MAX_SECONDS = 60
CONTROL_MESSAGES = (
    "stop",
    "done",
    "ready",
    "ready15",
    "ready60",
    "ready600",
    "ready3600",
    "alive",
)
SENDER_PIPELINE = (
    "webrtcbin name=peer bundle-policy=max-bundle "
    "videotestsrc is-live=true pattern=ball ! "
    "video/x-raw,format=I420,width=320,height=240,framerate=25/1 ! "
    # Live-Quellen vom möglicherweise blockierenden Verbindungsaufbau entkoppeln.
    # Nur Rohframes verwerfen, niemals beliebige kodierte H.264-NALs.
    "queue name=video_live_queue max-size-buffers=2 max-size-bytes=0 "
    "max-size-time=0 leaky=downstream ! "
    "openh264enc bitrate=500000 gop-size=25 ! video/x-h264,profile=constrained-baseline ! "
    "h264parse ! rtph264pay pt=96 config-interval=-1 ! "
    "application/x-rtp,media=video,encoding-name=H264,payload=96,clock-rate=90000 ! peer. "
    "audiotestsrc is-live=true wave=sine freq=440 volume=0.1 ! "
    "audio/x-raw,format=S16LE,rate=48000,channels=1 ! "
    "queue name=audio_live_queue max-size-buffers=4 max-size-bytes=0 "
    "max-size-time=0 leaky=downstream ! "
    "opusenc bitrate=32000 frame-size=20 ! rtpopuspay pt=97 ! "
    "application/x-rtp,media=audio,encoding-name=OPUS,payload=97,clock-rate=48000 ! peer."
)
RECEIVER_CHAINS = {
    "video": (
        "queue max-size-buffers=8 max-size-bytes=0 max-size-time=0 ! "
        "rtph264depay ! h264parse ! openh264dec ! "
        "video/x-raw,width=320,height=240 ! fakesink name=sink "
        "sync=false async=false signal-handoffs=true"
    ),
    "audio": (
        "queue max-size-buffers=16 max-size-bytes=0 max-size-time=0 ! "
        "rtpopusdepay ! opusdec ! audio/x-raw,format=S16LE,rate=48000,channels=1 ! "
        "fakesink name=sink sync=false async=false signal-handoffs=true"
    ),
}


class LabError(RuntimeError):
    """Kontrollierter Fehler ohne SDP, ICE-Geheimnisse oder Medieninhalte."""


def unique_pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise LabError("Doppelter Signaling-Schlüssel")
        result[key] = value
    return result


def validate_sdp(sdp):
    # Zusätzlich zur nativen SDP-/DTLS-Prüfung nur das enge Laborprofil zulassen.
    if not isinstance(sdp, str) or not 1 <= len(sdp) <= MAX_MESSAGE:
        raise LabError("Ungültige SDP-Größe")
    lines = sdp.splitlines()
    media = [line.split() for line in lines if line.startswith("m=")]
    if (
        len(media) != 2
        or {line[0] for line in media} != {"m=video", "m=audio"}
        or any(len(line) < 4 or line[2] != "UDP/TLS/RTP/SAVPF" for line in media)
    ):
        raise LabError("Nur zwei verschlüsselte RTP-Medien erlaubt")
    fingerprints = [line for line in lines if line.startswith("a=fingerprint:")]
    if not fingerprints or any(
        not re.fullmatch(r"a=fingerprint:sha-256 (?:[0-9A-Fa-f]{2}:){31}[0-9A-Fa-f]{2}", line)
        for line in fingerprints
    ):
        raise LabError("SHA-256-DTLS-Fingerprint fehlt oder ungültig")
    candidates = [line.split() for line in lines if line.startswith("a=candidate:")]
    if not candidates or any(len(line) < 8 or line[6:8] != ["typ", "host"] for line in candidates):
        raise LabError("Nur direkte ICE-Hostkandidaten erlaubt")
    if any(line.startswith(("a=crypto:", "a=key-mgmt:")) for line in lines):
        raise LabError("Unerwartete SDP-Schlüsselaushandlung")


def encode_message(kind, sdp=None):
    if kind in ("offer", "answer"):
        validate_sdp(sdp)
        message = {"type": kind, "sdp": sdp}
    elif kind in CONTROL_MESSAGES and sdp is None:
        message = {"type": kind}
    else:
        raise LabError("Ungültige Signaling-Nachricht")
    raw = json.dumps(message, ensure_ascii=True, separators=(",", ":")).encode() + b"\n"
    if len(raw) > MAX_MESSAGE:
        raise LabError("Signaling-Nachricht zu groß")
    return raw


def decode_message(raw, expected):
    if len(raw) > MAX_MESSAGE:
        raise LabError("Signaling-Nachricht zu groß")
    try:
        msg = json.loads(raw, object_pairs_hook=unique_pairs)
    except (ValueError, UnicodeError) as exc:
        raise LabError("Ungültiges Signaling-JSON") from exc
    # D10c v2: nur explizit erlaubte Kontrolltypen, keine generische SDP-Auswahl.
    if not isinstance(msg, dict):
        raise LabError("Unerwartete Signaling-Nachricht")
    if expected == ("alive", "stop"):
        kind = msg.get("type")
        if kind not in expected or msg.keys() != {"type"}:
            raise LabError("Unerwartete Signaling-Felder")
        encode_message(kind)
        return kind
    if msg.get("type") != expected:
        raise LabError("Unerwartete Signaling-Nachricht")
    sdp = msg.get("sdp")
    if msg.keys() != ({"type", "sdp"} if expected in ("offer", "answer") else {"type"}):
        raise LabError("Unerwartete Signaling-Felder")
    encode_message(expected, sdp)
    return sdp


class Channel:
    def __init__(self, reader, writer):
        self.reader = reader
        self.writer = writer
        self.pending = bytearray()

    def send(self, kind, sdp=None):
        self.writer.write(encode_message(kind, sdp))
        self.writer.flush()

    def receive(self, expected, timeout, tick=lambda: None):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            tick()
            index = self.pending.find(b"\n")
            if index >= 0:
                raw = bytes(self.pending[:index])
                del self.pending[: index + 1]
                return decode_message(raw, expected)
            if len(self.pending) >= MAX_MESSAGE:
                raise LabError("Signaling-Zeile zu groß")
            if select.select([self.reader], [], [], 0.05)[0]:
                data = os.read(self.reader.fileno(), min(4096, MAX_MESSAGE - len(self.pending)))
                if not data:
                    raise LabError("Signaling-Verbindung beendet")
                self.pending.extend(data)
        raise LabError("Signaling-Zeitlimit")


def load_gst(sender, *, rtp_only=False):
    import gi

    gi.require_version("Gst", "1.0")
    gi.require_version("GstWebRTC", "1.0")
    gi.require_version("GstSdp", "1.0")
    from gi.repository import GLib, Gst, GstSdp, GstWebRTC

    Gst.init(None)
    common = ("webrtcbin", "nicesrc", "nicesink", "dtlssrtpenc", "dtlssrtpdec", "h264parse")
    factories = (
        (
            "videotestsrc",
            "audiotestsrc",
            "openh264enc",
            "opusenc",
            "rtph264pay",
            "rtpopuspay",
            "queue",
        )
        if sender
        else ("fakesink",)
        if rtp_only
        else ("openh264dec", "opusdec", "rtph264depay", "rtpopusdepay", "fakesink", "queue")
    )
    for name in common + factories:
        if Gst.ElementFactory.find(name) is None:
            raise LabError("Fehlendes GStreamer-Element: " + name)
    return Gst, GstWebRTC, GstSdp, GLib


def classify_rtp_caps(gst, caps):
    # Caps direkt vergleichen: Gst.StructureWrapper unterscheidet sich je GI-Version.
    if caps is None or not caps.is_fixed():
        raise LabError("RTP-Caps fehlen oder sind nicht fixiert")
    matches = [
        media
        for media, codec in (("video", "H264"), ("audio", "OPUS"))
        if caps.is_subset(
            gst.Caps.from_string(
                f"application/x-rtp,media=(string){media},encoding-name=(string){codec}"
            )
        )
    ]
    if len(matches) != 1:
        raise LabError("Unerwartete RTP-Caps: erwartet H264 oder OPUS")
    return matches[0]


def normalize_default_ice_reference(gst, webrtc):
    """Floating Reference des internen Standard-ICE-Agenten sicher übernehmen.

    GStreamer-Upstream fbd5edbd6d63f4a3069d7f232214554c5493d0b4:
    webrtcbin vor dem Fix besitzt noch eine Floating Reference. Ein Python-
    Wrapper kann diese übernehmen und damit webrtcbin seine Referenz nehmen.
    Nur am frischen webrtcbin in NULL vor dem ersten GI-Zugriff auf ice-agent.
    """
    if sys.platform != "linux" or sys.implementation.name != "cpython":
        raise LabError("ICE-Ownership: nicht unterstützte native Plattform")
    if not isinstance(webrtc, gst.Element):
        raise LabError("ICE-Ownership: kein GStreamer-Element")
    factory = webrtc.get_factory()
    _, state, pending = webrtc.get_state(0)
    if (
        factory is None
        or factory.get_name() != "webrtcbin"
        or state != gst.State.NULL
        or pending not in (gst.State.VOID_PENDING, gst.State.NULL)
    ):
        raise LabError("ICE-Ownership: frischer webrtcbin in NULL erforderlich")

    # Nur die öffentliche GObject-C-API benutzen. Das Capsule enthält den
    # lebenden nativen webrtcbin-Zeiger; keine Adressarithmetik/Struct-Layouts.
    # g_object_get dupliziert eine Referenz ohne einen GI-Wrapper für ICE.
    # g_object_take_ref wandelt eine Floating Reference ohne zusätzliche Ref
    # um; bei bereits normaler Referenz ist der Aufruf wirkungslos.
    try:
        gobject = ctypes.CDLL("libgobject-2.0.so.0")
        capsule_pointer = ctypes.pythonapi.PyCapsule_GetPointer
        capsule_pointer.argtypes = (ctypes.py_object, ctypes.c_char_p)
        capsule_pointer.restype = ctypes.c_void_p
        native = capsule_pointer(webrtc.__gpointer__, None)
        get = gobject.g_object_get
        # Feste Argumente der variadischen Funktion explizit deklarieren
        # (insbesondere für AArch64); alle weiteren Argumente sind Zeiger.
        get.argtypes = (ctypes.c_void_p, ctypes.c_char_p)
        get.restype = None
        is_floating = gobject.g_object_is_floating
        is_floating.argtypes = (ctypes.c_void_p,)
        is_floating.restype = ctypes.c_int
        take_ref = gobject.g_object_take_ref
        take_ref.argtypes = (ctypes.c_void_p,)
        take_ref.restype = ctypes.c_void_p
        unref = gobject.g_object_unref
        unref.argtypes = (ctypes.c_void_p,)
        unref.restype = None
    except (AttributeError, OSError, TypeError, ValueError) as exc:
        raise LabError("ICE-Ownership: native Schnittstelle nicht verfügbar") from exc
    if not native:
        raise LabError("ICE-Ownership: ungültiges Capsule")

    agent = ctypes.c_void_p()
    get(native, b"ice-agent", ctypes.byref(agent), ctypes.c_void_p())
    if not agent.value:
        raise LabError("ICE-Ownership: interner Agent fehlt")
    try:
        was_floating = bool(is_floating(agent))
        if was_floating:
            take_ref(agent)
        if is_floating(agent):
            raise LabError("ICE-Ownership: Übernahme nicht bestätigt")
        return was_floating
    finally:
        # Ausschließlich die durch g_object_get zusätzlich erworbene
        # Referenz freigeben. Die webrtcbin-Referenz bleibt erhalten.
        unref(agent)


class Peer:
    def __init__(self, sender, *, sender_pipeline=None, rtp_only=False):
        self.gst, self.rtc, self.sdp, self.glib = load_gst(sender, rtp_only=rtp_only)
        self.rtp_only = rtp_only
        if sender:
            self.pipeline = self.gst.parse_launch(sender_pipeline or SENDER_PIPELINE)
            self.peer = self.pipeline.get_by_name("peer")
        else:
            self.pipeline = self.gst.Pipeline.new("receiver")
            self.peer = self.gst.ElementFactory.make("webrtcbin", "peer")
            self.peer.set_property("bundle-policy", self.rtc.WebRTCBundlePolicy.MAX_BUNDLE)
            self.pipeline.add(self.peer)
        self.bus = self.pipeline.get_bus()
        self.lock = threading.Lock()
        self.counts = {"video": 0, "audio": 0}
        self.linked = set()
        self.callback_error = None
        self.branches = {}
        if not sender:
            chains = (
                dict.fromkeys(
                    RECEIVER_CHAINS,
                    "fakesink name=sink sync=false async=false signal-handoffs=false "
                    "enable-last-sample=false",
                )
                if rtp_only
                else RECEIVER_CHAINS
            )
            for media, chain in chains.items():
                branch = self.gst.parse_bin_from_description(chain, True)
                sink = branch.get_by_name("sink")
                if rtp_only:
                    if sink.find_property("stats") is None:
                        raise LabError("RUNTIME_RECEIVER_STATS_UNAVAILABLE")
                else:
                    sink.connect("handoff", self.handoff, media)
                self.pipeline.add(branch)
                self.branches[media] = branch
            self.peer.connect("pad-added", self.pad_added)
        else:
            for index in range(2):
                pad = self.peer.get_static_pad(f"sink_{index}")
                if pad is None:
                    raise LabError("RTP-Eingang fehlt")
                transceiver = pad.get_property("transceiver")
                transceiver.set_property(
                    "direction", self.rtc.WebRTCRTPTransceiverDirection.SENDONLY
                )

    def configure_rtp_receiver(self, preferences):
        # Vor dem Remote-Offer; ohne implizite Transceiver oder ANY-Codec-Caps.
        if not self.rtp_only or len(preferences) != 2:
            raise LabError("RUNTIME_RECEIVER_CAPS_MODE")
        direction = self.rtc.WebRTCRTPTransceiverDirection.RECVONLY
        for preference in preferences:
            caps = self.gst.Caps.from_string(preference)
            if caps is None or not caps.is_fixed():
                raise LabError("RUNTIME_RECEIVER_CAPS_INVALID")
            transceiver = self.peer.emit("add-transceiver", direction, caps)
            if transceiver is None:
                raise LabError("RUNTIME_RECEIVER_TRANSCEIVER")
            transceiver.set_property("codec-preferences", caps)

    def bind_local_ice(self, address):
        normalized = normalize_default_ice_reference(self.gst, self.peer)
        # Erst nach der Korrektur darf PyGObject den Agenten umhüllen.
        ice = self.peer.get_property("ice-agent")
        if ice is None:
            raise LabError("ICE-Agent fehlt")
        ice.set_property("ice-tcp", False)
        if ice.get_property("ice-tcp") or not ice.emit("add-local-ip-address", address):
            raise LabError("ICE-Adressbindung nicht bestätigt")
        return normalized

    def rtp_counts(self):
        # Nur RTP-only-Labor, im Besitzerthread vor Pipeline-NULL lesen.
        # Keine Python-Callback-Ausführung pro empfangenem Paket erforderlich.
        if not self.rtp_only or len(self.branches) != 2:
            raise LabError("RUNTIME_RECEIVER_STATS_MODE")
        counts = {}
        for media, branch in self.branches.items():
            stats = branch.get_by_name("sink").get_property("stats")
            if stats is None or not stats.has_field("rendered") or not stats.has_field("dropped"):
                raise LabError("RUNTIME_RECEIVER_STATS_UNAVAILABLE")
            rendered, dropped = stats.get_value("rendered"), stats.get_value("dropped")
            if type(rendered) is not int or rendered < self.counts[media]:
                raise LabError("RUNTIME_RECEIVER_STATS_REGRESSION")
            if type(dropped) is not int or dropped != 0:
                raise LabError("RUNTIME_RECEIVER_SINK_DROP")
            counts[media] = rendered
        self.counts.update(counts)
        return counts

    def handoff(self, sink, buffer, pad, media):
        with self.lock:
            count = 1 if self.rtp_only or media == "video" else buffer.get_size() // 2
            self.counts[media] += count

    def pad_added(self, element, pad):
        stage = "direction"
        try:
            if pad.get_direction() != self.gst.PadDirection.SRC:
                return
            stage = "current_caps"
            caps = pad.get_current_caps()
            origin = "current"
            if caps is None:
                stage = "query_caps"
                caps = pad.query_caps(None)
                origin = "query"
            stage = "classify_" + origin
            media = classify_rtp_caps(self.gst, caps)
            stage = "link_" + media
            with self.lock:
                if media in self.linked:
                    raise LabError("Doppelter RTP-Track")
                sink = self.branches[media].get_static_pad("sink")
                if sink is None:
                    raise LabError("RTP-Zielpad fehlt")
                result = pad.link(sink)
                if result != self.gst.PadLinkReturn.OK:
                    raise LabError(f"RTP-Verknüpfung fehlgeschlagen (Code {int(result)})")
                self.linked.add(media)
            print(f"D10a receiver: RTP {media} linked caps={origin}", file=sys.stderr, flush=True)
        except Exception as exc:
            # Nur eigene Fehlermeldungen, Stufen und Exception-Typen protokollieren.
            reason = str(exc) if isinstance(exc, LabError) else type(exc).__name__
            with self.lock:
                if self.callback_error is None:
                    self.callback_error = f"{stage}: {reason}"

    def tick(self):
        context = self.glib.MainContext.default()
        for _ in range(16):
            if not context.pending():
                break
            context.iteration(False)
        for _ in range(64):
            msg = self.bus.pop()
            if msg is None:
                break
            if msg.type in (self.gst.MessageType.ERROR, self.gst.MessageType.EOS):
                failure = LabError("GStreamer-Busfehler oder EOS")
                eos = msg.type == self.gst.MessageType.EOS
                failure.bus_code = "GST_EOS" if eos else "GST_ERROR"
                if failure.bus_code == "GST_ERROR":
                    try:
                        error, _ = msg.parse_error()
                        domain = str(error.domain)
                        if domain in {
                            "gst-stream-error-quark",
                            "gst-resource-error-quark",
                            "gst-core-error-quark",
                            "gst-library-error-quark",
                        }:
                            failure.bus_code = f"{domain}_{int(error.code)}"
                    except Exception:
                        pass
                raise failure
        with self.lock:
            callback_error = self.callback_error
        if callback_error:
            raise LabError("RTP-Empfangspfad fehlgeschlagen: " + callback_error)
        state = self.peer.get_property("connection-state")
        if state in (
            self.rtc.WebRTCPeerConnectionState.FAILED,
            self.rtc.WebRTCPeerConnectionState.CLOSED,
        ):
            raise LabError("WebRTC-Verbindung fehlgeschlagen")

    def wait(self, predicate, timeout, reason):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.tick()
            if predicate():
                return
            time.sleep(0.01)
        raise LabError(reason)

    def promise(self, signal, *args, key=None):
        done = threading.Event()
        promise = self.gst.Promise.new_with_change_func(lambda *_: done.set(), None, None)
        self.peer.emit(signal, *args, promise)
        try:
            self.wait(done.is_set, 8, "GStreamer-Promise-Zeitlimit")
        except LabError:
            promise.interrupt()
            raise
        if promise.wait() != self.gst.PromiseResult.REPLIED:
            raise LabError("GStreamer-Promise nicht bestätigt")
        reply = promise.get_reply()
        if reply is not None and reply.has_field("error"):
            raise LabError("GStreamer-SDP-Operation fehlgeschlagen")
        if key is not None:
            if reply is None or not reply.has_field(key):
                raise LabError("SDP-Antwort fehlt")
            # Der Promise besitzt die Antwort; SDP vor dessen Freigabe tief kopieren.
            return reply.get_value(key).copy()
        return None

    def start(self):
        if self.pipeline.set_state(self.gst.State.PLAYING) == self.gst.StateChangeReturn.FAILURE:
            raise LabError("Pipeline konnte nicht gestartet werden")

    def remote(self, kind, text):
        validate_sdp(text)
        result, msg = self.sdp.SDPMessage.new_from_text(text)
        if result != self.sdp.SDPResult.OK:
            raise LabError("Native SDP-Prüfung fehlgeschlagen")
        kind = self.rtc.WebRTCSDPType.OFFER if kind == "offer" else self.rtc.WebRTCSDPType.ANSWER
        self.promise("set-remote-description", self.rtc.WebRTCSessionDescription.new(kind, msg))

    def local(self, kind, *, prepared=False, phase=None):
        if kind == "offer" and not prepared:
            self.wait(
                lambda: all(
                    self.peer.get_static_pad(f"sink_{i}").get_current_caps() is not None
                    for i in range(2)
                ),
                8,
                "RTP-Caps vor Offer fehlen",
            )
        desc = self.promise("create-" + kind, None, key=kind)
        if phase:
            phase("offer_created")
        self.promise("set-local-description", desc)
        self.wait(
            lambda: (
                self.peer.get_property("ice-gathering-state")
                == self.rtc.WebRTCICEGatheringState.COMPLETE
            ),
            10,
            "ICE-Gathering-Zeitlimit",
        )
        if phase:
            phase("gathered")
        local = self.peer.get_property("local-description")
        if local is None:
            raise LabError("Lokale SDP fehlt")
        text = local.sdp.as_text()
        validate_sdp(text)
        return text

    def connected(self):
        return (
            self.peer.get_property("connection-state")
            == self.rtc.WebRTCPeerConnectionState.CONNECTED
        )

    def close(self):
        if self.pipeline.set_state(self.gst.State.NULL) == self.gst.StateChangeReturn.FAILURE:
            raise LabError("Pipeline-Cleanup fehlgeschlagen")
        result, state, _ = self.pipeline.get_state(2 * self.gst.SECOND)
        if result != self.gst.StateChangeReturn.SUCCESS or state != self.gst.State.NULL:
            raise LabError("Pipeline-Cleanup nicht bestätigt")


def sender_main(channel):
    print("D10a sender: pipeline", file=sys.stderr, flush=True)
    peer = Peer(True)
    try:
        print(f"D10a sender: {peer.gst.version_string()}", file=sys.stderr, flush=True)
        print("D10a sender: start", file=sys.stderr, flush=True)
        peer.start()
        print("D10a sender: offer", file=sys.stderr, flush=True)
        channel.send("offer", peer.local("offer"))
        print("D10a sender: answer", file=sys.stderr, flush=True)
        peer.remote("answer", channel.receive("answer", NEGOTIATION_TIMEOUT, peer.tick))
        peer.wait(peer.connected, 15, "Sender nicht CONNECTED")

        def check_connected():
            peer.tick()
            if not peer.connected():
                raise LabError("Sender-Verbindung unterbrochen")

        channel.receive("stop", MAX_SECONDS + 25, check_connected)
    finally:
        peer.close()
    channel.send("done")


def ssh_command(host):
    # Kein Shell-Input aus der Adresse; nur ein expliziter SSH-Host, ohne Optionen.
    if not re.fullmatch(r"(?:[A-Za-z0-9_.-]+@)?[A-Za-z0-9][A-Za-z0-9_.-]*", host):
        raise LabError("SSH-Host ungültig")
    return [
        "ssh",
        "-T",
        "-o",
        "BatchMode=yes",
        "-o",
        "StrictHostKeyChecking=yes",
        "-o",
        "ConnectTimeout=10",
        "-o",
        "ClearAllForwardings=yes",
        "-o",
        "ControlPath=none",
        "--",
        host,
        "/opt/babycam/venv/bin/python",
        "-m",
        "babycam.media.webrtc_lab",
        "--sender",
    ]


def receiver_main(host, seconds):
    command = (
        ssh_command(host)
        if host is not None
        else [sys.executable, "-m", "babycam.media.webrtc_lab", "--sender"]
    )
    peer = Peer(False)
    process = None
    try:
        print(f"D10a receiver: {peer.gst.version_string()}", file=sys.stderr, flush=True)
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        print("D10a receiver: offer", file=sys.stderr, flush=True)
        channel = Channel(process.stdout, process.stdin)
        peer.start()
        peer.remote("offer", channel.receive("offer", NEGOTIATION_TIMEOUT, peer.tick))
        channel.send("answer", peer.local("answer"))
        peer.wait(peer.connected, 15, "Empfänger nicht CONNECTED")
        peer.wait(lambda: all(peer.counts.values()), 8, "Dekodierte Medien fehlen")
        with peer.lock:
            before = peer.counts.copy()
        started = time.monotonic()
        while time.monotonic() - started < seconds:
            peer.tick()
            if not peer.connected() or process.poll() is not None:
                raise LabError("WebRTC-Verbindung unterbrochen")
            time.sleep(0.02)
        elapsed = time.monotonic() - started
        with peer.lock:
            counts = {key: value - before[key] for key, value in peer.counts.items()}
        video_fps = counts["video"] / elapsed
        audio_rate = counts["audio"] / elapsed
        channel.send("stop")
        channel.receive("done", 10)
        if process.wait(timeout=5) != 0:
            raise LabError("Sender nicht sauber beendet")
        if not 20 <= video_fps <= 30 or not 40000 <= audio_rate <= 56000:
            raise LabError("Dekodierte Bild-/Audiorate außerhalb des Laborziels")
    finally:
        try:
            if process is not None:
                if process.stdin:
                    process.stdin.close()
                if process.poll() is not None and process.returncode != 0:
                    print(f"D10a sender exit={process.returncode}", file=sys.stderr, flush=True)
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=3)
                if process.stdout:
                    process.stdout.close()
        finally:
            peer.close()
    print(
        json.dumps(
            {
                "result": "passed",
                "mode": "ssh" if host else "local",
                "seconds": round(elapsed, 3),
                "decoded_video_frames": counts["video"],
                "decoded_audio_samples": counts["audio"],
                "video_fps": round(video_fps, 3),
                "audio_samples_per_second": round(audio_rate, 3),
                "sender_exit": 0,
                "cleanup": True,
                "synthetic_only": True,
            },
            indent=2,
        )
    )


def main(argv=None):
    faulthandler.enable()
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--sender", action="store_true", help=argparse.SUPPRESS)
    mode.add_argument("--local", action="store_true")
    mode.add_argument("--ssh", metavar="USER@HOST")
    parser.add_argument("--seconds", type=int, default=15)
    args = parser.parse_args(argv)
    if not 5 <= args.seconds <= MAX_SECONDS:
        parser.error("--seconds muss zwischen 5 und 60 liegen")
    try:
        if args.sender:
            sender_main(Channel(sys.stdin.buffer, sys.stdout.buffer))
        else:
            receiver_main(args.ssh, args.seconds)
    except (LabError, OSError, ImportError, subprocess.SubprocessError) as exc:
        # Keine fremden Fehlertexte (z. B. SDP/Adressen) ausgeben.
        reason = str(exc) if isinstance(exc, LabError) else type(exc).__name__
        print("D10a fehlgeschlagen: " + reason, file=sys.stderr)
        return 1
    except Exception as exc:
        print("D10a unerwarteter Fehler: " + type(exc).__name__, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
