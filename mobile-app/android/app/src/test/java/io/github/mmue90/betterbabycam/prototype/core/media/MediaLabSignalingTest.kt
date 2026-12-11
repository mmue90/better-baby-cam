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
    @Test fun localAnswerPublishesOnlyConfirmedWifiUdpHostCandidates() {
        val answer = offer.replace("sendonly","recvonly")
        val own = "a=candidate:1 1 UDP 123 192.168.1.5 5000 typ host"
        val extra = listOf(
            "a=candidate:2 1 UDP 124 192.168.1.5 5001 typ host",
            "a=candidate:3 1 UDP 125 10.0.0.9 5002 typ host",
            "a=candidate:4 1 UDP 126 fe80::1 5003 typ host",
            "a=candidate:5 1 UDP 127 hidden.local 5004 typ host",
            "a=candidate:6 1 TCP 128 192.168.1.5 5005 typ host",
            "a=candidate:7 1 UDP 129 192.168.1.5 5006 typ relay",
            "a=candidate:8 1 UDP 130 192.168.1.5 5007 typ host raddr 10.0.0.9 rport 5009",
        )
        val input = answer.replace(own,own+"\n"+extra.joinToString("\n"))
        val filtered = MediaLabSignaling.localWlanAnswer(input,"192.168.1.5")
        val expected = answer.replace(own,own+"\n"+extra.first()).replace("\n","\r\n")+"\r\n"
        assertEquals(expected,filtered)
        assertEquals(IceCandidateCounts(2,2),countLocalIceCandidates(filtered,setOf("192.168.1.5")))
        MediaLabSignaling.validateSdp(filtered,"192.168.1.5","recvonly")
        // Der bisherige Validator akzeptiert fremde Kandidaten weiterhin nicht.
        assertThrows(MediaSdpException::class.java) {
            MediaLabSignaling.validateSdp(input,"192.168.1.5","recvonly")
        }
    }

    @Test fun localAnswerWithoutAllowedCandidateFailsClosed() {
        val answer = offer.replace("sendonly","recvonly")
        val invalid = answer.replace("123 192.168.1.5","123 10.0.0.9")
        assertEquals(SdpIssue.NO_WLAN_CANDIDATES,
            assertThrows(MediaSdpException::class.java) {
                MediaLabSignaling.localWlanAnswer(invalid,"192.168.1.5")
            }.issue)
    }

    @Test fun projectionNeverRewritesDefaultAddressOrWeakensSecurity() {
        val answer = offer.replace("sendonly","recvonly")
        val cases = listOf(
            SdpIssue.CONNECTION_ADDRESS to answer.replace("c=IN IP4 192.168.1.5","c=IN IP4 10.0.0.9"),
            SdpIssue.RTCP_ADDRESS to (answer+"\na=rtcp:5000 IN IP4 10.0.0.9"),
            SdpIssue.FINGERPRINT to answer.replace("sha-256","sha-1"),
            SdpIssue.MEDIA_DIRECTION to answer.replace("a=recvonly","a=sendrecv"),
            SdpIssue.INSECURE_KEYING to (answer+"\na=crypto:1 AES_CM_128_HMAC_SHA1_80 inline:fixture")
        )
        for((issue,sdp) in cases) {
            assertEquals(issue,assertThrows(MediaSdpException::class.java) {
                MediaLabSignaling.localWlanAnswer(sdp,"192.168.1.5")
            }.issue)
        }
    }

    @Test fun rejectsDuplicateAndUnexpectedMessages() {
        for(raw in listOf("""{"type":"done","type":"done"}""","""{"type":"stop"}""","""{"type":"done","sdp":"x"}"""))
            assertThrows(IllegalArgumentException::class.java) { MediaLabSignaling.decode(raw.toByteArray(),"done") }
    }
}
