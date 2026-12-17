"""A3b: einmaliger mTLS-Sender ausschließlich für synthetische D10a-Medien."""
import argparse
import errno
from contextlib import contextmanager
import ipaddress
import re
import socket
import ssl
import threading
import time

from babycam.media.webrtc_lab import LabError, Peer, decode_message, encode_message, validate_sdp

from .security import authorize, read_config, tls_context

ALPN = "babycam-media-lab/1"
LIMIT = 65536


class StageError(LabError):
    """Nur fest definierte Phase und redigierte Fehlerklasse."""


class ChannelError(LabError):
    """Feste Kanalfehler, ohne Fremdtext."""


def diagnostic_reason(exc):
    if isinstance(exc, ChannelError):
        return str(exc) if str(exc) in {"SIGNALING_EOF", "SIGNALING_TIMEOUT",
            "SIGNALING_SIZE", "PEER_NOT_CONNECTED"} else "CHANNEL_ERROR"
    if isinstance(exc, ssl.SSLCertVerificationError):
        return "CERT_VERIFY_FAILED"
    if isinstance(exc, ssl.SSLError):
        # OpenSSL-Fehlercodes nur aus einer geschlossenen Liste übernehmen.
        allowed = {"CERTIFICATE_VERIFY_FAILED", "PEER_DID_NOT_RETURN_A_CERTIFICATE",
                   "TLSV1_ALERT_UNKNOWN_CA", "SSLV3_ALERT_BAD_CERTIFICATE",
                   "SSLV3_ALERT_CERTIFICATE_EXPIRED", "TLSV1_ALERT_CERTIFICATE_REQUIRED",
                   "NO_APPLICATION_PROTOCOL", "TLSV1_ALERT_NO_APPLICATION_PROTOCOL",
                   "UNEXPECTED_EOF_WHILE_READING", "SSLV3_ALERT_HANDSHAKE_FAILURE",
                   "TLSV1_ALERT_DECRYPT_ERROR", "WRONG_VERSION_NUMBER"}
        reason = getattr(exc, "reason", None)
        return reason if reason in allowed else "SSL_ERROR"
    if isinstance(exc, TimeoutError):
        return "TIMEOUT"
    if isinstance(exc, OSError):
        # Nur feste errno-Namen, keine Adressen/Pfade oder fremde Fehlertexte.
        known = {errno.EADDRINUSE: "EADDRINUSE", errno.EADDRNOTAVAIL: "EADDRNOTAVAIL",
                 errno.EACCES: "EACCES", errno.EPERM: "EPERM",
                 errno.EMFILE: "EMFILE", errno.ENFILE: "ENFILE",
                 errno.ENOBUFS: "ENOBUFS", errno.ENOMEM: "ENOMEM",
                 errno.ECONNRESET: "ECONNRESET", errno.EPIPE: "EPIPE"}
        return known.get(exc.errno, "OS_ERROR")
    return type(exc).__name__


@contextmanager
def stage(name):
    print("A3b Phase: " + name, flush=True)
    try:
        yield
    except StageError:
        raise
    except Exception as exc:
        raise StageError(name + ": " + diagnostic_reason(exc)) from None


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

    def receive(self, kind, timeout, tick=lambda: None, *, poll_interval=0.1):
        if not 0.005 <= poll_interval <= 0.1:
            raise ValueError("Ungültiges Signaling-Pollintervall")
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            tick()
            i = self.pending.find(b"\n")
            if i >= 0:
                raw = bytes(self.pending[:i])
                del self.pending[:i+1]
                return decode_message(raw, kind)
            if len(self.pending) >= LIMIT:
                raise ChannelError("SIGNALING_SIZE")
            self.conn.settimeout(min(poll_interval, max(0.001, end-time.monotonic())))
            try:
                data = self.conn.recv(min(4096, LIMIT-len(self.pending)))
            except TimeoutError:
                continue
            if not data:
                raise ChannelError("SIGNALING_EOF")
            self.pending.extend(data)
        raise ChannelError("SIGNALING_TIMEOUT")


class RtpIngress:
    """Nur Buffer-/BufferList-Ereignisse am webrtcbin-Eingang, keine Nutzdaten.
    
    Ein Ereignis ist nicht zwingend ein RTP-Paket und kein Versandnachweis.
    """
    def __init__(self):
        self.lock = threading.Lock()
        self.counts = {"video": 0, "audio": 0, "raw_video": 0, "raw_audio": 0}

    def hit(self, media):
        with self.lock:
            self.counts[media] += 1

    def snapshot(self):
        with self.lock:
            return self.counts.copy()

    @contextmanager
    def attached(self, peer):
        probes = []
        try:
            # Feste Reihenfolge aus SENDER_PIPELINE: video, audio.
            pads = [(peer.peer.get_static_pad(f"sink_{i}"), media)
                    for i, media in enumerate(("video", "audio"))]
            for media in ("video", "audio"):
                queue = peer.pipeline.get_by_name(media + "_live_queue")
                pads.append((queue.get_static_pad("src") if queue is not None else None, "raw_" + media))
            for pad, media in pads:
                if pad is None:
                    raise LabError("RTP-Diagnosepad fehlt")

                def count(_pad, _info, name):
                    self.hit(name)
                    return peer.gst.PadProbeReturn.OK

                token = pad.add_probe(
                    peer.gst.PadProbeType.BUFFER | peer.gst.PadProbeType.BUFFER_LIST,
                    count, media,
                )
                if not token:
                    raise LabError("RTP-Diagnoseprobe fehlt")
                probes.append((pad, token))
            yield
        finally:
            # Probes vor Peer-Cleanup entfernen; keine Buffer behalten.
            for pad, token in probes:
                pad.remove_probe(token)

    def report(self, baseline, started):
        end = self.snapshot()
        elapsed = time.monotonic() - started
        print("A3b RTP-Eingang seit CONNECTED: "
              f"video={end['video']-baseline['video']} audio={end['audio']-baseline['audio']} "
              "(Buffer-/List-Ereignisse, kein Versandnachweis)", flush=True)
        print(f"A3b Rohdaten nach Queue seit CONNECTED: "
              f"video={end['raw_video']-baseline['raw_video']} "
              f"audio={end['raw_audio']-baseline['raw_audio']} dauer={elapsed:.3f}s "
              "(Buffer-/List-Ereignisse)", flush=True)


