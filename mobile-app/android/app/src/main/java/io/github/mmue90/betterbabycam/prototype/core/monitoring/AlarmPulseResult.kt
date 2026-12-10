package io.github.mmue90.betterbabycam.prototype.core.monitoring

// Eine angenommene Anforderung beweist keine tatsächlich spürbare Vibration.
internal enum class VibrationResult(val description: String, val issue: String?) {
    REQUESTED("Alarmvibration angefordert (Kompatibilitätsmodus) – tatsächliche Vibration prüfen.",null),
    REQUESTED_MANAGER("Alarmvibration über VibratorManager angefordert (USAGE_ALARM) – tatsächliche Vibration prüfen.",null),
    REQUESTED_NOTIFICATION_MANAGER("Benachrichtigungsvibration über VibratorManager angefordert (USAGE_NOTIFICATION) – tatsächliche Vibration prüfen.",null),
    REQUESTED_NOTIFICATION("Benachrichtigungsvibration angefordert (Kompatibilitätsmodus) – tatsächliche Vibration prüfen.",null),
    NO_VIBRATOR("Kein Vibrator verfügbar.","Kein Vibrator verfügbar."),
    NO_PERMISSION("Vibrationsberechtigung fehlt.","Vibrationsberechtigung fehlt."),
    SILENT_MODE("Benachrichtigungsvibration im vollständig lautlosen Modus unterdrückt.","Lautloser Benachrichtigungsmodus ohne Vibration."),
    FAILED("Alarmvibration konnte nicht angefordert werden.","Alarmvibration konnte nicht angefordert werden."),
}
internal data class AlarmPulseResult(
    val toneStarted: Boolean,
    val vibration: VibrationResult,
    val toneMuted: Boolean = false,
) {
    val toneDescription: String get() = when {
        toneMuted -> "Alarmton bewusst stumm – Vibration gemäß Systemeinstellungen."
        toneStarted -> "Alarmton gestartet (Hörbarkeit prüfen)"
        else -> "Alarmton konnte nicht gestartet werden"
    }
    val issues: List<String> get() = listOfNotNull(
        if (!toneStarted && !toneMuted) "Letzter Tonstart fehlgeschlagen." else null,
        vibration.issue,
    )
}

// Beide Ausgabepfade unabhängig versuchen, auch wenn einer fehlschlägt.
internal fun attemptAlarmPulse(
    tone: () -> Boolean,
    vibration: () -> VibrationResult,
    toneEnabled: Boolean = true,
): AlarmPulseResult {
    val started = if (toneEnabled) try { tone() } catch (_: Exception) { false } else false
    val result = try { vibration() } catch (_: SecurityException) {
        VibrationResult.NO_PERMISSION
    } catch (_: Exception) { VibrationResult.FAILED }
    return AlarmPulseResult(started,result,toneMuted = !toneEnabled)
}
