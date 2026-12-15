"""Begrenztes In-Process-WebRTC-Labor mit echten IPC-v5-Encoderpaketen."""

import json
import logging
import re
from threading import Event, Thread
from time import monotonic, process_time

from babycam.media.real_media_profile import (
    receiver_codec_preferences,
    sender_pipeline,
    sps_profile,
    validate_real_sdp,
)
from babycam.media.real_media_sources import prime_rtp
from babycam.media.real_rtp_gate import RealRtpGate, install_rtp_gate
from babycam.media.runtime_encoded import LIMITS
from babycam.media.runtime_webrtc import RtpAuthorization, RuntimeWebRtcOutput
from babycam.media.webrtc_lab import LabError, Peer, validate_sdp

LOOPBACK = "127.0.0.1"
PRIME_TIMEOUT = 60
LOG = logging.getLogger(__name__)

# Nur bekannte, selbst definierte Fehlercodes ausgeben, niemals fremde SDP-/Bus-Texte.
SDP_ERRORS = {
    "GStreamer-Busfehler oder EOS": "GST_BUS_ERROR_OR_EOS",
    "WebRTC-Verbindung fehlgeschlagen": "GST_PEER_FAILED",
    "GStreamer-Promise-Zeitlimit": "GST_PROMISE_TIMEOUT",
    "GStreamer-Promise nicht bestätigt": "GST_PROMISE_NOT_REPLIED",
    "GStreamer-SDP-Operation fehlgeschlagen": "GST_SDP_OPERATION",
    "SDP-Antwort fehlt": "GST_SDP_REPLY_MISSING",
    "ICE-Gathering-Zeitlimit": "GST_ICE_GATHER_TIMEOUT",
    "Lokale SDP fehlt": "GST_LOCAL_SDP_MISSING",
    "Native SDP-Prüfung fehlgeschlagen": "GST_NATIVE_SDP_INVALID",
    "Ungültige SDP-Größe": "SDP_SIZE",
    "Nur zwei verschlüsselte RTP-Medien erlaubt": "SDP_MEDIA",
    "SHA-256-DTLS-Fingerprint fehlt oder ungültig": "SDP_FINGERPRINT",
    "Nur direkte ICE-Hostkandidaten erlaubt": "SDP_HOST_CANDIDATES",
    "Unerwartete SDP-Schlüsselaushandlung": "SDP_KEY_NEGOTIATION",
}
PROFILE_ERRORS = frozenset(
    {
        "REAL_SDP_VIDEO",
        "REAL_SDP_PAYLOAD",
        "REAL_SDP_CODEC",
        "REAL_SDP_FMTP",
        "REAL_SDP_PROFILE",
        "REAL_SDP_PROFILE_MISMATCH",
        "REAL_SDP_LEVEL_TOO_LOW_OR_INVALID",
        "REAL_SDP_PACKETIZATION",
    }
)


def diagnostic_code(exc):
    if not isinstance(exc, LabError):
        return type(exc).__name__
    reason = str(exc)
    if reason in SDP_ERRORS:
        return SDP_ERRORS[reason]
    if reason in PROFILE_ERRORS or reason.startswith("RUNTIME_"):
        return reason
    return "LabError"


def answer_profile_summary(sdp):
    # Nur die sechs Hexzeichen des Codecprofils oder feste Statuswerte loggen.
    video = next((part for part in sdp.split("m=")[1:] if part.startswith("video ")), "")
    fmtp = [line[10:] for line in video.splitlines() if line.startswith("a=fmtp:96 ")]
    if len(fmtp) != 1:
        return "fmtp_missing_or_ambiguous"
    values = [
        pair.strip().partition("=")[2]
        for pair in fmtp[0].split(";")
        if pair.strip().partition("=")[0] == "profile-level-id"
    ]
    if not values:
        return "missing"
    if len(values) != 1 or not re.fullmatch(r"[0-9a-fA-F]{6}", values[0]):
        return "invalid"
    return values[0].lower()


