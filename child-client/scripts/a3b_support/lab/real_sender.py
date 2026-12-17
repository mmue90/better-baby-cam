"""D10c: explizite reale Laborsitzung, getrennt vom synthetischen A3b-Profil."""
import argparse
import ipaddress
import json
import re
import subprocess
import time
from pathlib import Path

from babycam.media.real_audio_diagnostics import BUFFER_CHOICES, DEFAULT_BUFFER_MS
from babycam.media.real_ice_diagnostics import RealIceDiagnostics
from babycam.media.real_lab_metrics import RealLabMetrics
from babycam.media.real_network_diagnostics import NetworkDiagnostics
from babycam.media.real_lab_profile import (RealLabProfile, PROFILES, HEARTBEAT_FIRST_TIMEOUT,
                                           HEARTBEAT_TIMEOUT)
from babycam.media.real_media_profile import REAL_ALPN, sender_pipeline, validate_real_sdp
from babycam.media.real_media_sources import (RealSources, pipeline_running_time, prime_rtp,
                                             probe_audio_prime, probe_video_prime)
from babycam.media.real_rtp_gate import RealRtpGate, install_rtp_gate
from babycam.media.real_reconnect import (ReconnectBudget, ReconnectRequired, TRANSIENT_CODES,
                                         transient_transport, after_cleanup)
from babycam.media.rtp_fragment_trace import FragmentTrace
from babycam.media.webrtc_lab import LabError, Peer
from .security import authorize, read_config, tls_context
from .webrtc_sender import ChannelError, TlsChannel, diagnostic_reason, listening_socket, local_sdp


def check_route(bind, client, interface):
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,15}", interface) or interface.startswith("-"):
        raise LabError("REAL_INTERFACE")
    path = Path("/sys/class/net") / interface
    if not ((path / "wireless").is_dir() or (path / "phy80211").exists()):
        raise LabError("REAL_INTERFACE_NOT_WIFI")
    try:
        rows = json.loads(subprocess.check_output(
            ["ip", "-j", "-4", "route", "get", client], text=True, timeout=1,
            stderr=subprocess.DEVNULL))
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        raise LabError("REAL_ROUTE_UNAVAILABLE") from None
    if (len(rows) != 1 or rows[0].get("dev") != interface or rows[0].get("gateway")
            or rows[0].get("prefsrc", rows[0].get("src")) != bind):
        raise LabError("REAL_ROUTE_CHANGED")


def failure_reason(exc):
    # Keine Fremdtexte protokollieren.
    return (diagnostic_reason(exc) if isinstance(exc, ChannelError)
            else str(exc) if isinstance(exc, LabError) and str(exc).startswith("REAL_")
            else type(exc).__name__)


