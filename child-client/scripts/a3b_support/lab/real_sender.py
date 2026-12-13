"""D10c: explizite reale Laborsitzung, getrennt vom synthetischen A3b-Profil."""
import argparse
import ipaddress
import json
import re
import subprocess
import threading
import time
from pathlib import Path

from babycam.media.real_media_profile import REAL_ALPN, real_caps, sender_pipeline, validate_real_sdp
from babycam.media.real_media_sources import RealSources, probe_profile
from babycam.media.webrtc_lab import LabError, Peer
from .security import authorize, read_config, tls_context
from .webrtc_sender import TlsChannel, listening_socket, local_sdp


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
                profile = probe_profile()
                print("D10c: SPS profile-level-id=" + profile, flush=True)
                channel = TlsChannel(conn)
                peer = Peer(True, sender_pipeline=sender_pipeline(profile))
                network_open = threading.Event()
                sources = None
                probes = []
                stopped = False
                ingress_lock = threading.Lock()
                ingress = {"video": 0, "audio": 0}
                try:
                    for index, kind in enumerate(("video", "audio")):
                        pad = peer.peer.get_static_pad(f"sink_{index}")
                        transceiver = pad.get_property("transceiver")
                        caps = peer.gst.Caps.from_string(real_caps(profile)[kind])
                        transceiver.set_property("codec-preferences", caps)

                        def guard(_pad, _info, media=kind):
                            if not network_open.is_set():
                                return peer.gst.PadProbeReturn.DROP
                            with ingress_lock:
                                ingress[media] += 1
                            return peer.gst.PadProbeReturn.OK

                        probe_id = pad.add_probe(
                            peer.gst.PadProbeType.BUFFER | peer.gst.PadProbeType.BUFFER_LIST, guard)
                        if not probe_id:
                            raise LabError("REAL_RTP_GATE")
                        probes.append((pad, probe_id))
                    print("D10c Phase: ICE_BIND/OFFER", flush=True)
                    peer.bind_local_ice(bind)
                    peer.start()
                    offer = local_sdp(peer.local("offer", wait_caps=False), bind, "sendonly")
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
                    sources = RealSources(peer, profile, args.audio_device,
                                          args.channel, args.buffer_ms, network_open)
                    network_open.set()
                    print("D10c: authentifiziertes READY, reale Quellen freigegeben", flush=True)
                    sources.start()
                    channel.receive("stop", 45, check)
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
                    with ingress_lock:
                        print("D10c RTP-Eingang (Buffer-/List-Ereignisse): " + json.dumps(ingress), flush=True)
                    print("D10c: Sender-Cleanup bestätigt", flush=True)
                if stopped:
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
        reason = str(exc) if isinstance(exc, LabError) and str(exc).startswith("REAL_") else type(exc).__name__
        print("D10c fehlgeschlagen: " + reason, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
