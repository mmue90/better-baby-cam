package io.github.mmue90.betterbabycam.prototype.core.media

import org.junit.Assert.*
import org.junit.Test

class LabMediaFreshnessTest {
    private var now = 100L
    private val gate = LabMediaFreshness { now }
    private val baseline = MediaProgress(10,48000,50)

    @Test fun noFramesBeforeAuthenticatedBaselineOrAfterClose() {
        assertFalse(gate.acceptFrame())
        assertFalse(gate.isLive())
        gate.begin(baseline)
        assertTrue(gate.acceptFrame())
        assertFalse(gate.isLive())
        gate.rendered()
        assertTrue(gate.isLive())
        gate.close()
        assertFalse(gate.acceptFrame())
        assertFalse(gate.isLive())
    }

    @Test fun exactFrameDeadlineCannotBeHealedByLateFrame() {
        gate.begin(baseline)
        now += 999
        assertTrue(gate.isLive().not())
        assertNull(gate.issue())
        now++
        assertFalse(gate.acceptFrame())
        assertEquals(MediaStatsIssue.VIDEO_FRAME_STALE,gate.issue())
        gate.rendered()
        assertFalse(gate.isLive())
    }

    @Test fun rendererCanStallWhileDecoderAndStatsAdvance() {
        gate.begin(baseline)
        repeat(3) { i ->
            now += 400
            assertTrue(gate.acceptFrame())
            gate.observe(MediaProgress(11L+i,49000L+i,51L+i))
        }
        now += 300
        assertEquals(MediaStatsIssue.RENDER_STALE,gate.issue())
        assertFalse(gate.isLive())
    }

    @Test fun unchangedAudioPacketsDoNotRefreshWithConcealedSamples() {
        gate.begin(baseline)
        repeat(4) { i ->
            now += 500
            assertTrue(gate.acceptFrame())
            gate.rendered()
            gate.observe(MediaProgress(11L+i,49000L+i,50))
        }
        now += 500
        assertEquals(MediaStatsIssue.AUDIO_PACKETS_STALE,gate.issue())
        assertFalse(gate.acceptFrame())
    }

    @Test fun statsReportItselfCanBecomeStale() {
        gate.begin(baseline)
        repeat(4) {
            now += 500
            assertTrue(gate.acceptFrame())
            gate.rendered()
        }
        now += 500
        assertEquals(MediaStatsIssue.MEDIA_STATS_STALE,gate.issue())
    }

    @Test fun independentVideoCounterAndSampleFreshness() {
        gate.begin(baseline)
        repeat(4) { i ->
            now += 500
            assertTrue(gate.acceptFrame())
            gate.rendered()
            gate.observe(MediaProgress(10,48001L+i,51L+i))
        }
        now += 500
        assertEquals(MediaStatsIssue.VIDEO_STATS_STALE,gate.issue())

        val second = LabMediaFreshness { now }
        second.begin(baseline)
        repeat(4) { i ->
            now += 500
            assertTrue(second.acceptFrame())
            second.rendered()
            second.observe(MediaProgress(11L+i,48000,51L+i))
        }
        now += 500
        assertEquals(MediaStatsIssue.AUDIO_SAMPLES_STALE,second.issue())
    }

    @Test fun regressionAndFocusLossAreTerminal() {
        gate.begin(baseline)
        val error = assertThrows(MediaStatsException::class.java) {
            gate.observe(MediaProgress(9,48000,50))
        }
        assertEquals(MediaStatsIssue.COUNTERS_REGRESSED,error.issue)
        assertFalse(gate.acceptFrame())
        val second = LabMediaFreshness { now }
        second.invalidate(MediaStatsIssue.AUDIO_FOCUS_LOST)
        assertFalse(second.acceptFrame())
        assertEquals(MediaStatsIssue.AUDIO_FOCUS_LOST,second.issue())
    }

    @Test fun finishRequiresRendererAndClosesAtomically() {
        gate.begin(baseline)
        assertThrows(MediaStatsException::class.java) { gate.finish() }
        assertTrue(gate.acceptFrame())
        gate.rendered()
        assertEquals(1L,gate.finish())
        assertFalse(gate.isLive())
        assertFalse(gate.acceptFrame())
    }

    @Test fun healthyProgressRemainsLive() {
        gate.begin(baseline)
        repeat(30) { i ->
            now += 500
            assertTrue(gate.acceptFrame())
            gate.rendered()
            gate.observe(MediaProgress(11L+i,49000L+i,51L+i))
            assertTrue(gate.isLive())
        }
        assertEquals(30L,gate.renderCount())
    }
}
