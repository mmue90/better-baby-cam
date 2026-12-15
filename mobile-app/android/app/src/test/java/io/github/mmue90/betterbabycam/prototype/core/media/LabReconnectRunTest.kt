package io.github.mmue90.betterbabycam.prototype.core.media

import org.junit.Assert.*
import org.junit.Test
import java.net.ConnectException
import java.io.EOFException
import javax.net.ssl.SSLHandshakeException

class LabReconnectRunTest {
    @Test fun noRetryBeforeMediaAndNoDeadlineExtension() {
        var now = 0L
        val run = LabReconnectRun({ now },600000L,675000L)
        assertNull(run.schedule(true))
        now = 10000
        assertEquals(610000L,run.mediaStarted())
        now = 20000
        assertEquals(4000L,run.schedule(true))
        assertEquals(80000L,run.deadline())
        now = 30000
        assertEquals(5000L,run.schedule(true))
        assertEquals(80000L,run.deadline())
        now = 40000
        assertEquals(610000L,run.mediaStarted())
        assertEquals(675000L,run.deadline())
        now = 50000
        assertEquals(10000L,run.schedule(true))
        assertNull(run.schedule(true))
    }

    @Test fun cancellationAndShortRemainingDurationPreventRetry() {
        var now = 0L
        val run = LabReconnectRun({ now },15000L,90000L)
        run.mediaStarted()
        now = 10000
        assertNull(run.schedule(true))
        val longer = LabReconnectRun({ now },60000L,135000L)
        longer.mediaStarted()
        longer.stop()
        assertNull(longer.schedule(true))
        assertThrows(IllegalStateException::class.java) { longer.mediaStarted() }
    }

    @Test fun authProtocolAndUnsafeMediaFailuresDoNotRetry() {
        assertTrue(reconnectIo(ConnectException(),false))
        assertTrue(reconnectIo(EOFException(),true))
        assertTrue(reconnectIo(MediaSignalingEof(),true))
        assertFalse(reconnectIo(MediaSignalingEof(),false))
        assertFalse(reconnectIo(SSLHandshakeException("bad certificate"),true))
        assertTrue(reconnectForbidden(SSLHandshakeException("bad certificate")))
        assertTrue(reconnectForbidden(MediaSdpException(SdpIssue.FINGERPRINT)))
        assertFalse(reconnectForbidden(MediaStatsException(MediaStatsIssue.VIDEO_FRAME_STALE)))
        assertFalse(reconnectPreparation(MediaPrepIssue.IDENTITY))
        assertFalse(reconnectPreparation(MediaPrepIssue.TLS_CONTEXT))
        assertFalse(reconnectPreparation(MediaPrepIssue.VPN))
        assertTrue(reconnectPreparation(MediaPrepIssue.ROUTE_CHANGED))
        assertTrue(reconnectMedia(MediaStatsIssue.VIDEO_FRAME_STALE))
        assertFalse(reconnectMedia(MediaStatsIssue.LOCAL_CANDIDATE_ADDRESS))
        assertFalse(reconnectMedia(MediaStatsIssue.REMOTE_CANDIDATE_PROFILE))
        assertFalse(reconnectMedia(MediaStatsIssue.AUDIO_FOCUS_LOST))
        assertFalse(reconnectMedia(MediaStatsIssue.RENDER_SURFACE_LOST))
    }
}
