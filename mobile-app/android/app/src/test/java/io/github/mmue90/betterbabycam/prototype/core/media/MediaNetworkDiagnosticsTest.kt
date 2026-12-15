package io.github.mmue90.betterbabycam.prototype.core.media

import org.junit.Assert.*
import org.junit.Test
import org.webrtc.RTCStats

class MediaNetworkDiagnosticsTest {
    @Test fun ringRetainsLastThirtySecondsAndFreezes() {
        var time = 0L
        val diag = MediaNetworkDiagnostics({ time },0L)
        for(i in 0..45) {
            time = i*1000L
            diag.event("alive_write_completed")
        }
        diag.finish()
        diag.event("late")
        val text = diag.text()
        assertTrue(text.contains("t=15000ms"))
        assertTrue(text.contains("t=45000ms"))
        assertFalse(text.contains("t=14000ms"))
        assertFalse(text.contains("late"))
    }

    @Test fun wifiChangesAreCountedWithoutExportingMac() {
        val diag = MediaNetworkDiagnostics({ 0L },0L)
        diag.wifiSample("connected","00:11:22:33:44:55",-55,2412,72,72,true)
        diag.wifiSample("connected","02:00:00:00:00:00",-55,2412,72,72,true)
        diag.wifiSample("connected","00:11:22:33:44:66",-60,2437,54,54,true)
        val text = diag.text()
        assertTrue(text.contains("ap_visible=false"))
        assertTrue(text.contains("ap_changes=1"))
        assertFalse(text.contains("00:11:22"))
    }

    @Test fun inboundCountersRemainSeparateAndRawStatsAreNotExported() {
        val diag = MediaNetworkDiagnostics({ 0L },0L)
        val codec = RTCStats(0L,"codec","private_codec",mapOf("mimeType" to "video/H264"))
        val inbound = RTCStats(0L,"inbound-rtp","private_inbound",mapOf(
            "codecId" to "private_codec","packetsReceived" to 123L,
            "framesReceived" to 9L,"framesDecoded" to 8L,"address" to "private_address"))
        diag.stats(mapOf("private_codec" to codec,"private_inbound" to inbound),7,12,100,false)
        val text = diag.text()
        assertTrue(text.contains("packetsReceived=123.0"))
        assertTrue(text.contains("framesReceived=9.0"))
        assertTrue(text.contains("framesDecoded=8.0"))
        assertTrue(text.contains("sink=7"))
        assertFalse(text.contains("private"))
    }
}
