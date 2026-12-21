"""I4.5 – expliziter WLAN-Labortest mit der bereits laufenden Medienquelle."""

import ctypes
import logging
import os
from pathlib import Path
from threading import Event, Thread
from time import monotonic
from uuid import UUID

from control_server import credential_context
from lab.security import authorize, read_config

from babycam.media.event_diagnostics import error_code, log_report
from babycam.media.real_lab_profile import RealLabProfile

LOG = logging.getLogger(__name__)
ALPN = "babycam-event-lab/1"


def read_session(conn):
    # Genau eine kanonische UUID, anschließend beginnt das bestehende SDP-Profil.
    raw = bytearray()
    deadline = monotonic() + 2
    while len(raw) < 36:
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise TimeoutError
        conn.settimeout(remaining)
        part = conn.recv(36 - len(raw))
        if not part:
            raise EOFError
        raw.extend(part)
    value = raw.decode("ascii")
    if str(UUID(value, version=4)) != value:
        raise ValueError("Sitzungskennung ungültig")
    return value


class EventHost:
    def __init__(self):
        directory = Path(os.environ["CREDENTIALS_DIRECTORY"])
        config = read_config(directory / "config.json")
        self.bind = config["bind_address"]
        self.port = config["port"] + 1
        self.client = os.environ["BABYCAM_PHONE"]
        self.context = credential_context(config, directory)
        self.context.set_alpn_protocols([ALPN])
        peer = os.environ["BABYCAM_VIEWER"]
        self.allowed = {peer: config["allowed_clients"][peer]}
        self.stop = Event()
        self.thread = Thread(target=self.serve, name="event-webrtc", daemon=True)
        self.failed = False
        self.number = 0
        self.trace = os.environ.get("BABYCAM_I45_TRACE") == "--trace"
        self.tracer = None

    def route(self):
        from lab.real_sender import check_direct_route

        check_direct_route(self.bind, self.client, "wlan0")

    def start(self, output, bridge):
        self.output, self.bridge = output, bridge
        if self.trace:
            self.tracer = ctypes.CDLL("/opt/babycam/lib/push.so")
            self.tracer.d10c_summary.restype = None
            if not self.tracer.d10c_start():
                raise RuntimeError("GStreamer-Tracer nicht verfügbar")
        self.thread.start()

    def check(self):
        if self.failed or not self.thread.is_alive():
            raise RuntimeError("Medienlistener ausgefallen")

    def close(self):
        self.stop.set()
        if self.thread.ident is not None:
            self.thread.join(10)
            if self.thread.is_alive():
                # Keine parallele Freigabe nativer Ressourcen bei blockiertem Transport.
                LOG.error("i45_cleanup=timeout")
                os._exit(1)

    def serve(self):
        from lab.webrtc_sender import listening_socket

        try:
            with listening_socket(self.bind, self.port) as listener:
                listener.settimeout(0.25)
                LOG.info("i45_listener=ready")
                while not self.stop.is_set():
                    try:
                        raw, remote = listener.accept()
                    except TimeoutError:
                        continue
                    with raw:
                        if remote[0] != self.client:
                            continue
                        self.number += 1
                        self.phase = "tls"
                        started = monotonic()
                        try:
                            raw.settimeout(4)
                            with self.context.wrap_socket(raw, server_side=True) as conn:
                                self.handle(conn)
                        except Exception as exc:
                            LOG.warning(
                                "i45_closed attempt=%d phase=%s ms=%d reason=%s",
                                self.number,
                                self.phase,
                                (monotonic() - started) * 1000,
                                error_code(exc),
                            )
                        if self.failed:
                            return
        except Exception as exc:
            self.failed = True
            LOG.error("i45_listener=failed reason=%s", type(exc).__name__)

    def authenticate(self, conn):
        if conn.selected_alpn_protocol() != ALPN:
            raise ValueError("ALPN")
        self.phase = "certificate"
        peer, _ = authorize(conn.getpeercert(binary_form=True), self.allowed)
        self.phase = "session"
        sid = read_session(conn)
        return peer, sid

    def handle(self, conn):
        from lab.webrtc_sender import TlsChannel, local_sdp

        from babycam.media.rtp_fragment_trace import FragmentTrace
        from babycam.media.runtime_android import RuntimeAndroidSession

        self.phase = "alpn"
        peer, sid = self.authenticate(conn)
        self.phase = "route"
        self.route()
        if self.stop.is_set():
            return
        self.phase = "grant"
        trace = FragmentTrace() if self.trace else None
        attempt = self.bridge.attach(peer, sid, trace=trace)
        session = None
        try:
            self.output.fragment_trace = trace
            self.phase = "native_begin"
            self.bridge.begin_native(attempt, self.output.native_audio.lib)
            attempt.trace_av = self.trace
            self.phase = "channel"
            channel = TlsChannel(conn)
            session = RuntimeAndroidSession(
                self.output,
                channel,
                RealLabProfile(60),
                attempt,
                bind=self.bind,
                client=self.client,
                route_check=self.route,
                sdp_check=local_sdp,
                profile_transport=False,
                fragment_trace=trace,
            )
            self.phase = "webrtc"
            LOG.info("i45_transport=authenticated attempt=%d trace=%s", self.number, self.trace)
            session.run()
        finally:
            self.bridge.detach(attempt)
            with self.output.lock:
                self.output.native_gate = None
                self.output.fragment_trace = None
            if session is not None:
                self.failed = not session.cleanup_safe
                self.phase = session.stage
                LOG.info(
                    "i45_transport=closed stage=%s safe=%s attempt=%d stop=%s cause=%s ms=%d",
                    session.stage,
                    not self.failed,
                    self.number,
                    attempt.reason,
                    session.failure,
                    (monotonic() - session.started_at) * 1000,
                )
                log_report(self.number, session)
                if self.tracer is not None:
                    self.tracer.d10c_summary()
        if session.stopped and session.cleanup_safe:
            self.phase = "done"
            channel.send("done")
            LOG.info("i45_done attempt=%d", self.number)


