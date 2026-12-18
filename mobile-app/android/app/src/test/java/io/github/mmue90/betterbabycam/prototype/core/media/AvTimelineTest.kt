package io.github.mmue90.betterbabycam.prototype.core.media

import org.junit.Assert.*
import org.junit.Test

class AvTimelineTest {
    @Test fun av2ControlAndArrival() {
        assertEquals(50, av2PacketLimit(50, false, 60))
        assertEquals(12, av2PacketLimit(50, true, 60))
        assertTrue(runCatching { av2PacketLimit(50, true, 15) }.isFailure)
        assertTrue(runCatching { av2PacketLimit(10, true, 60) }.isFailure)
        val trace = AvTimeline()
        fun sample(t: Long, id: Int) = trace.sample(t, mapOf("a" to mapOf(
            "kind" to "audio", "ssrc" to id, "packetsReceived" to 10,
            "reportMs" to 12345678L+t, "lastPacketReceivedTimestamp" to 12345600L,
            "concealedSamples" to t)), 1)
        sample(0, 1)
        sample(1000, 1)
        sample(2000, 2)
        val lines = trace.text().trim().lines()
        assertTrue(lines[1].contains("last_arrival_age_ms=1078.00"))
        assertTrue(lines[1].contains("packets_delta=0"))
        assertTrue(lines[1].contains("concealed_samples=1000"))
        assertTrue(lines[2].contains("packets_delta=?"))
        assertFalse(trace.text().contains("123456"))
    }

    @Test fun playoutAndCorrectionsAreIntervalValues() {
        val trace = AvTimeline()
        fun sample(t: Long, n: Int) = trace.sample(t, mapOf(
            "a" to mapOf("kind" to "audio", "insertedSamplesForDeceleration" to n,
                "removedSamplesForAcceleration" to 2*n, "estimatedPlayoutTimestamp" to t+1),
            "p" to mapOf("kind" to "playout", "totalSamplesCount" to 100*n,
                "totalPlayoutDelay" to 4.0*n)
        ), 1)
        sample(0, 1)
        sample(1000, 3)
        sample(2000, 0)
        val rows = trace.text().trim().lines()
        assertTrue(rows[1].contains("inserted_samples=2 removed_samples=4"))
        assertTrue(rows[1].contains("device_playout_ms=40.00"))
        assertTrue(rows[1].contains("playout_step_ms=1000.00"))
        assertTrue(rows[2].contains("device_playout_ms=?"))
        assertTrue(rows[2].contains("inserted_samples=?"))
    }

    @Test fun renderProgressUsesActualCallbacks() {
        var time = 0L
        val gate = LabMediaFreshness { time }
        gate.begin(MediaProgress(1,1,1))
        assertNull(gate.renderProgress().second)
        time = 15L
        gate.rendered()
        time = 41L
        val trace = AvTimeline()
        trace.sample(time,emptyMap(),1,gate.renderProgress())
        assertTrue(trace.text().contains("render_callbacks=1 render_age_ms=26"))
    }

    @Test fun intervalsAreBoundedAndResetSafe() {
        val trace = AvTimeline()
        fun sample(t: Long, n: Int, id: Int = 1) = trace.sample(t,mapOf(
            "private" to mapOf("kind" to "audio","ssrc" to id,"jitterBufferDelay" to n*0.1,
                "jitterBufferEmittedCount" to n,"estimatedPlayoutTimestamp" to 12345678.0),
            "track" to mapOf("mediaType" to "video","estimatedPlayoutTimestamp" to 12345658.0)
        ),5)
        sample(0,1)
        sample(999,20)
        sample(1000,3)
        assertTrue(trace.text().contains("audio jb_ms=100.00"))
        assertTrue(trace.text().contains("estimated_audio_minus_video_ms=20.00"))
        sample(2000,1)
        sample(3000,4,2)
        assertEquals(3,trace.text().lines().count { it.contains("audio jb_ms=?") })
        repeat(90) { trace.sample(4000L+it*1000,emptyMap(),0) }
        assertEquals(65,trace.text().lines().count { it.startsWith("AV1 t_ms=") })
        assertFalse(trace.text().contains("private"))
        assertFalse(trace.text().contains("123456"))
    }
}
