"""Einmaliger authentifizierter D10c-Vergleich mit den vorhandenen IPC-v5-Encodern.

Der Aufrufer besitzt und prüft die TLS-Sitzung. Dieses Modul öffnet keine
Netzwerk-Listener und keine Hardware. Es besitzt genau einen nativen Sender.
"""

import json
import logging
import sys
from time import monotonic, process_time

from babycam.media.av_trace import AvTrace
from babycam.media.event_diagnostics import error_code
from babycam.media.native.bindings import NativeGate
from babycam.media.real_audio_diagnostics import START_TIMEOUT_NS
from babycam.media.real_ice_diagnostics import RealIceDiagnostics
from babycam.media.real_lab_metrics import read_rss_kib, read_temperature_c
from babycam.media.real_lab_profile import HEARTBEAT_FIRST_TIMEOUT, HEARTBEAT_TIMEOUT
from babycam.media.real_media_profile import sender_pipeline, validate_real_sdp
from babycam.media.real_media_sources import prime_rtp
from babycam.media.real_rtp_gate import RealRtpGate, install_rtp_gate
from babycam.media.rtp_fragment_trace import FragmentTrace
from babycam.media.runtime_transport_profile import TransportProfile, install_stage_probes, span
from babycam.media.runtime_webrtc import RtpAuthorization, RuntimeWebRtcOutput
from babycam.media.runtime_webrtc_lab import collect_runtime_prime
from babycam.media.webrtc_lab import LabError, Peer

LOG = logging.getLogger(__name__)
PRIME_LIMIT = 12
POLL_INTERVAL = 0.005


def require_grants(bridge, tokens):
    epoch, video, audio, link = bridge.desired()
    if (
        link != "CONNECTED"
        or video is None
        or audio is None
        or tokens != {"video": (epoch, video), "audio": (epoch, audio)}
    ):
        raise LabError("RUNTIME_ANDROID_IPC_GRANT_CHANGED")