class StandbyHost(EventHost):
    def __init__(self):
        from babycam.media.standby import ALPN as standby_alpn

        viewers = os.environ["BABYCAM_VIEWER"].split(",")
        phones = os.environ["BABYCAM_PHONE"].split(",")
        self.peers = dict(zip(phones, viewers, strict=True))
        if not 1 <= len(self.peers) <= 2 or len(set(viewers)) != len(phones):
            raise ValueError("Empfängerzuordnung")
        os.environ["BABYCAM_VIEWER"] = viewers[0]
        super().__init__()
        self.context.set_alpn_protocols([standby_alpn])
        directory = Path(os.environ["CREDENTIALS_DIRECTORY"])
        config = read_config(directory / "config.json")
        self.allowed = {key: config["allowed_clients"][key] for key in viewers}
        self.workers = {}

    def start(self, output, bridge):
        bridge.start(output)
        super().start(output, bridge)

    def serve(self):
        from lab.webrtc_sender import listening_socket

        try:
            with listening_socket(self.bind, self.port) as listener:
                listener.settimeout(0.25)
                LOG.info("i46_listener=ready")
                while not self.stop.is_set():
                    try:
                        raw, remote = listener.accept()
                    except TimeoutError:
                        continue
                    ip = remote[0]
                    if ip not in self.peers or (ip in self.workers and self.workers[ip].is_alive()):
                        raw.close()
                        continue
                    self.number += 1
                    worker = Thread(target=self.run_peer, args=(raw, ip, self.number), daemon=True)
                    self.workers[ip] = worker
                    worker.start()
        finally:
            for worker in self.workers.values():
                worker.join(3)
                if worker.is_alive():
                    os._exit(1)

    def run_peer(self, raw, ip, number):
        from lab.real_sender import check_direct_route
        from lab.webrtc_sender import TlsChannel, local_sdp

        from babycam.media.standby import ALPN as standby_alpn
        from babycam.media.standby import negotiate

        def route():
            check_direct_route(self.bind, ip, "wlan0")

        try:
            with raw:
                start = monotonic()
                raw.settimeout(4)
                with self.context.wrap_socket(raw, server_side=True) as conn:
                    if conn.selected_alpn_protocol() != standby_alpn:
                        raise ValueError("ALPN")
                    peer, _ = authorize(conn.getpeercert(binary_form=True), self.allowed)
                    if peer != self.peers[ip]:
                        raise ValueError("Identität")
                    owner = peer, read_session(conn)
                    route()
                    LOG.info("i46 run=%s auth_ms=%d", number, (monotonic() - start) * 1000)
                    negotiate(self, TlsChannel(conn), owner, number, ip, route, local_sdp)
        except Exception as exc:
            LOG.warning("i46_alarm run=%s reason=%s", number, error_code(exc))


if __name__ == "__main__":
    from babycam.local_service import main

    main(StandbyHost() if os.getenv("BABYCAM_I46") == "1" else EventHost())
