package io.github.mmue90.betterbabycam.prototype.core.media

import org.junit.Assert.*
import org.junit.Test

class LabAudioPlaybackTest {
    @Test fun requiresStartedAndActiveAudioTrack() {
        val playback = LabAudioPlayback()
        assertEquals(MediaStatsIssue.AUDIO_PLAYOUT_NOT_STARTED,
            assertThrows(MediaStatsException::class.java) { playback.check() }.issue)
        playback.onWebRtcAudioTrackStart()
        playback.check()
        playback.onWebRtcAudioTrackStop()
        assertEquals(MediaStatsIssue.AUDIO_PLAYOUT_NOT_STARTED,
            assertThrows(MediaStatsException::class.java) { playback.check() }.issue)
    }

    @Test fun audioErrorsRemainFatalEvenWhenTrackStarts() {
        val playback = LabAudioPlayback()
        playback.onWebRtcAudioTrackInitError("private-error")
        playback.onWebRtcAudioTrackStart()
        val failure = assertThrows(MediaStatsException::class.java) { playback.check() }
        assertEquals(MediaStatsIssue.AUDIO_PLAYOUT_ERROR,failure.issue)
        assertFalse(failure.message.orEmpty().contains("private-error"))
    }
}