class RuntimeAndroidSession:
    """Nur nach mTLS/ALPN/Pin-Prüfung aufrufen, keine Produkt-Sitzungsverwaltung."""

    @property
    def stage(self):
        return self._stage

    @stage.setter
    def stage(self, value):
        self._stage = value
        self.timeline[value] = round((monotonic() - self.started_at) * 1000)

    def __init__(
        self,
        output,
        channel,
        lab,
        stop,
        *,
        bind,
        client,
        route_check,
        sdp_check,
        profile_transport=False,
        trace_fragments=False,
        fragment_trace=None,
        reference_prime=None,
        reference_ready=None,
        first_video_push=None,
    ):
        if lab.seconds not in (15, 60):
            raise ValueError("Nur kurze Runtime-Vergleichsprofile")
        self.output = output
        self.channel = channel
        self.lab = lab
        self.stop = stop
        self.bind = bind
        self.client = client
        self.route_check = route_check
        self.sdp_check = sdp_check
        self.gate = None
        self.adapter = None
        self.deadline = 0
        self.started_at = monotonic()
        self.timeline = {}
        self.heartbeats = 0
        self.failure = "OK"
        self.failure_snapshot = None
        self.stage = "not_started"
        self.stopped = False
        self.cleanup_safe = False
        self.report_data = {}
        self.profile = TransportProfile() if profile_transport else None
        self.fragments = (
            fragment_trace
            if fragment_trace is not None
            else (FragmentTrace() if trace_fragments else None)
        )
        self.live_started = None
        self.live_resources = None
        self.reference_prime = reference_prime
        self.reference_ready = reference_ready
        self.first_video_push = first_video_push
        self.reference_start = reference_prime is not None
        if self.reference_start != (reference_ready is not None and first_video_push is not None):
            raise ValueError("Unvollständige Referenzstart-Koordination")
        self.startup_deadline = None
        self.startup_complete = False

    def cancel(self):
        # Auch vom Runtime-Besitzer aufrufbar. Das Gate ist endgültig.
        self.stop.set()
        if self.gate is not None:
            self.gate.clear()

    def _check_stop(self):
        if self.stop.is_set():
            raise LabError("RUNTIME_ANDROID_CANCELLED")

    def _live_allowed(self, auth, kind, pts):
        with span("rtp_authorization"):
            return (
                not self.stop.is_set() and monotonic() < self.deadline and auth.allowed(kind, pts)
            )

    def _check_output(self):
        if any(path["faults"] for path in self.output.report().values()):
            raise LabError("RUNTIME_ANDROID_OUTPUT_FAULT")

    def run(self):
        """STOP und NULL bestätigen; DONE sendet erst der Runtime-Besitzer."""
        peer = None
        probes = []
        ice = RealIceDiagnostics()
        try:
            self.stage = "prime_collect"
            self._check_stop()
            if self.reference_start:
                profile, video, audio = self.reference_prime
                self.reference_prime = None
                tokens = None
            else:
                profile, video, audio, tokens = collect_runtime_prime(
                    self.output, self.stop, timeout=PRIME_LIMIT
                )
                require_grants(self.output.bridge, tokens)
            self._check_stop()
            self.route_check()
            auth = RtpAuthorization(
                self.output,
                expected_tokens=tokens,
                profile=self.profile,
                staged=self.reference_start,
            )

            def live_check(kind, pts):
                return self._live_allowed(auth, kind, pts)

            if getattr(self.stop, "native", None) is not None:
                self.gate = NativeGate(self, live_check)
                auth.native_gate = self.gate
            else:
                self.gate = RealRtpGate(live_check=live_check)
            self.gate.fragments = self.fragments
            self.stage = "peer_create"
            peer = Peer(True, sender_pipeline=sender_pipeline(profile))
            if self.profile is None:
                install_rtp_gate(peer, self.gate, probes)
            else:
                install_rtp_gate(peer, self.gate, probes, profile=self.profile)
                install_stage_probes(peer, self.gate, self.profile, probes)
            self.stage = "ice_bind_prime"
            peer.bind_local_ice(self.bind)
            peer.start()
            ice.observe(peer, phase="started", force=True)
            prime_rtp(peer, self.gate, video, audio)
            del video, audio
            self.gate.check()
            LOG.info("v5_android_prime %s", json.dumps(self.gate.report()))

            def negotiation_check():
                self._check_stop()
                if not self.reference_start:
                    require_grants(self.output.bridge, tokens)
                peer.tick()
                self.gate.check()

            self.stage = "offer"
            negotiation_check()
            self.route_check()
            offer = self.sdp_check(peer.local("offer"), self.bind, "sendonly")
            validate_real_sdp(offer, profile)
            negotiation_check()
            self.channel.send("offer", offer)
            self.stage = "answer"
            answer = self.sdp_check(
                self.channel.receive("answer", 30, negotiation_check), self.client, "recvonly"
            )
            validate_real_sdp(answer, profile)
            peer.remote("answer", answer)
            self.stage = "connect"

            def connected():
                negotiation_check()
                return peer.connected()

            peer.wait(connected, 15, "REAL_NOT_CONNECTED")
            ice.observe(peer, phase="connected", force=True)
            self.stage = "ready"

            def ready_check():
                negotiation_check()
                if not peer.connected():
                    raise LabError("REAL_PEER_LOST")

            self.channel.receive(self.lab.ready, 8, ready_check)
            ready_check()
            self.route_check()
            ready_check()
            self._check_output()
            self._check_stop()
            # Erst das authentifizierte, profilgenaue READY öffnet die Live-Sitzung.
            self.adapter = RuntimeWebRtcOutput(self.output, peer, self.gate, auth, profile)
            self.deadline = monotonic() + self.lab.media_limit
            if self.profile is not None:
                self.profile.reset()
            self.live_started = (monotonic(), process_time())
            if self.fragments is not None:
                self.fragments.mark("ready")
            if getattr(self.stop, "trace_av", False):
                self.adapter.av_trace = AvTrace(self.stop.native, peer, offer, probes)
            self.adapter.activate()
            if self.reference_start:
                self.adapter.first_push["video"] = self.first_video_push
                self.startup_deadline = monotonic() + START_TIMEOUT_NS / 1e9
            self.adapter.start_workers()
            if self.reference_start:
                self.reference_ready.set()
            self.stage = "live"
            LOG.info("v5_android_ready profile=%d sps=%s", self.lab.seconds, profile)
            self._stream(peer, tokens, ice, auth=auth)
        finally:
            # Niemals DONE aus diesem Thread; Hardware ist noch nicht freigegeben.
            if self.gate is not None:
                self.gate.clear()
            try:
                if hasattr(getattr(self.output, "bridge", None), "diagnostics"):
                    try:
                        self.failure = error_code(sys.exception())
                        self.failure_snapshot = self.output.bridge.diagnostics(self.stop)
                    except Exception:
                        LOG.warning("i45_diag snapshot=incomplete")
                if self.live_started is not None:
                    wall, cpu = self.live_started
                    elapsed = monotonic() - wall
                    cpu_seconds = process_time() - cpu
                    self.live_resources = {
                        "elapsed_s": round(elapsed, 6),
                        "cpu_s": round(cpu_seconds, 6),
                        "media_process_cpu_percent": (
                            round(100 * cpu_seconds / elapsed, 1) if elapsed > 0 else None
                        ),
                        "rss_kib": read_rss_kib(),
                        "temperature_zone0_c": read_temperature_c(),
                    }
                if self.adapter is not None:
                    self.adapter.close()
                # Bei Join-Timeout kein NULL parallel zu einem nativen Push.
                if peer is not None:
                    ice.observe(peer, phase="revoked", final=True)
                    peer.close()
                    for pad, probe in probes:
                        pad.remove_probe(probe)
                self.cleanup_safe = True
            finally:
                if self.adapter is not None:
                    self.report_data = self.adapter.report()
                    trace = getattr(self.adapter, "av_trace", None)
                    if trace is not None:
                        trace.export(self.adapter.origin_ns, self.adapter.floor_ns)
                elif self.gate is not None:
                    self.report_data = {"rtp": self.gate.report()}
        self._check_output()
        if self.gate is not None:
            self.gate.check()
        if self.adapter is not None:
            self.adapter.check_worker_errors()

    def _stream(self, peer, tokens, ice, *, auth):
        first = True
        next_route = next_health = monotonic()
        next_report = monotonic() + 5
        cpu_at, wall_at = process_time(), monotonic()

        def check_grants(*, complete=False):
            if not self.reference_start:
                require_grants(self.output.bridge, tokens)
                return
            if not self.startup_complete:
                self.startup_complete = all(
                    event.is_set() for event in self.adapter.first_push.values()
                )
                if self.startup_complete:
                    LOG.info("v5_android_reference_start both_tracks_pushed=true")
                elif monotonic() >= self.startup_deadline or complete:
                    raise LabError("RUNTIME_ANDROID_REFERENCE_START_TIMEOUT")
            auth.observe_startup_grants(complete=self.startup_complete)

        def tick():
            nonlocal next_route, next_health, next_report, cpu_at, wall_at
            self._check_stop()
            now = monotonic()
            if now >= self.deadline:
                raise LabError("REAL_MEDIA_ABSOLUTE_TIMEOUT")
            if not self.output.session_active(self.adapter.session):
                raise LabError("RUNTIME_ANDROID_LEASE")
            # Zusätzlich zu den Paketprüfungen auch ohne Medien einen Verlust erkennen.
            if now >= next_health:
                check_grants()
                self._check_output()
                next_health = now + 0.1
            if now >= next_route:
                self.route_check()
                next_route = now + 0.5
            self.adapter.check_workers()
            ice.observe(peer)
            if now >= next_report:
                cpu_now, wall_now = process_time(), monotonic()
                LOG.info(
                    "v5_android_progress %s",
                    json.dumps(
                        {
                            **self.adapter.report(),
                            "media_process_cpu_percent": round(
                                100 * (cpu_now - cpu_at) / (wall_now - wall_at), 1
                            ),
                            "rss_kib": read_rss_kib(),
                            "temperature_zone0_c": read_temperature_c(),
                        }
                    ),
                )
                cpu_at, wall_at = cpu_now, wall_now
                next_report = now + 5

        while True:
            limit = HEARTBEAT_FIRST_TIMEOUT if first else HEARTBEAT_TIMEOUT
            remaining = self.deadline - monotonic()
            if remaining <= 0:
                raise LabError("REAL_MEDIA_ABSOLUTE_TIMEOUT")
            command = self.channel.receive(
                ("alive", "stop"), min(limit, remaining), tick, poll_interval=POLL_INTERVAL
            )
            # Keine Verlängerung durch beliebige TLS-Daten oder lokale IPC-Polls.
            self._check_stop()
            check_grants(complete=command == "stop")
            self._check_output()
            if not self.output.session_active(self.adapter.session):
                raise LabError("RUNTIME_ANDROID_LEASE")
            if monotonic() >= self.deadline or not peer.connected():
                raise LabError("RUNTIME_ANDROID_SESSION_LOST")
            if command == "stop":
                self.adapter.request_stop()
                self.stopped = True
                return
            if command != "alive":
                raise LabError("RUNTIME_ANDROID_COMMAND")
            self.adapter.renew()
            self.heartbeats += 1
            first = False

    def report(self):
        return {
            **self.report_data,
            "stage": self.stage,
            "elapsed_ms": self.timeline,
            "alive_received": self.heartbeats,
            "ipc_at_close": self.failure_snapshot,
            "lab_reference_start": self.reference_start,
            "reference_start_complete": self.startup_complete if self.reference_start else None,
            "stop_received": self.stopped,
            "pipeline_cleanup_safe": self.cleanup_safe,
            "live_resources": self.live_resources,
            "transport_profile": None if self.profile is None else self.profile.report(),
            "rtp_fragments": None if self.fragments is None else self.fragments.report(),
        }
