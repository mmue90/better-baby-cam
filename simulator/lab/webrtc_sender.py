"""A3b: einmaliger mTLS-Sender ausschließlich für synthetische D10a-Medien."""
import argparse
import ipaddress
import re
import socket
import ssl
import time

from babycam.media.webrtc_lab import LabError, Peer, decode_message, encode_message, validate_sdp

from .security import authorize, read_config, tls_context

ALPN = "babycam-media-lab/1"
LIMIT = 65536


def local_sdp(sdp, address, direction):
    """Enges IPv4-/UDP-Hostprofil; keine fremden Routen oder Sende-Richtung."""
    validate_sdp(sdp)
    lines = sdp.splitlines()
    sections = [i for i, line in enumerate(lines) if line.startswith("m=")]
    fingerprints = [line for line in lines if line.startswith("a=fingerprint:")]
    if len({line.lower() for line in fingerprints}) != 1:
        raise LabError("Mehrdeutiger DTLS-Fingerprint")
    for line in lines:
        if line.startswith("a=candidate:"):
            f = line.split()
            if (len(f) < 8 or f[1] != "1" or f[2].lower() != "udp"
                    or f[4] != address or not re.fullmatch(r"[0-9]{1,5}", f[5])
                    or not 1 <= int(f[5]) <= 65535 or f[6:8] != ["typ", "host"]):
                raise LabError("ICE-Kandidat außerhalb des Laborprofils")
        elif line.startswith("c="):
            if line not in (f"c=IN IP4 {address}", "c=IN IP4 0.0.0.0"):
                raise LabError("SDP-Verbindungsadresse nicht zulässig")
        elif line.startswith("a=rtcp:"):
            fields = line.split()
            if len(fields) != 1 and fields[1:] not in (["IN", "IP4", address], ["IN", "IP4", "0.0.0.0"]):
                raise LabError("RTCP-Adresse nicht zulässig")
    if len([line for line in lines if line.startswith("a=candidate:")]) > 16:
        raise LabError("Zu viele ICE-Kandidaten")
    for index, start in enumerate(sections):
        part = lines[start:sections[index+1] if index+1 < len(sections) else len(lines)]
        if (part[0].split()[1] == "0" and "a=bundle-only" not in part or
                part.count("a=" + direction) != 1 or
                any(line in ("a=sendrecv", "a=inactive", "a=" + ("recvonly" if direction == "sendonly" else "sendonly")) for line in part)
                or "a=rtcp-mux" not in part):
            raise LabError("Medienrichtung/RTCP ungültig")
        payloads = part[0].split()[3:]
        codec = "h264/90000" if part[0].startswith("m=video") else "opus/48000"
        matches = [line for line in part if line.startswith("a=rtpmap:") and
                   len(line.split()) == 2 and line.split()[0].split(":")[1] in payloads and
                   line.split()[-1].lower() in (codec, codec + "/2")]
        if not matches:
            raise LabError("Erwarteter Codec fehlt")
    return sdp


class TlsChannel:
    """Einzelne begrenzte JSON-Zeile, absolute Frist auch bei Teilpaketen."""
    def __init__(self, conn):
        self.conn = conn
        self.pending = bytearray()

    def send(self, kind, sdp=None):
        self.conn.settimeout(3)
        self.conn.sendall(encode_message(kind, sdp))

    def receive(self, kind, timeout, tick=lambda: None):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            tick()
            i = self.pending.find(b"\n")
            if i >= 0:
                raw = bytes(self.pending[:i])
                del self.pending[:i+1]
                return decode_message(raw, kind)
            if len(self.pending) >= LIMIT:
                raise LabError("Signaling-Zeile zu groß")
            self.conn.settimeout(min(0.1, max(0.001, end-time.monotonic())))
            try:
                data = self.conn.recv(min(4096, LIMIT-len(self.pending)))
            except TimeoutError:
                continue
            if not data:
                raise LabError("Signaling beendet")
            self.pending.extend(data)
        raise LabError("Signaling-Frist")


def serve(config, client_address):
    bind = config["bind_address"]
    for address in (bind, client_address):
        ip = ipaddress.IPv4Address(address)
        if not any(ip in ipaddress.IPv4Network(net) for net in
                   ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16")):
            raise LabError("Nur private lokale IPv4-Adressen")
    context = tls_context(config)
    context.set_alpn_protocols([ALPN])
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind((bind, config["port"]))
        listener.listen(1)
        listener.settimeout(60)
        print("A3b: warte auf einen provisionierten Labor-Empfänger", flush=True)
        raw, remote = listener.accept()
        with raw:
            if remote[0] != client_address:
                raise LabError("Unerwartete Client-Adresse")
            raw.settimeout(5)
            with context.wrap_socket(raw, server_side=True) as conn:
                if conn.selected_alpn_protocol() != ALPN:
                    raise LabError("Falsches Medienlaborprofil")
                authorize(conn.getpeercert(binary_form=True), config["allowed_clients"])
                channel = TlsChannel(conn)
                # Erst nach gegenseitigem TLS-/Pin-Nachweis native Pipeline erzeugen.
                peer = Peer(True)
                try:
                    ice = peer.peer.get_property("ice-agent")
                    ice.set_property("ice-tcp", False)
                    if not ice.emit("add-local-ip-address", bind):
                        raise LabError("ICE-Adressbindung nicht bestätigt")
                    peer.start()
                    offer = local_sdp(peer.local("offer"), bind, "sendonly")
                    channel.send("offer", offer)
                    answer = local_sdp(channel.receive("answer", 30, peer.tick), client_address, "recvonly")
                    peer.remote("answer", answer)
                    peer.wait(peer.connected, 15, "Sender nicht CONNECTED")
                    print("A3b: DTLS/ICE verbunden (synthetische Medien)", flush=True)

                    def check():
                        peer.tick()
                        if not peer.connected():
                            raise LabError("Medienverbindung unterbrochen")

                    channel.receive("stop", 45, check)
                finally:
                    peer.close()
                channel.send("done")
    print("A3b: Sender-Cleanup bestätigt", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--client-address", required=True)
    args = parser.parse_args()
    try:
        serve(read_config(args.config), args.client_address)
    except Exception as exc:
        # Keine Zertifikate, Adressen, SDP, ICE-Credentials oder Fremdfehler ausgeben.
        print("A3b fehlgeschlagen: " + type(exc).__name__, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
