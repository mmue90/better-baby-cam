package io.github.mmue90.betterbabycam.prototype.core.media

import org.junit.Assert.*
import org.junit.Test

class ReceiverSdpTest {
    private val fingerprint = List(32) { "AA" }.joinToString(":")
    private val offer = """
        v=0
        a=fingerprint:sha-256 $fingerprint
        m=video 9 UDP/TLS/RTP/SAVPF 96
        a=recvonly
        a=rtpmap:96 H264/90000
        m=audio 9 UDP/TLS/RTP/SAVPF 97
        a=recvonly
        a=rtpmap:97 opus/48000/2
    """.trimIndent()
    @Test fun recognizesReceiveOnlyH264AndOpus() {
        assertEquals(ReceiverCapabilities(true,true),ReceiverSdp.inspect(offer))
    }
    @Test fun missingCodecIsNotReportedAsAvailable() {
        assertEquals(ReceiverCapabilities(false,true),ReceiverSdp.inspect(offer.replace("H264","VP8")))
    }
    @Test fun rejectsSendingPlainRtpAndCandidates() {
        for (invalid in listOf(offer.replaceFirst("a=recvonly","a=sendrecv"),
            offer.replace("UDP/TLS/RTP/SAVPF","RTP/AVP"),offer+"\na=candidate:1 1 UDP 1 192.168.1.1 9 typ host",
            offer.replace("sha-256","sha-1"),offer+"\nm=application 9 UDP/DTLS/SCTP webrtc-datachannel")) {
            assertThrows(IllegalArgumentException::class.java) { ReceiverSdp.inspect(invalid) }
        }
    }
}
