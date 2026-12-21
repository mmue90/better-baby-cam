package io.github.mmue90.betterbabycam.prototype.core.media

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class StandbyTest {
    @Test fun noFramesBetweenWindows() {
        val gate = LabMediaFreshness { 100L }
        repeat(2) {
            gate.beginVideo(MediaProgress(1,0,0))
            assertTrue(gate.acceptFrame())
            gate.rendered()
            assertTrue(gate.isLive())
            gate.pauseVideo()
            assertFalse(gate.acceptFrame())
            assertFalse(gate.isLive())
        }
        gate.beginVideo(MediaProgress(2,0,0))
        assertTrue(gate.acceptFrame())
        gate.rendered()
        gate.finish()
        gate.pauseVideo()
        assertFalse(gate.acceptFrame())
    }

    @Test fun renewalNeedsSamePeerAndNewControlTarget() {
        val playback = EventPlayback()
        val target = EventTarget("pi","localhost","one")
        val renewed = EventTarget("pi","localhost","two")
        try {
            playback.arm("pi", true)
            assertTrue(playback.standby)
            assertTrue(playback.start(target, 0))
            assertFalse(playback.accepts(renewed))
            playback.finish(100)
            assertFalse(playback.start(renewed, 2599))
            assertTrue(playback.start(renewed, 2600))
            assertFalse(playback.accepts(target))
        } finally {
            playback.disable()
        }
        assertFalse(playback.standby)
    }
}