@contextmanager
def listening_socket(bind, port):
    """Erneuter Start nach TCP-Abbau, ohne zweiten aktiven Listener zuzulassen."""
    with stage("TCP_SOCKET"):
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    with listener:
        with stage("TCP_REUSEADDR"):
            # Linux: Wiederbindung trotz TIME_WAIT ermöglichen. Kein SO_REUSEPORT.
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        with stage("TCP_BIND"):
            listener.bind((bind, port))
        with stage("TCP_LISTEN"):
            listener.listen(1)
            listener.settimeout(60)
        yield listener


def serve(config, client_address):
    bind = config["bind_address"]
    for address in (bind, client_address):
        ip = ipaddress.IPv4Address(address)
        if not any(ip in ipaddress.IPv4Network(net) for net in
                   ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16")):
            raise LabError("Nur private lokale IPv4-Adressen")
    with stage("TLS_CONTEXT"):
        context = tls_context(config)
        context.set_alpn_protocols([ALPN])
    with listening_socket(bind, config["port"]) as listener:
        print("A3b: warte auf einen provisionierten Labor-Empfänger", flush=True)
        with stage("TCP_ACCEPT"):
            raw, remote = listener.accept()
        with raw:
            if remote[0] != client_address:
                raise StageError("CLIENT_ADDRESS: Smartphone-IP stimmt nicht mit Startparameter überein")
            print("A3b: Client-Adresse bestätigt", flush=True)
            raw.settimeout(5)
            with stage("TLS_HANDSHAKE"):
                conn = context.wrap_socket(raw, server_side=True)
            with conn:
                if conn.selected_alpn_protocol() != ALPN:
                    raise StageError("ALPN: Medienlaborprofil fehlt oder weicht ab")
                with stage("CLIENT_PIN"):
                    authorize(conn.getpeercert(binary_form=True), config["allowed_clients"])
                print("A3b: mTLS, ALPN und Client-Pin auf Senderseite bestätigt", flush=True)
                channel = TlsChannel(conn)
                # Erst nach gegenseitigem TLS-/Pin-Nachweis native Pipeline erzeugen.
                with stage("PIPELINE"):
                    peer = Peer(True)
                try:
                    ingress = RtpIngress()
                    with ingress.attached(peer):
                        with stage("ICE_BIND"):
                            normalized = peer.bind_local_ice(bind)
                            print("A3b ICE-Ownership: " +
                                  ("floating korrigiert" if normalized else "bereits normal"),
                                  flush=True)
                        with stage("OFFER"):
                            peer.start()
                            offer = local_sdp(peer.local("offer"), bind, "sendonly")
                            channel.send("offer", offer)
                        with stage("ANSWER"):
                            answer = local_sdp(channel.receive("answer", 30, peer.tick), client_address, "recvonly")
                            peer.remote("answer", answer)
                        with stage("ICE_DTLS"):
                            peer.wait(peer.connected, 15, "Sender nicht CONNECTED")
                        print("A3b: DTLS/ICE verbunden (synthetische Medien)", flush=True)
                        started = time.monotonic()
                        baseline = ingress.snapshot()

                        def check():
                            peer.tick()
                            if not peer.connected():
                                raise ChannelError("PEER_NOT_CONNECTED")

                        try:
                            with stage("MEDIA_STOP"):
                                channel.receive("stop", 45, check)
                        finally:
                            ingress.report(baseline, started)
                finally:
                    with stage("CLEANUP"):
                        peer.close()
                with stage("DONE"):
                    channel.send("done")
    print("A3b: Sender-Cleanup bestätigt", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--client-address", required=True)
    args = parser.parse_args()
    try:
        with stage("CONFIG"):
            config = read_config(args.config)
        serve(config, args.client_address)
    except Exception as exc:
        # StageError enthält ausschließlich eigene feste Diagnosecodes.
        # Keine Zertifikate, Adressen, SDP, ICE-Credentials oder Fremdfehler ausgeben.
        reason = str(exc) if isinstance(exc, StageError) else diagnostic_reason(exc)
        print("A3b fehlgeschlagen: " + reason, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
