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
    @Test fun answerValidationReportsExactRedactedReason() {
        val answer = offer.replace("sendonly","recvonly")
        MediaLabSignaling.validateSdp(answer,"192.168.1.5","recvonly")
        fun expect(issue: SdpIssue, sdp: String) {
            val e = assertThrows(MediaSdpException::class.java) {
                MediaLabSignaling.validateSdp(sdp,"192.168.1.5","recvonly")
            }
            assertEquals(issue,e.issue)
            assertEquals(issue.name,e.message)
        }
        expect(SdpIssue.NO_CANDIDATES,answer.lineSequence().filterNot { it.startsWith("a=candidate:") }.joinToString("\n"))
        expect(SdpIssue.CANDIDATE_MDNS,answer.replace("123 192.168.1.5","123 private-host.local"))
        expect(SdpIssue.CANDIDATE_IPV6,answer.replace("123 192.168.1.5","123 fe80::1"))
        expect(SdpIssue.CANDIDATE_ADDRESS,answer.replace("123 192.168.1.5","123 192.168.1.6"))
        expect(SdpIssue.CANDIDATE_TRANSPORT,answer.replace("UDP 123","TCP 123"))
        expect(SdpIssue.CANDIDATE_TYPE,answer.replace("typ host","typ relay"))
        expect(SdpIssue.CONNECTION_ADDRESS,answer.replace("c=IN IP4 192.168.1.5","c=IN IP4 192.168.1.6"))
        expect(SdpIssue.MEDIA_REJECTED,answer.replace("m=video 5000","m=video 0"))
        expect(SdpIssue.MEDIA_DIRECTION,answer.replace("a=recvonly","a=inactive"))
        expect(SdpIssue.RTCP_MUX,answer.replace("a=rtcp-mux",""))
        expect(SdpIssue.VIDEO_CODEC,answer.replace("H264","VP8"))
        expect(SdpIssue.AUDIO_CODEC,answer.replace("opus/48000/2","PCMU/8000"))
        expect(SdpIssue.FINGERPRINT,answer.replace("sha-256","sha-1"))
    }
    @Test fun rejectsDuplicateAndUnexpectedMessages() {
        for(raw in listOf("""{"type":"done","type":"done"}""","""{"type":"stop"}""","""{"type":"done","sdp":"x"}"""))
            assertThrows(IllegalArgumentException::class.java) { MediaLabSignaling.decode(raw.toByteArray(),"done") }
    }
}
