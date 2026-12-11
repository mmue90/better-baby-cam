"""A3b: Profilgrenzen ohne GI und native GStreamer-Laufzeit."""
import ssl
import unittest

from babycam.media.webrtc_lab import LabError
from lab.webrtc_sender import StageError, diagnostic_reason, local_sdp, stage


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
