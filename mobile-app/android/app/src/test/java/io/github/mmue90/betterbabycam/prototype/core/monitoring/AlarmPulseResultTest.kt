package io.github.mmue90.betterbabycam.prototype.core.monitoring

import org.junit.Assert.*
import org.junit.Test

class AlarmPulseResultTest {
    @Test fun bothOutputsRequestedWithoutClaimingPhysicalVibration() {
        val result = attemptAlarmPulse({ true }, { VibrationResult.REQUESTED })
        assertTrue(result.toneStarted)
        assertEquals(VibrationResult.REQUESTED,result.vibration)
        assertTrue(result.issues.isEmpty())
        assertTrue(result.vibration.description.contains("prüfen"))
    }
    @Test fun managerRequestIsDistinguishableWithoutClaimingPhysicalOutput() {
        val result = attemptAlarmPulse({ true }, { VibrationResult.REQUESTED_MANAGER })
        assertTrue(result.issues.isEmpty())
        assertTrue(result.vibration.description.contains("VibratorManager"))
        assertTrue(result.vibration.description.contains("USAGE_ALARM"))
        assertTrue(result.vibration.description.contains("prüfen"))
        assertNotEquals(VibrationResult.REQUESTED,result.vibration)
    }
    @Test fun toneFailureDoesNotPreventVibration() {
        var requested = false
        val result = attemptAlarmPulse({ throw IllegalStateException() }, {
            requested = true; VibrationResult.REQUESTED
        })
        assertTrue(requested)
        assertFalse(result.toneStarted)
        assertEquals(1,result.issues.size)
    }
    @Test fun vibrationFailureDoesNotHideSuccessfulTone() {
        val result = attemptAlarmPulse({ true }, { throw IllegalStateException() })
        assertTrue(result.toneStarted)
        assertEquals(VibrationResult.FAILED,result.vibration)
        assertEquals(listOf(VibrationResult.FAILED.issue),result.issues)
    }
    @Test fun permissionErrorReportedIndependently() {
        val result = attemptAlarmPulse({ false }, { throw SecurityException() })
        assertEquals(VibrationResult.NO_PERMISSION,result.vibration)
        assertEquals(2,result.issues.size)
    }
    @Test fun vibrationOnlySkipsToneWithoutReportingFailure() {
        var toneCalled = false
        var vibrationCalled = false
        val result = attemptAlarmPulse(
            { toneCalled = true; true },
            { vibrationCalled = true; VibrationResult.REQUESTED_NOTIFICATION_MANAGER },
            toneEnabled = false,
        )
        assertFalse(toneCalled)
        assertTrue(vibrationCalled)
        assertFalse(result.toneStarted)
        assertTrue(result.toneMuted)
        assertTrue(result.issues.isEmpty())
        assertTrue(result.toneDescription.contains("stumm"))
    }

    @Test fun vibrationOnlyFailureRemainsVisible() {
        val result = attemptAlarmPulse({ error("Ton darf nicht starten") },
            { VibrationResult.NO_VIBRATOR }, toneEnabled = false)
        assertEquals(listOf(VibrationResult.NO_VIBRATOR.issue),result.issues)
    }

    @Test fun missingHardwareIsNotReportedAsSuccess() {
        val result = attemptAlarmPulse({ true }, { VibrationResult.NO_VIBRATOR })
        assertEquals(VibrationResult.NO_VIBRATOR,result.vibration)
        assertEquals(1,result.issues.size)
    }
}
