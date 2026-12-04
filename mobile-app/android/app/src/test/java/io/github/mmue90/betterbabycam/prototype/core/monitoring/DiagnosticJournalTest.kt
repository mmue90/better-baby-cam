package io.github.mmue90.betterbabycam.prototype.core.monitoring

import org.junit.Assert.*
import org.junit.Test

class DiagnosticJournalTest {
    @Test fun boundedJournalCountsDroppedAndKeepsLatest() {
        val j = DiagnosticJournal(2)
        j.add("eins"); j.add("zwei"); j.add("drei")
        assertEquals(listOf("zwei","drei"),j.snapshot())
        assertEquals(1L,j.dropped)
        val snapshot = j.snapshot()
        j.clear()
        assertTrue(j.snapshot().isEmpty()); assertEquals(0L,j.dropped)
        assertEquals(listOf("zwei","drei"),snapshot)
    }
    @Test fun limitsLineLengthAndRemovesLineBreaks() {
        val j = DiagnosticJournal()
        j.add("a\nb\rc"); j.add("x".repeat(600))
        assertEquals("a b c",j.snapshot().first())
        assertEquals(512,j.snapshot().last().length)
    }
    @Test fun exportContainsTimingAndNoEndpointFields() {
        val report = DiagnosticExport.format(LabRunState(elapsedMs=3000,maxTickGapMs=290,
            log=listOf("Kamera 1: HB 10 ms"),droppedEvents=2),"test",35,AlarmCategory.NOTIFICATION)
        assertTrue(report.contains("3000 ms")); assertTrue(report.contains("290 ms"))
        assertTrue(report.contains("verworfene Einträge: 2"))
        assertTrue(report.contains("Kamera 1: HB 10 ms"))
    }
    @Test fun notificationIsDefaultAndInvalidSettingsAreSafe() {
        assertEquals(AlarmCategory.NOTIFICATION,AlarmCategory.parse(null))
        assertEquals(AlarmCategory.NOTIFICATION,AlarmCategory.parse("unknown"))
        assertEquals(AlarmCategory.ALARM,AlarmCategory.parse("ALARM"))
    }
}
