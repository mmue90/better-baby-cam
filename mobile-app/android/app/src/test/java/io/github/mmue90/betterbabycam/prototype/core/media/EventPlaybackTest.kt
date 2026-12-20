package io.github.mmue90.betterbabycam.prototype.core.media

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class EventPlaybackTest {
    @Test fun requiresConsentAndMatchingSession() {
        val playback = EventPlayback()
        val target = EventTarget("pi","192.168.1.2","one")
        assertFalse(playback.start(target,0))
        playback.arm("pi")
        assertFalse(playback.start(null,0))
        assertFalse(playback.start(EventTarget("other",target.address,"one"),0))
        assertTrue(playback.start(target,0))
        assertTrue(playback.accepts(target))
        assertFalse(playback.start(target,1))
        assertFalse(playback.accepts(EventTarget("pi",target.address,"two")))
        playback.finish(100)
        assertFalse(playback.start(target,2599))
        assertTrue(playback.start(target,2600))
        playback.disable()
        assertFalse(playback.accepts(target))
    }
}
