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
    @Test fun distinguishesPairFailuresWithoutPrintingAddresses() {
        fun expect(issue: MediaStatsIssue,stats: Map<String,RTCStats>) {
            val e = assertThrows(MediaStatsException::class.java) {
                MediaProgress.from(stats,"192.168.1.6","192.168.1.5")
            }
            assertEquals(issue,e.issue)
            assertEquals(issue.name,e.message)
        }
        expect(MediaStatsIssue.NO_SELECTED_PAIR,report().filterKeys { it!="t" })
        expect(MediaStatsIssue.PAIR_MISSING,report().filterKeys { it!="p" })
        expect(MediaStatsIssue.REMOTE_CANDIDATE_MISSING,report().filterKeys { it!="r" })
        expect(MediaStatsIssue.REMOTE_CANDIDATE_ADDRESS,report(remote="192.168.1.7"))
        expect(MediaStatsIssue.DTLS_NOT_CONNECTED,report(dtls="connecting"))
    }

    @Test fun countsRawInboundEvenWithoutRecognizedCodec() {
        val raw = report().toMutableMap()
        raw["v"] = stat("v","inbound-rtp","kind" to "video","packetsReceived" to 10L,
            "framesReceived" to 2L,"framesDecoded" to 0L,"codecId" to "private-id")
        val diagnostic = MediaProgress.diagnostic(raw)
        assertTrue(diagnostic.contains("Video-Streams=1, H264=0, Video-RTP=10, Frames empfangen=2, dekodiert=0"))
        assertTrue(diagnostic.contains("Opus=1, Audio-RTP=750, Samples=720000"))
        assertTrue(diagnostic.contains("verdeckte Samples=?, Audioenergie=?"))
        raw["a"] = stat("a","inbound-rtp","codecId" to "o","concealedSamples" to 12L,
            "totalAudioEnergy" to 0.125)
        assertTrue(MediaProgress.diagnostic(raw).contains("verdeckte Samples=12, Audioenergie=0,125000"))
        assertFalse(diagnostic.contains("private-id"))
        assertFalse(diagnostic.contains("192.168."))
        assertTrue(MediaProgress.diagnostic(report()).contains("Video-RTP=?"))
    }

    @Test fun distinguishesMissingPathsAndRateFailures() {
        assertEquals(listOf("H264-Frames","Video-Sink","Opus-Samples","Opus-RTP"),MediaProgress(0,0,0).missing(0))
        assertEquals(listOf("Video-Sink"),MediaProgress(1,1,1).missing(0))
        assertTrue(MediaProgress(1,1,1).missing(1).isEmpty())
        assertEquals(MediaStatsIssue.COUNTERS_REGRESSED,assertThrows(MediaStatsException::class.java) {
            MediaProgress(0,1,1).checkAfter(MediaProgress(1,1,1))
        }.issue)
        MediaRates(25.0,25.0,48000.0,50.0).check()
        for((issue,rates) in listOf(
            MediaStatsIssue.VIDEO_RATE to MediaRates(0.0,25.0,48000.0,50.0),
            MediaStatsIssue.VIDEO_SINK_RATE to MediaRates(25.0,0.0,48000.0,50.0),
            MediaStatsIssue.AUDIO_SAMPLE_RATE to MediaRates(25.0,25.0,0.0,50.0),
            MediaStatsIssue.AUDIO_PACKET_RATE to MediaRates(25.0,25.0,48000.0,0.0)
        )) assertEquals(issue,assertThrows(MediaStatsException::class.java) { rates.check() }.issue)
    }

    @Test fun rejectsWrongRouteOrUnconfirmedDtls() {
        for(stats in listOf(report(remote="192.168.1.7"),report(dtls="connecting"),report().filterKeys { it!="t" })) {
            assertThrows(IllegalArgumentException::class.java) { MediaProgress.from(stats,"192.168.1.6","192.168.1.5") }
        }
    }
}
