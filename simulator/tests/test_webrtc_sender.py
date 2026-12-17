"""A3b: Profilgrenzen ohne GI und native GStreamer-Laufzeit."""
import errno
import io
import os
import socket
import ssl
import unittest
from contextlib import redirect_stdout

from native_webrtc_mtls import READY_LINE, wait_sender_ready

from babycam.media.webrtc_lab import LabError
from lab.webrtc_sender import (ChannelError, RtpIngress, StageError, TlsChannel,
                               diagnostic_reason, listening_socket, local_sdp, stage)


OFFER = (
    "v=0\r\n"
    "a=fingerprint:sha-256 " + ":".join(["AB"] * 32) + "\r\n"
    "m=video 5000 UDP/TLS/RTP/SAVPF 96\r\n"
    "c=IN IP4 192.168.1.5\r\n"
    "a=sendonly\r\n"
    "a=rtcp-mux\r\n"
    "a=rtpmap:96 H264/90000\r\n"
    "a=candidate:1 1 UDP 123 192.168.1.5 5000 typ host\r\n"
    "m=audio 5000 UDP/TLS/RTP/SAVPF 97\r\n"
    "a=sendonly\r\n"
    "a=rtcp-mux\r\n"
    "a=rtpmap:97 opus/48000/2\r\n"
)


