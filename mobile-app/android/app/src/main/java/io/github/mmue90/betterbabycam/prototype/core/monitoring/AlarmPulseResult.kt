package io.github.mmue90.betterbabycam.prototype.core.monitoring

// Eine angenommene Anforderung beweist keine tatsächlich spürbare Vibration.
internal enum class VibrationResult(val description: String, val issue: String?) {
    REQUESTED("Alarmvibration angefordert (Kompatibilitätsmodus) – tatsächliche Vibration prüfen.",null),
    REQUESTED_MANAGER("Alarmvibration über VibratorManager angefordert (USAGE_ALARM) – tatsächliche Vibration prüfen.",null),
    REQUESTED_NOTIFICATION_MANAGER("Benachrichtigungsvibration über VibratorManager angefordert (USAGE_NOTIFICATION) – tatsächliche Vibration prüfen.",null),
    REQUESTED_NOTIFICATION("Benachrichtigungsvibration angefordert (Kompatibilitätsmodus) – tatsächliche Vibration prüfen.",null),
    NO_VIBRATOR("Kein Vibrator verfügbar.","Kein Vibrator verfügbar."),
    NO_PERMISSION("Vibrationsberechtigung fehlt.","Vibrationsberechtigung fehlt."),
    FAILED("Alarmvibration konnte nicht angefordert werden.","Alarmvibration konnte nicht angefordert werden."),
}
internal data class AlarmPulseResult(val toneStarted: Boolean, val vibration: VibrationResult) {
    val issues: List<String> get() = listOfNotNull(
        if (!toneStarted) "Letzter Tonstart fehlgeschlagen." else null,
        vibration.issue,
    )
}

// Beide Ausgabepfade unabhängig versuchen, auch wenn einer fehlschlägt.
internal fun attemptAlarmPulse(tone: () -> Boolean, vibration: () -> VibrationResult): AlarmPulseResult {
    val started = try { tone() } catch (_: Exception) { false }
    val result = try { vibration() } catch (_: SecurityException) {
        VibrationResult.NO_PERMISSION
    } catch (_: Exception) { VibrationResult.FAILED }
    return AlarmPulseResult(started,result)
}