def loopback_sdp(sdp, direction):
    # Kein Listener, kein externes Signaling, keine fremden ICE-Kandidaten.
    validate_sdp(sdp)
    lines = sdp.splitlines()
    for line in lines:
        if line.startswith("a=candidate:"):
            fields = line.split()
            if fields[1] != "1" or fields[2].lower() != "udp" or fields[4] != LOOPBACK:
                raise LabError("RUNTIME_LOOPBACK_CANDIDATE")
        elif line.startswith("c=") and line not in (
            "c=IN IP4 " + LOOPBACK,
            "c=IN IP4 0.0.0.0",
        ):
            raise LabError("RUNTIME_LOOPBACK_ADDRESS")
        elif line.startswith("a=rtcp:"):
            fields = line.split()
            if len(fields) != 1 and fields[1:] not in (
                ["IN", "IP4", LOOPBACK],
                ["IN", "IP4", "0.0.0.0"],
            ):
                raise LabError("RUNTIME_LOOPBACK_ADDRESS")
    sections = sdp.split("m=")[1:]
    for section in sections:
        directions = [
            line
            for line in section.splitlines()
            if line in ("a=sendonly", "a=recvonly", "a=sendrecv", "a=inactive")
        ]
        if directions != ["a=" + direction]:
            raise LabError("RUNTIME_LOOPBACK_DIRECTION")
    return sdp


def collect_runtime_prime(output, stop, *, timeout=PRIME_TIMEOUT):
    # Ausschließlich aus dem vorhandenen Encoderzyklus lesen. RTP-Gate noch zu.
    session = output.begin()
    prime = {}
    deadline = monotonic() + timeout
    renew_at = monotonic()
    try:
        while monotonic() < deadline:
            if stop.is_set():
                raise LabError("RUNTIME_LAB_STOPPED")
            if monotonic() >= renew_at:
                if not output.renew(session):
                    raise LabError("RUNTIME_PRIME_LEASE")
                renew_at = monotonic() + 1
            for kind, (limit, _) in LIMITS.items():
                for _ in range(limit):
                    item = output.take(session, kind)
                    if item is None:
                        break
                    token, unit = item
                    if output.current(session, kind, token, unit):
                        if kind == "audio" or unit.keyframe:
                            prime[kind] = (token, unit)
            # Beide Referenzen müssen beim Abschluss frisch und autorisiert sein.
            if len(prime) == 2 and all(
                output.current(session, kind, token, unit)
                for kind, (token, unit) in prime.items()
            ):
                video, audio = prime["video"][1], prime["audio"][1]
                profile = sps_profile(video)
                report = output.report()
                if any(path["faults"] for path in report.values()):
                    raise LabError("RUNTIME_PRIME_OUTPUT_FAULT")
                tokens = {kind: item[0] for kind, item in prime.items()}
                return profile, video.data, audio.data, tokens
            stop.wait(0.01)
        raise LabError("RUNTIME_PRIME_TIMEOUT")
    finally:
        output.end(session)


