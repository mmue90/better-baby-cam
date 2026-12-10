package io.github.mmue90.betterbabycam.prototype.core.media

import org.junit.Assert.*
import org.junit.Test

class MediaLabSignalingTest {
    private val fp = List(32) { "AA" }.joinToString(":")
    private val offer = """
        v=0
        a=fingerprint:sha-256 $fp
        m=video 5000 UDP/TLS/RTP/SAVPF 96
        c=IN IP4 192.168.1.5
        a=sendonly
        a=rtcp-mux
        a=rtpmap:96 H264/90000
        a=candidate:1 1 UDP 123 192.168.1.5 5000 typ host
        m=audio 5000 UDP/TLS/RTP/SAVPF 97
        a=sendonly
        a=rtcp-mux
        a=rtpmap:97 opus/48000/2
    """.trimIndent()
    @Test fun strictOfferAndFraming() {
        MediaLabSignaling.validateSdp(offer,"192.168.1.5","sendonly")
        assertEquals(offer,MediaLabSignaling.decode(MediaLabSignaling.encode("offer",offer).dropLast(1).toByteArray(),"offer"))
        assertNull(MediaLabSignaling.decode("""{"type":"done"}""".toByteArray(),"done"))
    }
    @Test fun rejectsOffRouteAndWrongDirection() {
        for(invalid in listOf(offer.replace("typ host","typ relay"),offer.replace("192.168.1.5","192.168.1.6"),
            offer.replace("a=sendonly","a=sendrecv"),offer.replace("UDP/TLS/RTP/SAVPF","RTP/AVP"),offer.replace("UDP 123","TCP 123"))) {
            assertThrows(IllegalArgumentException::class.java) { MediaLabSignaling.validateSdp(invalid,"192.168.1.5","sendonly") }
        }
    }
    @Test fun rejectsDuplicateAndUnexpectedMessages() {
        for(raw in listOf("""{"type":"done","type":"done"}""","""{"type":"stop"}""","""{"type":"done","sdp":"x"}"""))
            assertThrows(IllegalArgumentException::class.java) { MediaLabSignaling.decode(raw.toByteArray(),"done") }
    }
}
