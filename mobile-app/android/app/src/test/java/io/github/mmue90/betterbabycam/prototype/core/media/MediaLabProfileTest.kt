package io.github.mmue90.betterbabycam.prototype.core.media

import org.junit.Assert.*
import org.junit.Test

class MediaLabProfileTest {
    @Test fun profilesAndControlMessagesAreBounded() {
        assertEquals(listOf(15,60,600,3600),MediaLabProfile.entries.map { it.seconds })
        for(profile in MediaLabProfile.entries) {
            assertEquals(profile.seconds*1000L+75000L,profile.overallMs)
            assertNull(MediaLabSignaling.decode(MediaLabSignaling.encode(profile.ready).dropLast(1).toByteArray(),profile.ready))
        }
        assertThrows(IllegalArgumentException::class.java) {
            MediaLabSignaling.decode(MediaLabSignaling.encode("ready60").dropLast(1).toByteArray(),"ready15")
        }
        assertNull(MediaLabSignaling.decode(MediaLabSignaling.encode("alive").dropLast(1).toByteArray(),"alive"))
    }

    @Test fun reportIsBoundedAndKeepsFinalResult() {
        var clock = 0L
        val report = MediaLabReport("D10c",MediaLabProfile.ENDURANCE) { clock }
        assertTrue(report.sampleDue())
        clock = 9999
        assertFalse(report.sampleDue())
        clock = 10000
        assertTrue(report.sampleDue())
        repeat(402) { report.event("sample $it") }
        report.finish("FINAL")
        assertTrue(report.text().contains("FINAL"))
        assertTrue(report.text().contains("Weitere Einträge verworfen: 2"))
        assertFalse(report.text().contains("sample 401"))
    }
}
