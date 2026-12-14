package io.github.mmue90.betterbabycam.prototype.core.media

import org.junit.Assert.*
import org.junit.Test

class MediaRuntimeDiagnosticsTest {
    @Test fun expiredFrameDoesNotReviveAndFirstFailureIsPreserved() {
        var now = 100L
        val gate = LabMediaFreshness { now }
        gate.begin(MediaProgress(1,960,1))
        assertTrue(gate.acceptFrame())
        now += 1000L
        assertEquals(MediaStatsIssue.VIDEO_FRAME_STALE,gate.issue())
        val first = gate.diagnosticSnapshot().second
        assertNotNull(first)
        assertTrue(first!!.contains("accepted_frame_age_ms=1000"))
        now += 500L
        assertFalse(gate.acceptFrame())
        val snapshot = gate.diagnosticSnapshot()
        assertTrue(snapshot.first.contains("raw_frame_age_ms=0"))
        assertTrue(snapshot.first.contains("accepted_frame_age_ms=1500"))
        assertEquals(first,snapshot.second)
        gate.close()
        assertEquals(first,gate.diagnosticSnapshot().second)
    }

    @Test fun audioChangesAndFailureSurviveBoundedHistory() {
        var now = 0L
        val diag = MediaRuntimeDiagnostics({ now },0L)
        diag.audio(0,3,25,false)
        now += 500L
        diag.audio(2,0,25,true)
        diag.audio(2,0,25,true)
        assertEquals(1,diag.text().lineSequence().count { it.startsWith("t=") && it.contains("audio_mode=IN_CALL") })
        diag.snapshot("first","VIDEO_FRAME_STALE accepted_frame_age_ms=1000")
        repeat(150) { diag.event("activity_pause") }
        diag.snapshot("last","OTHER")
        assertTrue(diag.text().contains("Ältere Android-Ereignisse verworfen:"))
        assertTrue(diag.text().contains("Erster Frischefehler: t=0.500s VIDEO_FRAME_STALE"))
        assertTrue(diag.text().contains("Letzte Frischebeobachtung: t=0.500s last"))
        assertTrue(diag.text().contains("Letzter Audiozustand: audio_mode=IN_CALL media_volume=0/25 muted=true"))
    }
    @Test fun earlyVideoWarningRecoversButHardDeadlineDoesNot() {
        var now = 100L
        val gate = LabMediaFreshness { now }
        gate.begin(MediaProgress(1,960,1))
        assertTrue(gate.acceptFrame())
        gate.rendered()
        now += 500L
        assertTrue(gate.videoDelayed())
        assertNull(gate.issue())
        assertTrue(gate.acceptFrame())
        assertFalse(gate.videoDelayed())
        now += 1000L
        assertEquals(MediaStatsIssue.VIDEO_FRAME_STALE,gate.issue())
        assertFalse(gate.acceptFrame())
    }
}
