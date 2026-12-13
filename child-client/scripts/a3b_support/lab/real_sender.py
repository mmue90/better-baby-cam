"""D10c: explizite reale Laborsitzung, getrennt vom synthetischen A3b-Profil."""
import argparse
import ipaddress
import json
import re
import subprocess
import time
from pathlib import Path

from babycam.media.real_media_profile import REAL_ALPN, sender_pipeline, validate_real_sdp
from babycam.media.real_media_sources import (RealSources, pipeline_running_time, prime_rtp,
                                             probe_audio_prime, probe_video_prime)
from babycam.media.real_rtp_gate import MAX_GROUP, RealRtpGate
from babycam.media.webrtc_lab import LabError, Peer
from .security import authorize, read_config, tls_context
from .webrtc_sender import ChannelError, TlsChannel, diagnostic_reason, listening_socket, local_sdp


def check_route(bind, client, interface):
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,15}", interface) or interface.startswith("-"):
        raise LabError("REAL_INTERFACE")
    path = Path("/sys/class/net") / interface
    if not ((path / "wireless").is_dir() or (path / "phy80211").exists()):
        raise LabError("REAL_INTERFACE_NOT_WIFI")
    rows = json.loads(subprocess.check_output(
        ["ip", "-j", "-4", "route", "get", client], text=True, timeout=1))
    if (len(rows) != 1 or rows[0].get("dev") != interface or rows[0].get("gateway")
            or rows[0].get("prefsrc", rows[0].get("src")) != bind):
        raise LabError("REAL_ROUTE_CHANGED")


def serve(config, args):
    bind, client = config["bind_address"], args.client_address
    networks = [ipaddress.ip_network(n) for n in
                ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16")]
    if bind == client or not all(any(ipaddress.IPv4Address(x) in n for n in networks)
                                 for x in (bind, client)):
        raise LabError("REAL_PRIVATE_ADDRESSES")
    check_route(bind, client, args.interface)
    context = tls_context(config)
    context.set_alpn_protocols([REAL_ALPN])
    with listening_socket(bind, config["port"]) as listener:
        print("D10c: warte auf expliziten realen Labor-Empfänger", flush=True)
        raw, remote = listener.accept()
        with raw:
            if remote[0] != client:
                raise LabError("REAL_CLIENT_ADDRESS")
            raw.settimeout(5)
            with context.wrap_socket(raw, server_side=True) as conn:
                if conn.selected_alpn_protocol() != REAL_ALPN:
                    raise LabError("REAL_ALPN")
                authorize(conn.getpeercert(binary_form=True), config["allowed_clients"])
                check_route(bind, client, args.interface)
                print("D10c: mTLS, ALPN, Client-Pin bestätigt; lokaler SPS-Test", flush=True)
                profile, video_prime = probe_video_prime()
                audio_prime = probe_audio_prime()
                print("D10c: SPS profile-level-id=" + profile, flush=True)
                channel = TlsChannel(conn)
                peer = Peer(True, sender_pipeline=sender_pipeline(profile))
                network_open = RealRtpGate()
                sources = None
                probes = []
                stopped = False
                try:
                    for index, kind in enumerate(("video", "audio")):
                        pad = peer.peer.get_static_pad(f"sink_{index}")
                        # CAPS/Segment-Events passieren; nur RTP-Buffer/List prüfen.
                        def guard(_pad, info, media=kind):
                            try:
                                if info.type & peer.gst.PadProbeType.BUFFER_LIST:
                                    buffers = info.get_buffer_list()
                                    if not 1 <= buffers.length() <= MAX_GROUP:
                                        raise LabError("REAL_RTP_GATE_GROUP")
                                    packets = [(int(buffers.get(i).pts),
                                                buffers.get(i).extract_dup(0, 12))
                                               for i in range(buffers.length())]
                                else:
                                    buffer = info.get_buffer()
                                    packets = [(int(buffer.pts), buffer.extract_dup(0, 12))]
                                if network_open.admit(media, packets):
                                    return peer.gst.PadProbeReturn.OK
                            except Exception:
                                network_open.fail()
                            return peer.gst.PadProbeReturn.DROP

                        probe_id = pad.add_probe(
                            peer.gst.PadProbeType.BUFFER | peer.gst.PadProbeType.BUFFER_LIST, guard)
                        if not probe_id:
                            raise LabError("REAL_RTP_GATE")
                        probes.append((pad, probe_id))
                    print("D10c Phase: ICE_BIND/RTP_PRIME", flush=True)
                    peer.bind_local_ice(bind)
                    peer.start()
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
                    print("D10c Phase: ICE_DTLS", flush=True)
                    peer.wait(peer.connected, 15, "REAL_NOT_CONNECTED")
                    last_route_check = 0.0

                    def check():
                        nonlocal last_route_check
                        peer.tick()
                        network_open.check()
                        if not peer.connected():
                            network_open.clear()
                            raise LabError("REAL_PEER_LOST")
                        now = time.monotonic()
                        if now - last_route_check >= 0.5:
                            check_route(bind, client, args.interface)
                            last_route_check = now
                        if sources is not None:
                            sources.check()

                    # Android bestätigt das ausgewählte direkte DTLS/ICE-Paar vor Medienstart.
                    print("D10c Phase: READY", flush=True)
                    channel.receive("ready", 8, check)
                    check_route(bind, client, args.interface)
                    # Neue Encoder/PCM-Aufnahme erst nach authentifiziertem READY.
                    # Pipeline-Running-Time trennt sie dauerhaft vom Vorlauf PTS=0.
                    pts_offset = pipeline_running_time(peer)
                    sources = RealSources(peer, profile, args.audio_device,
                                          args.channel, args.buffer_ms, network_open, pts_offset)
                    network_open.open(pts_offset)
                    print("D10c: authentifiziertes READY, reale Quellen freigegeben", flush=True)
                    sources.start()
                    channel.receive("stop", 45, check)
                    network_open.check()
                    stopped = True
                finally:
                    if sources is not None:
                        sources.stop.set()
                    network_open.clear()
                    try:
                        if sources is not None:
                            sources.close()
                    finally:
                        # Keine native Pipeline parallel zu einem noch laufenden Producer abbauen.
                        if sources is None or not any(w.is_alive() for w in sources.workers):
                            peer.close()
                            for pad, probe_id in probes:
                                pad.remove_probe(probe_id)
                    print("D10c RTP-Gate: " + json.dumps(network_open.report()), flush=True)
                    print("D10c: Sender-Cleanup bestätigt", flush=True)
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
    parser.add_argument("--buffer-ms", type=int, choices=(80, 160, 240), default=80)
    parser.add_argument("--confirm-real-media", required=True, action="store_true")
    args = parser.parse_args()
    try:
        serve(read_config(args.config), args)
    except Exception as exc:
        # Nur feste eigene Codes (keine SDP, Zertifikate, Adressen oder Fremdtexte).
        reason = (diagnostic_reason(exc) if isinstance(exc, ChannelError)
                  else str(exc) if isinstance(exc, LabError) and str(exc).startswith("REAL_")
                  else type(exc).__name__)
        print("D10c fehlgeschlagen: " + reason, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
