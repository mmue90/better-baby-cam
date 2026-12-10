package io.github.mmue90.betterbabycam.prototype.core.media

import org.junit.Assert.*
import org.junit.Test
import org.webrtc.RTCStats

class MediaProgressTest {
    private fun stat(id: String,type: String,vararg fields: Pair<String,Any>) =
        RTCStats(1L,type,id,mapOf(*fields))
    private fun report(remote: String = "192.168.1.5",dtls: String = "connected") = listOf(
        stat("t","transport","selectedCandidatePairId" to "p","dtlsState" to dtls),
        stat("p","candidate-pair","state" to "succeeded","localCandidateId" to "l","remoteCandidateId" to "r"),
        stat("l","local-candidate","candidateType" to "host","protocol" to "udp","address" to "192.168.1.6"),
        stat("r","remote-candidate","candidateType" to "host","protocol" to "udp","address" to remote),
        stat("h","codec","mimeType" to "video/H264"),
        stat("o","codec","mimeType" to "audio/opus"),
        stat("v","inbound-rtp","codecId" to "h","framesDecoded" to 375L),
        stat("a","inbound-rtp","codecId" to "o","totalSamplesReceived" to 720000L,"packetsReceived" to 750L)
    ).associateBy { it.id }
    @Test fun requiresActualCodecProgressAndSelectedPair() {
        assertEquals(MediaProgress(375,720000,750),MediaProgress.from(report(),"192.168.1.6","192.168.1.5"))
        assertEquals(MediaProgress(0,0,0),MediaProgress.from(report().filterKeys { it !in listOf("v","a") },"192.168.1.6","192.168.1.5"))
    }
    @Test fun rejectsWrongRouteOrUnconfirmedDtls() {
        for(stats in listOf(report(remote="192.168.1.7"),report(dtls="connecting"),report().filterKeys { it!="t" })) {
            assertThrows(IllegalArgumentException::class.java) { MediaProgress.from(stats,"192.168.1.6","192.168.1.5") }
        }
    }
}
