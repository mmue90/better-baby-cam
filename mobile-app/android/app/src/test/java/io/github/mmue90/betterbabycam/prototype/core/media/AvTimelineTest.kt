package io.github.mmue90.betterbabycam.prototype.core.media

import org.junit.Assert.*
import org.junit.Test

class AvTimelineTest {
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
