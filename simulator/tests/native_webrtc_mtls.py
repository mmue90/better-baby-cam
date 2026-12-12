"""Native A3b-Interop: mTLS/ALPN + echte synthetische DTLS-SRTP-Medien."""
import ipaddress
import json
import os
import re
import select
import socket
import ssl
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.serialization import pkcs12

from babycam.media.webrtc_lab import Peer
from lab.pki import generate
from lab.security import pin
from lab.webrtc_sender import ALPN, TlsChannel, local_sdp


READY_LINE = b"A3b: warte auf einen provisionierten Labor-Empf\xc3\xa4nger"
STARTUP_LOG_LIMIT = 16384


def wait_sender_ready(stream, timeout=15):
    """Warte auf die genaue Bereitschaftsmeldung, nicht auf die erste Logzeile."""
    deadline = time.monotonic() + timeout
    output = bytearray()
    try:
        # Binärer, ungepufferter Subprozess-Pipe: select prüft dieselbe
        # Datenquelle wie os.read. Auch Teilzeilen haben eine absolute Frist.
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not select.select([stream], [], [], remaining)[0]:
                raise RuntimeError("Sender nicht bereit: Startfrist")
            chunk = os.read(stream.fileno(), min(4096, STARTUP_LOG_LIMIT - len(output)))
            if not chunk:
                raise RuntimeError("Sender nicht bereit: EOF vor Warteanzeige")
            output.extend(chunk)
            # Nur vollständige Zeilen auswerten. Vorherige Phasen sind kein Fehler.
            if READY_LINE in bytes(output).split(b"\n")[:-1]:
                return
            if len(output) >= STARTUP_LOG_LIMIT:
                raise RuntimeError("Sender nicht bereit: Startlog-Limit")
    finally:
        # Der eigene Sender gibt nur redigierte Phasen-/Fehlertexte aus.
        # Bereits konsumierte Zeilen auch bei Fehlschlag für CI erhalten.
        print(output.decode("utf-8", errors="replace"), end="", flush=True)


def main():
    address = str(ipaddress.IPv4Address(os.environ["BABYCAM_NATIVE_LAB_IP"]))
    with tempfile.TemporaryDirectory(prefix="babycam-native-mtls-") as directory:
        root = Path(directory)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind((address, 0))
            port = probe.getsockname()[1]
        pki = root / "pki"
        password = b"temporary-native-ci-only-password"
        generate(pki, address, port, 1, [password], password, False)
        client = pki / "client-1"
        key, cert, _ = pkcs12.load_key_and_certificates(
            (client / "client.p12").read_bytes(), password
        )
        keyfile = root / "client.key"
        keyfile.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                            serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        keyfile.chmod(0o600)
        certfile = root / "client.pem"
        certfile.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        manifest = json.loads((client / "peers.json").read_text())
        expected = manifest["servers"][0]
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version = context.maximum_version = ssl.TLSVersion.TLSv1_3
        context.load_verify_locations(cafile=str(client / "ca.pem"))
        context.load_cert_chain(str(certfile), str(keyfile))
        context.set_alpn_protocols([ALPN])
        proc = subprocess.Popen([sys.executable, "-m", "lab.webrtc_sender",
            "--config", str(pki / "server-1/config.json"), "--client-address", address],
            stdout=subprocess.PIPE, bufsize=0)
        peer = None
        try:
            wait_sender_ready(proc.stdout)
            with socket.create_connection((address, port), timeout=5) as raw:
                with context.wrap_socket(raw, server_hostname=expected["dns_name"]) as conn:
                    from cryptography import x509
                    assert conn.selected_alpn_protocol() == ALPN
                    assert pin(x509.load_der_x509_certificate(conn.getpeercert(binary_form=True))) == expected["spki_sha256"]
                    channel = TlsChannel(conn)
                    offer = local_sdp(channel.receive("offer", 30), address, "sendonly")
                    peer = Peer(False)
                    ice = peer.peer.get_property("ice-agent")
                    ice.set_property("ice-tcp", False)
                    assert ice.emit("add-local-ip-address", address)
                    peer.start()
                    peer.remote("offer", offer)
                    answer = local_sdp(peer.local("answer"), address, "recvonly")
                    channel.send("answer", answer)
                    peer.wait(peer.connected, 15, "Empfänger nicht CONNECTED")
                    peer.wait(lambda: all(peer.counts.values()), 8, "Medien fehlen")
                    with peer.lock:
                        before = peer.counts.copy()
                    start = time.monotonic()
                    while time.monotonic()-start < 5:
                        peer.tick()
                        assert peer.connected()
                        time.sleep(0.02)
                    elapsed = time.monotonic()-start
                    with peer.lock:
                        frames = peer.counts["video"]-before["video"]
                        samples = peer.counts["audio"]-before["audio"]
                    assert 20 <= frames/elapsed <= 30
                    assert 40000 <= samples/elapsed <= 56000
                    channel.send("stop")
                    channel.receive("done", 10)
                    assert proc.wait(timeout=5) == 0
                    sender_log = proc.stdout.read().decode('utf-8', errors='replace')
                    print(sender_log)
                    ingress = re.search(r"A3b RTP-Eingang seit CONNECTED: video=(\d+) audio=(\d+)", sender_log)
                    assert ingress and all(int(v) > 0 for v in ingress.groups())
                    raw_counts = re.search(
                        r"A3b Rohdaten nach Queue seit CONNECTED: video=(\d+) audio=(\d+) dauer=([0-9.]+)s",
                        sender_log)
                    assert raw_counts
                    raw_video, raw_audio, raw_seconds = map(float, raw_counts.groups())
                    assert raw_seconds > 0 and raw_audio > 0
                    assert 20 <= raw_video / raw_seconds <= 30
                    print(json.dumps({"synthetic_only": True, "mtls": True,
                        "video_fps": round(frames/elapsed, 2),
                        "audio_samples_per_second": round(samples/elapsed, 2)}))
        finally:
            try:
                if peer is not None:
                    peer.close()
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=3)
                if proc.stdout:
                    # Nur feste Phasenmeldungen des eigenen Senders, keine SDP.
                    print(proc.stdout.read().decode('utf-8', errors='replace'))
                    proc.stdout.close()


if __name__ == "__main__":
    main()
