package io.github.mmue90.betterbabycam.prototype.core.media

import org.junit.Assert.*
import org.junit.Test
import org.webrtc.RTCStats

class MediaIceDiagnosticsTest {
    private fun stat(id: String,type: String,vararg fields: Pair<String,Any>) =
        RTCStats(1L,type,id,mapOf(*fields))
    private fun report(state: String,pair: String = "secret-pair") = listOf(
        stat("secret-transport","transport","selectedCandidatePairId" to pair,"dtlsState" to "connected"),
        stat(pair,"candidate-pair","state" to state,"localCandidateId" to "secret-local",
            "remoteCandidateId" to "secret-remote","nominated" to true,"consentRequestsSent" to 123L),
        stat("secret-local","local-candidate","candidateType" to "host","protocol" to "udp","address" to "192.168.1.6"),
        stat("secret-remote","remote-candidate","candidateType" to "host","protocol" to "udp","address" to "192.168.1.5")
    ).associateBy { it.id }

    @Test fun failedSnapshotRetainedAndNoRelaxationOfValidation() {
        var clock = 0L
        val diag = MediaIceDiagnostics { clock }
        val owner = diag.beginAttempt()
        diag.state(owner,"ice","CONNECTED")
        val good = report("succeeded")
        diag.observe(good,"192.168.1.6","192.168.1.5")
        MediaProgress.from(good,"192.168.1.6","192.168.1.5")
        diag.markValidated()
        clock = 500
        val bad = report("in-progress")
        diag.observe(bad,"192.168.1.6","192.168.1.5")
        assertEquals(MediaStatsIssue.PAIR_NOT_SUCCEEDED,assertThrows(MediaStatsException::class.java) {
            MediaProgress.from(bad,"192.168.1.6","192.168.1.5")
        }.issue)
        diag.terminal("PAIR_NOT_SUCCEEDED",500)
        val text = diag.text()
        assertTrue(text.substringAfter("Letzte Beobachtung:").substringBefore("Letzte bestandene").contains("pair=in-progress"))
        assertTrue(text.substringAfter("Letzte bestandene Paarprüfung:").contains("pair=succeeded"))
        assertTrue(text.contains("consentRequestsSent=123.0"))
        assertFalse(text.contains("secret-"))
        assertFalse(text.contains("192.168."))
    }

    @Test fun missingWrongTypeUnknownAndChangedPairAreDistinguished() {
        val diag = MediaIceDiagnostics { 0L }
        diag.beginAttempt()
        diag.observe(report("succeeded"),"192.168.1.6","192.168.1.5")
        diag.observe(report("private-native-string","other-id"),"192.168.1.6","192.168.1.5")
        assertTrue(diag.text().contains("pair_changed=true"))
        assertTrue(diag.text().contains("pair=unknown"))
        assertFalse(diag.text().contains("private-native-string"))
        diag.observe(report("failed").filterKeys { it != "secret-pair" },"192.168.1.6","192.168.1.5")
        assertTrue(diag.text().contains("pair=missing"))
        diag.observe(report("failed").filterKeys { it != "secret-transport" },"192.168.1.6","192.168.1.5")
        assertTrue(diag.text().contains("transports=0"))
    }

    @Test fun boundedTailAndFinalSnapshotSurviveFullMeasurementLog() {
        val labReport = MediaLabReport("D10c",MediaLabProfile.ENDURANCE) { 0L }
        repeat(402) { labReport.event("measurement $it") }
        val owner = labReport.ice.beginAttempt()
        repeat(140) { labReport.ice.state(owner,"ice",if(it % 2 == 0) "CONNECTED" else "DISCONNECTED") }
        labReport.ice.observe(report("failed"),"192.168.1.6","192.168.1.5")
        labReport.ice.terminal("PAIR_NOT_SUCCEEDED",42)
        val text = labReport.text()
        assertTrue(text.contains("Weitere Einträge verworfen: 2"))
        assertTrue(text.contains("Ältere ICE-Ereignisse verworfen:"))
        assertTrue(text.contains("last_alive_sent_age_ms=42"))
        assertTrue(text.contains("pair=failed"))
        val next = labReport.ice.beginAttempt()
        labReport.ice.state(owner,"ice","FAILED")
        labReport.ice.state(next,"ice","CHECKING")
        assertTrue(labReport.ice.text().contains("Versuch=2 ice=CHECKING"))
        assertFalse(labReport.ice.text().contains("Versuch=2 ice=FAILED"))
    }
}
