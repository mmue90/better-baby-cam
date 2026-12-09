package io.github.mmue90.betterbabycam.prototype.core.monitoring

import org.junit.Assert.*
import org.junit.Test

class AlarmAvailabilityTest {
    @Test fun vibrationOnlyAllowsMonitoring() {
        val result = AlarmAvailability(true, false, null)
        assertNull(result.blockingIssue)
        assertTrue(result.description.contains("Vibrationsmodus"))
    }

    @Test fun toneOnlyAllowsMonitoringWithWarning() {
        val result = AlarmAvailability(true, true, VibrationResult.NO_VIBRATOR.issue)
        assertNull(result.blockingIssue)
        assertTrue(result.description.contains("eingeschränkt"))
    }

    @Test fun noOutputBlocksMonitoring() {
        for (issue in listOf(VibrationResult.NO_VIBRATOR, VibrationResult.NO_PERMISSION,
            VibrationResult.SILENT_MODE, VibrationResult.FAILED)) {
            assertNotNull(AlarmAvailability(true, false, issue.issue).blockingIssue)
        }
    }

    @Test fun disabledNotificationsStillBlockAllModes() {
        for (tone in listOf(false, true)) {
            assertNotNull(AlarmAvailability(false, tone, null).blockingIssue)
        }
    }

    @Test fun toneAndVibrationAllowMonitoring() {
        assertNull(AlarmAvailability(true, true, null).blockingIssue)
    }
}