class MediaProfileTests(unittest.TestCase):
    def test_stage_redacts_foreign_error(self):
        with self.assertRaisesRegex(StageError, "^TLS_HANDSHAKE: ValueError$"):
            with stage("TLS_HANDSHAKE"):
                raise ValueError("private address or certificate")

    def test_tls_reason_is_redacted(self):
        error = ssl.SSLError("private content")
        self.assertEqual("SSL_ERROR", diagnostic_reason(error))
        error.reason = "TLSV1_ALERT_UNKNOWN_CA"
        self.assertEqual("TLSV1_ALERT_UNKNOWN_CA", diagnostic_reason(error))
        error.reason = "private content"
        self.assertEqual("SSL_ERROR", diagnostic_reason(error))
        self.assertEqual("TIMEOUT", diagnostic_reason(TimeoutError()))

    def test_rtp_ingress_counts_are_independent(self):
        ingress = RtpIngress()
        before = ingress.snapshot()
        ingress.hit("video")
        ingress.hit("audio")
        ingress.hit("video")
        ingress.hit("raw_video")
        self.assertEqual({"video": 0, "audio": 0, "raw_video": 0, "raw_audio": 0}, before)
        self.assertEqual({"video": 2, "audio": 1, "raw_video": 1, "raw_audio": 0}, ingress.snapshot())

    def test_channel_eof_is_distinguished_without_raw_data(self):
        class Closed:
            def settimeout(self, value):
                pass

            def recv(self, size):
                return b""

        with self.assertRaisesRegex(StageError, "^MEDIA_STOP: SIGNALING_EOF$"):
            with stage("MEDIA_STOP"):
                TlsChannel(Closed()).receive("stop", 1)
        self.assertEqual("CHANNEL_ERROR", diagnostic_reason(ChannelError("private content")))

    def test_runtime_tls_poll_keeps_strict_control_framing(self):
        class Connection:
            def __init__(self):
                self.timeouts = []
                self.chunks = iter((b'{"type":', b'"alive"}\n'))

            def settimeout(self, value):
                self.timeouts.append(value)

            def recv(self, size):
                return next(self.chunks)

        conn = Connection()
        ticks = []
        channel = TlsChannel(conn)
        self.assertEqual("alive", channel.receive(("alive", "stop"), 1,
                         lambda: ticks.append(1), poll_interval=0.005))
        self.assertTrue(all(0 < value <= 0.005 for value in conn.timeouts))
        self.assertGreaterEqual(len(ticks), 3)
        with self.assertRaises(ValueError):
            channel.receive("stop", 1, poll_interval=0)

    def test_native_ci_accepts_startup_phases_before_ready(self):
        reader, writer = os.pipe()
        with os.fdopen(reader, "rb", buffering=0) as stream:
            with os.fdopen(writer, "wb", buffering=0) as out:
                out.write(b"A3b Phase: CONFIG\nA3b Phase: TCP_BIND\n"
                          + READY_LINE + b"\n")
            log = io.StringIO()
            with redirect_stdout(log):
                wait_sender_ready(stream, timeout=1)
        self.assertIn("A3b Phase: TCP_BIND", log.getvalue())
        self.assertIn(READY_LINE.decode(), log.getvalue())

    def test_native_ci_does_not_confuse_phase_or_error_with_ready(self):
        reader, writer = os.pipe()
        with os.fdopen(reader, "rb", buffering=0) as stream:
            with os.fdopen(writer, "wb", buffering=0) as out:
                out.write(b"A3b Phase: TCP_BIND\nA3b fehlgeschlagen: TCP_BIND: EADDRINUSE\n"
                          + b"unexpected " + READY_LINE + b"\n")
            log = io.StringIO()
            with redirect_stdout(log), self.assertRaisesRegex(RuntimeError, "EOF vor Warteanzeige"):
                wait_sender_ready(stream, timeout=1)
        self.assertIn("EADDRINUSE", log.getvalue())

    def test_native_ci_startup_deadline_applies_to_partial_line(self):
        reader, writer = os.pipe()
        with os.fdopen(reader, "rb", buffering=0) as stream:
            with os.fdopen(writer, "wb", buffering=0) as out:
                out.write(READY_LINE)
                with redirect_stdout(io.StringIO()), self.assertRaisesRegex(RuntimeError, "Startfrist"):
                    wait_sender_ready(stream, timeout=0.1)

    def test_listener_can_restart_after_active_tcp_close(self):
        # Der Server schließt zuerst; die Gegenseite bestätigt EOF und schließt
        # ebenfalls. Der Kernel darf die alte Verbindung in TIME_WAIT halten.
        with listening_socket("127.0.0.1", 0) as listener:
            address = listener.getsockname()
            with socket.create_connection(address, timeout=2) as client:
                accepted, _ = listener.accept()
                accepted.close()
                self.assertEqual(b"", client.recv(1))
        with listening_socket(*address) as restarted:
            with socket.create_connection(address, timeout=2):
                accepted, _ = restarted.accept()
                accepted.close()

    def test_second_listener_is_rejected(self):
        with listening_socket("127.0.0.1", 0) as listener:
            with self.assertRaisesRegex(StageError, "^TCP_BIND: EADDRINUSE$"):
                with listening_socket(*listener.getsockname()):
                    self.fail("Zweiter Listener darf nicht zugelassen werden")

    def test_os_error_codes_are_redacted(self):
        for number, name in ((errno.EADDRINUSE, "EADDRINUSE"),
                             (errno.EADDRNOTAVAIL, "EADDRNOTAVAIL"),
                             (errno.EACCES, "EACCES")):
            self.assertEqual(name, diagnostic_reason(OSError(number, "private address")))
        self.assertEqual("OS_ERROR", diagnostic_reason(OSError(9999, "private content")))

    def test_local_offer(self):
        self.assertEqual(OFFER, local_sdp(OFFER, "192.168.1.5", "sendonly"))

    def test_remote_answer(self):
        answer = OFFER.replace("sendonly", "recvonly")
        self.assertEqual(answer, local_sdp(answer, "192.168.1.5", "recvonly"))

    def test_reject_other_route_direction_and_codec(self):
        for invalid in (
            OFFER.replace("192.168.1.5", "192.168.1.6"),
            OFFER.replace("UDP 123", "TCP 123"),
            OFFER.replace("typ host", "typ relay"),
            OFFER.replace("a=sendonly", "a=sendrecv"),
            OFFER.replace("H264", "VP8"),
            OFFER.replace("a=rtcp-mux", ""),
        ):
            with self.subTest():
                with self.assertRaises(LabError):
                    local_sdp(invalid, "192.168.1.5", "sendonly")


if __name__ == "__main__":
    unittest.main()