def check_direct_route(bind, client, interface):
    networks = [ipaddress.ip_network(n) for n in
                ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16")]
    if bind == client or not all(any(ipaddress.IPv4Address(x) in n for n in networks)
                                 for x in (bind, client)):
        raise LabError("REAL_PRIVATE_ADDRESSES")
    check_route(bind, client, interface)


def serve(config, args):
    bind, client = config["bind_address"], args.client_address
    check_direct_route(bind, client, args.interface)
    budget = ReconnectBudget()
    with listening_socket(bind, config["port"]) as listener:
        while True:
            remaining = budget.remaining()
            listener.settimeout(60 if remaining is None else max(0.001, remaining))
            print(f"D10c SESSION attempt={budget.count + 1}", flush=True)
            print(f"D10c RUN attempt_start_s={budget.elapsed():.3f}", flush=True)
            try:
                serve_attempt(config, args, listener, budget)
                return budget.count
            except ReconnectRequired as exc:
                if not budget.retry():
                    raise LabError("REAL_RECONNECT_LIMIT") from None
                print(f"D10c RECONNECT_WAIT attempt={budget.count + 1} reason={exc}", flush=True)
            except TimeoutError:
                if budget.count:
                    raise LabError("REAL_RECONNECT_TIMEOUT") from None
                raise


def serve_attempt(config, args, listener, budget):
    lab = RealLabProfile(args.seconds)
    bind, client = config["bind_address"], args.client_address
    print("D10c: warte auf expliziten realen Labor-Empfänger", flush=True)
    print("D10c Phase: TCP_ACCEPT", flush=True)
    raw, remote = listener.accept()
    with raw:
        context = tls_context(config)
        context.set_alpn_protocols([REAL_ALPN])
        if remote[0] != client:
            raise LabError("REAL_CLIENT_ADDRESS")
        raw.settimeout(5)
        print("D10c Phase: TLS_HANDSHAKE", flush=True)
        try:
            conn = context.wrap_socket(raw, server_side=True)
        except Exception as exc:
            if budget.count and transient_transport(exc):
                raise ReconnectRequired("REAL_RECONNECT_HANDSHAKE_IO") from None
            raise
        with conn:
            if conn.selected_alpn_protocol() != REAL_ALPN:
                raise LabError("REAL_ALPN")
            identity = authorize(conn.getpeercert(binary_form=True), config["allowed_clients"])
            if not budget.bind_peer(identity):
                raise LabError("REAL_RECONNECT_IDENTITY_CHANGED")
            try:
                check_route(bind, client, args.interface)
            except LabError as exc:
                if budget.count and str(exc) in TRANSIENT_CODES:
                    raise ReconnectRequired(str(exc)) from None
                raise
            if budget.remaining() == 0:
                raise LabError("REAL_RECONNECT_DEADLINE")
            print("D10c: mTLS, ALPN, Client-Pin bestätigt; lokaler SPS-Test", flush=True)
            fragments = FragmentTrace() if getattr(args, "trace_fragments", False) else None
            profile, video_prime = probe_video_prime()
            audio_prime = probe_audio_prime()
            print("D10c: SPS profile-level-id=" + profile, flush=True)
            channel = TlsChannel(conn)
            peer = Peer(True, sender_pipeline=sender_pipeline(profile))
            ice = RealIceDiagnostics()
            network_open = RealRtpGate()
            network_open.fragments = fragments
            sources = None
            probes = []
            stopped = False
            retry = False
            metrics = None
            network_diag = NetworkDiagnostics(args.interface)
            media_started = last_heartbeat = None
            try:
                install_rtp_gate(peer, network_open, probes)
                print("D10c Phase: ICE_BIND/RTP_PRIME", flush=True)
                peer.bind_local_ice(bind)
                peer.start()
                ice.observe(peer, phase="started", force=True)
                prime_rtp(peer, network_open, video_prime, audio_prime)
                del video_prime, audio_prime
                network_open.check()
                print("D10c: RTP-Vorlauf verworfen " + json.dumps(network_open.report()),
                      flush=True)
                check_route(bind, client, args.interface)
                print("D10c Phase: OFFER (aktuelle RTP-Caps wie A3c)", flush=True)
                offer = local_sdp(peer.local("offer"), bind, "sendonly")
                network_open.check()
                validate_real_sdp(offer, profile)
                channel.send("offer", offer)
                print("D10c Phase: ANSWER", flush=True)
                answer = local_sdp(channel.receive("answer", 30, peer.tick), client, "recvonly")
                validate_real_sdp(answer, profile)
                peer.remote("answer", answer)
                ice.observe(peer, phase="answer", force=True)
                print("D10c Phase: ICE_DTLS", flush=True)
                peer.wait(peer.connected, 15, "REAL_NOT_CONNECTED")
                ice.observe(peer, phase="connected", force=True)
                last_route_check = 0.0

                def check():
                    nonlocal last_route_check
                    try:
                        peer.tick()
                    except LabError as exc:
                        network_open.clear()
                        code = ("REAL_PEER_LOST" if str(exc) == "WebRTC-Verbindung fehlgeschlagen"
                                else "REAL_PEER_TICK_FAILED")
                        raise LabError(code) from None
                    network_open.check()
                    ice.observe(peer)
                    if not peer.connected():
                        network_open.clear()
                        raise LabError("REAL_PEER_LOST")
                    now = time.monotonic()
                    if now - last_route_check >= 0.5:
                        check_route(bind, client, args.interface)
                        last_route_check = now
                    remaining_reconnect = budget.remaining()
                    if remaining_reconnect is not None and remaining_reconnect <= 0:
                        raise LabError("REAL_RECONNECT_DEADLINE")
                    if sources is not None:
                        sources.check()
                        if now - media_started >= lab.media_limit:
                            network_open.clear()
                            raise LabError("REAL_MEDIA_ABSOLUTE_TIMEOUT")
                        metrics.emit(sources, network_open)
                        network_diag.poll(peer, conn, network_open, last_heartbeat)

                # Android bestätigt das ausgewählte direkte DTLS/ICE-Paar vor Medienstart.
                print("D10c Phase: READY", flush=True)
                print(f"D10c Profil: {lab.seconds}s; erwarte {lab.ready}", flush=True)
                try:
                    channel.receive(lab.ready, 8, check)
                except ChannelError:
                    raise
                except LabError as exc:
                    if str(exc) == "Unerwartete Signaling-Nachricht":
                        raise LabError("REAL_READY_PROFILE_MISMATCH_OR_INVALID") from None
                    raise
                check_route(bind, client, args.interface)
                if budget.remaining() == 0:
                    raise LabError("REAL_RECONNECT_DEADLINE")
                # Neue Encoder/PCM-Aufnahme erst nach authentifiziertem READY.
                # Pipeline-Running-Time trennt sie dauerhaft vom Vorlauf PTS=0.
                pts_offset = pipeline_running_time(peer)
                sources = RealSources(peer, profile, args.audio_device,
                                      args.channel, args.buffer_ms, network_open, pts_offset)
                metrics = RealLabMetrics(lab)
                media_started = last_heartbeat = time.monotonic()
                metrics.emit(sources, network_open, force=True, reason="start")
                if fragments is not None:
                    fragments.mark("ready")
                network_open.open(pts_offset)
                budget.media_ready()
                print(f"D10c AUDIO_CONFIG buffer_ms={args.buffer_ms}; ALSA nach erster Video-Übergabe",
                      flush=True)
                print("D10c: authentifiziertes READY, reale Quellen freigegeben", flush=True)
                sources.start()
                network_diag.record("ready", {})
                try:
                    network_diag.start()
                except Exception:
                    pass
                first = True
                while True:
                    limit = HEARTBEAT_FIRST_TIMEOUT if first else HEARTBEAT_TIMEOUT
                    remaining = lab.media_limit - (time.monotonic() - media_started)
                    if remaining <= 0:
                        raise LabError("REAL_MEDIA_ABSOLUTE_TIMEOUT")
                    try:
                        command = channel.receive(("alive", "stop"), min(limit, remaining), check)
                    except ChannelError as exc:
                        if str(exc) == "SIGNALING_TIMEOUT":
                            raise LabError("REAL_HEARTBEAT_TIMEOUT") from None
                        raise
                    if command == "stop":
                        network_diag.record("stop_received", {})
                        network_open.check()
                        stopped = True
                        break
                    sources.renew()
                    last_heartbeat = time.monotonic()
                    network_diag.record("alive_received", {})
                    first = False
            except Exception as exc:
                reason = failure_reason(exc)
                print("D10c PRIMARY_FAILURE " + reason, flush=True)
                network_diag.record("primary_failure", {"code": reason})
                # Nur reale, zuvor freigegebene Sitzungen und eng begrenzte
                # Transportfehler. Keine Recovery von Quellen/PKI/SDP/Gate-Fehlern.
                retry = (sources is not None or budget.count > 0) and not stopped and (
                    reason in TRANSIENT_CODES or transient_transport(exc))
                if not retry:
                    raise
            finally:
                if sources is not None:
                    sources.stop.set()
                network_open.clear()
                revoked_at = time.monotonic()
                network_diag.finish()
                ice.observe(peer, phase="revoked_stop" if stopped else "revoked_failure", final=True)
                source_cleanup_ok = sources is None
                pipeline_cleanup_ok = False
                try:
                    if sources is not None:
                        sources.close()
                        source_cleanup_ok = True
                finally:
                    # Keine native Pipeline parallel zu einem noch laufenden Producer abbauen.
                    try:
                        if sources is None or not any(w.is_alive() for w in sources.workers):
                            try:
                                peer.close()
                                for pad, probe_id in probes:
                                    pad.remove_probe(probe_id)
                            except Exception as exc:
                                print("D10c PIPELINE_CLEANUP unverified " + failure_reason(exc), flush=True)
                                raise
                            else:
                                pipeline_cleanup_ok = True
                                print("D10c PIPELINE_CLEANUP confirmed", flush=True)
                        else:
                            print("D10c PIPELINE_CLEANUP skipped_live_worker", flush=True)
                    finally:
                        network_diag.emit()
                        if network_open.fragments is not None:
                            print("D10c RTP_FRAGMENTS " + json.dumps(network_open.fragments.report()),
                                  flush=True)
                        if metrics is not None:
                            try:
                                print("D10c Ende: media_elapsed_s=%.3f last_alive_age_s=%.3f cleanup_elapsed_s=%.3f" %
                                      (revoked_at-media_started, revoked_at-last_heartbeat,
                                       time.monotonic()-revoked_at), flush=True)
                                cleanup = sources.cleanup_report()
                                normal = (stopped and source_cleanup_ok and pipeline_cleanup_ok
                                          and not cleanup["source_errors"] and not cleanup["cleanup_errors"])
                                metrics.emit(sources, network_open, force=True,
                                             reason="stop" if normal else "failure")
                            except Exception:
                                # Messdaten dürfen einen ursprünglichen Fehler nicht verdecken.
                                print("D10c METRICS_FINAL_UNAVAILABLE", flush=True)
                print("D10c RTP-Gate: " + json.dumps(network_open.report()), flush=True)
                print("D10c: Sender-Cleanup bestätigt", flush=True)
                if sources is not None:
                    # Ein während STOP erkannter Fehler darf niemals DONE erzeugen.
                    sources.raise_if_failed()
            if retry:
                network_open.check()
                if not after_cleanup(retry, source_cleanup_ok, pipeline_cleanup_ok,
                                     network_open.report()["closed"]):
                    raise LabError("REAL_RECONNECT_CLEANUP_UNVERIFIED")
                raise ReconnectRequired(reason)
            if stopped:
                network_open.check()
                channel.send("done")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--client-address", required=True)
    parser.add_argument("--interface", default="wlan0")
    parser.add_argument("--audio-device", required=True)
    parser.add_argument("--channel", type=int, choices=(0, 1), default=0)
    parser.add_argument("--buffer-ms", type=int, choices=BUFFER_CHOICES, default=DEFAULT_BUFFER_MS)
    parser.add_argument("--seconds", type=int, choices=PROFILES, default=15)
    parser.add_argument("--confirm-real-media", required=True, action="store_true")
    parser.add_argument("--trace-fragments", action="store_true")
    args = parser.parse_args()
    try:
        reconnects = serve(read_config(args.config), args)
        if reconnects:
            print(f"D10c RECONNECT_COMPLETE retries={reconnects} uninterrupted=false", flush=True)
            return 3
    except Exception as exc:
        # Nur feste eigene Codes (keine SDP, Zertifikate, Adressen oder Fremdtexte).
        reason = failure_reason(exc)
        print("D10c fehlgeschlagen: " + reason, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