class RuntimeWebRtcLab:
    """Lokaler Empfänger zählt RTP nach DTLS-SRTP; keine Decoder, keine Aufzeichnung."""

    def __init__(self, output):
        self.output = output
        self.stop = Event()
        self.thread = None
        self.error = None
        self.stage = "not_started"
        self.authorization = RtpAuthorization(output)
        self.gate = RealRtpGate(live_check=self.authorization.allowed)
        self.report_data = {}
        self.cleanup_safe = False

    def start(self):
        if self.thread is not None:
            raise RuntimeError("Runtime-WebRTC-Labor nicht erneut startbar")
        self.thread = Thread(target=self._run, name="babycam-webrtc-lab", daemon=True)
        self.thread.start()

    def _check_stop(self):
        if self.stop.is_set():
            raise LabError("RUNTIME_LAB_STOPPED")

    def _collect_prime(self):
        return collect_runtime_prime(self.output, self.stop)[:3]

    def _run(self):
        sender = receiver = adapter = None
        probes = []
        try:
            self.stage = "prime_collect"
            LOG.info("v5_webrtc_phase prime_collect; Bewegung oder Geräusch auslösen")
            profile, video_prime, audio_prime = self._collect_prime()
            self._check_stop()
            self.stage = "peer_create"
            sender = Peer(True, sender_pipeline=sender_pipeline(profile))
            receiver = Peer(False, rtp_only=True)
            install_rtp_gate(sender, self.gate, probes)
            self.stage = "ice_bind"
            sender.bind_local_ice(LOOPBACK)
            receiver.bind_local_ice(LOOPBACK)
            sender.start()
            self.stage = "rtp_prime"
            prime_rtp(sender, self.gate, video_prime, audio_prime)
            del video_prime, audio_prime
            self._check_stop()
            self.stage = "offer"
            offer = loopback_sdp(sender.local("offer"), "sendonly")
            offered_profile = validate_real_sdp(offer, profile)
            LOG.info("v5_webrtc_profile sps=%s offer=%s", profile, offered_profile)
            self.stage = "receiver_caps"
            receiver.configure_rtp_receiver(receiver_codec_preferences(offer, profile))
            receiver.start()
            self.stage = "offer_apply"
            receiver.remote("offer", offer)
            self.stage = "answer_create"
            answer = receiver.local("answer")
            self.stage = "answer_loopback"
            loopback_sdp(answer, "recvonly")
            self.stage = "answer_profile"
            LOG.info("v5_webrtc_profile answer=%s", answer_profile_summary(answer))
            validate_real_sdp(answer, profile)
            self.stage = "answer_apply"
            sender.remote("answer", answer)

            def connected():
                self._check_stop()
                receiver.tick()
                return sender.connected() and receiver.connected()

            self.stage = "connect"
            sender.wait(connected, 15, "RUNTIME_LOOPBACK_NOT_CONNECTED")
            if any(receiver.rtp_counts().values()):
                raise LabError("RUNTIME_LOOPBACK_PRE_READY_RTP")
            self._check_stop()
            adapter = RuntimeWebRtcOutput(
                self.output, sender, self.gate, self.authorization, profile
            )
            self.stage = "activate"
            adapter.activate()
            self.stage = "live"
            LOG.info("v5_webrtc_ready local_only=true pre_ready_received=0")
            renew_at = next_report = monotonic()
            cpu_at, wall_at = process_time(), monotonic()
            while not self.stop.is_set():
                receiver.tick()
                if not receiver.connected():
                    raise LabError("RUNTIME_LOOPBACK_RECEIVER_LOST")
                if monotonic() >= renew_at:
                    adapter.renew()
                    renew_at = monotonic() + 1
                adapter.pump()
                if monotonic() >= next_report:
                    received = receiver.rtp_counts()
                    cpu_now, wall_now = process_time(), monotonic()
                    elapsed = wall_now - wall_at
                    cpu_percent = (
                        round(100 * (cpu_now - cpu_at) / elapsed, 1) if elapsed >= 1 else None
                    )
                    cpu_at, wall_at = cpu_now, wall_now
                    LOG.info(
                        "v5_webrtc_progress %s",
                        json.dumps(
                            {
                                **adapter.report(),
                                "received_rtp": received,
                                "media_process_cpu_percent": cpu_percent,
                            }
                        ),
                    )
                    next_report = monotonic() + 5
                self.stop.wait(0.005)
        except Exception as exc:
            if not self.stop.is_set():
                # Keine SDP-, ICE-, Medien- oder nativen Fehlertexte ausgeben.
                self.error = diagnostic_code(exc)
                LOG.error("v5_webrtc_failure stage=%s error=%s", self.stage, self.error)
        finally:
            self.gate.clear()
            if adapter is not None:
                adapter.close()
            try:
                # Gate bleibt bis bestätigtem NULL installiert.
                if sender is not None:
                    sender.close()
                    for pad, probe in probes:
                        pad.remove_probe(probe)
            except Exception:
                self.error = "RUNTIME_LOOPBACK_SENDER_CLEANUP"
            else:
                self.cleanup_safe = True
            # Stats vor NULL lesen: GstBaseSink setzt Zähler beim Zustandswechsel zurück.
            if receiver is not None:
                try:
                    receiver.rtp_counts()
                except Exception as exc:
                    self.error = self.error or diagnostic_code(exc)
            try:
                if receiver is not None:
                    receiver.close()
            except Exception:
                self.cleanup_safe = False
                self.error = "RUNTIME_LOOPBACK_RECEIVER_CLEANUP"
            if adapter is not None:
                self.report_data = adapter.report()
            if receiver is not None:
                self.report_data["received_rtp"] = receiver.counts.copy()
            self.report_data.setdefault("rtp", self.gate.report())

    def close(self):
        self.stop.set()
        self.gate.clear()
        if self.thread is not None and self.thread.ident is not None:
            # SDP-Promises/ICE-Wartephasen haben eigene endliche Fristen.
            self.thread.join(timeout=60)
            if self.thread.is_alive():
                raise RuntimeError("Runtime-WebRTC-Labor nicht beendet")

    def report(self):
        if self.thread is not None and self.thread.is_alive():
            raise RuntimeError("Runtime-WebRTC-Labor läuft noch")
        return {
            **self.report_data,
            "error": self.error,
            "stage": self.stage,
            "cleanup_safe": self.cleanup_safe,
        }

    def passed(self):
        report = self.report()
        return (
            report["error"] is None
            and report["cleanup_safe"]
            and all(report.get("submitted", {}).get(kind, 0) > 0 for kind in LIMITS)
            and all(report.get("received_rtp", {}).get(kind, 0) > 0 for kind in LIMITS)
            and report["rtp"]["fault"] is None
            and all(not path["faults"] for path in report["output"].values())
        )
