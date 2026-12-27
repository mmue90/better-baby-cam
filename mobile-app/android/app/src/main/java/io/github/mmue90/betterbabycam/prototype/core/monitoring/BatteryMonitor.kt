package io.github.mmue90.betterbabycam.prototype.core.monitoring

import io.github.mmue90.betterbabycam.prototype.core.protocol.Battery

internal const val BATTERY_LOW_PERCENT = 20L
internal const val BATTERY_CRITICAL_PERCENT = 10L
internal const val BATTERY_INITIAL_GRACE_MS = 6000L
internal const val BATTERY_WARNING_INTERVAL_MS = 30000L

internal enum class BatteryLevel(val warning: String?) {
    WAITING(null), NORMAL(null),
    LOW("Akkustand niedrig"),
    CRITICAL("Akkustand kritisch"),
    UNKNOWN("Akkustand unbekannt"),
}

internal data class BatteryReading(
    val level: BatteryLevel,
    val percent: Long?,
    val externalPower: Boolean?,
    val charging: Boolean?,
    val estimated: Boolean = false,
) {
    val warning: String? get() = level.warning
    val capacityText: String get() = percent?.let { if(estimated) "≈ $it %" else "$it % (simuliert)" }
        ?: if (level == BatteryLevel.WAITING) "warte auf Status" else "unbekannt"
    val externalPowerText: String get() = when (externalPower) {
        true -> "Ja"; false -> "Nein"; null -> "unbekannt"
    }
    val chargingText: String get() = when (charging) {
        true -> "Ja"; false -> "Nein"; null -> "unbekannt"
    }
}

// Pro Remote-Kamera. Ausschließlich aktuellen, validierten Sitzungsstatus übergeben.
// Lade- und Stromstatus unabhängig vom Gültigkeitsflag des Prozentwerts behandeln.
internal class BatteryMonitor(private val startedAt: Long) {
    private var seenStatus = false
    private var hadEstimate = false

    // Erst ein gültiger Wert bestätigt eine vorhandene USV. Danach Ausfall melden.
    fun observeChild(battery: Battery?, now: Long): BatteryReading? {
        val reading = observe(battery,now)
        if(reading.percent != null) hadEstimate = true
        return if(hadEstimate) reading.copy(estimated=true) else null
    }

    fun observe(battery: Battery?, now: Long): BatteryReading {
        if (battery != null) seenStatus = true
        val percent = battery?.percent?.takeIf { battery.measurementValid && it in 0..100 }
        val level = when {
            battery == null && !seenStatus && now-startedAt < BATTERY_INITIAL_GRACE_MS -> BatteryLevel.WAITING
            percent == null -> BatteryLevel.UNKNOWN
            percent <= BATTERY_CRITICAL_PERCENT -> BatteryLevel.CRITICAL
            percent <= BATTERY_LOW_PERCENT -> BatteryLevel.LOW
            else -> BatteryLevel.NORMAL
        }
        return BatteryReading(level,percent,battery?.externalPower,battery?.charging)
    }
}

// Warnungen sind absichtlich weniger häufig als Verbindungs-/Sensoralarme.
internal enum class AlarmPriority(val intervalMs: Long) {
    NONE(0), BATTERY(BATTERY_WARNING_INTERVAL_MS), ALARM(2000)
}

internal fun alarmPriority(hasAlarm: Boolean, testing: Boolean, hasBatteryWarning: Boolean): AlarmPriority =
    when {
        hasAlarm || testing -> AlarmPriority.ALARM
        hasBatteryWarning -> AlarmPriority.BATTERY
        else -> AlarmPriority.NONE
    }

internal fun pulseDue(now: Long, lastPulse: Long?, priority: AlarmPriority, changed: Boolean): Boolean =
    priority != AlarmPriority.NONE &&
        (lastPulse == null || changed || now-lastPulse >= priority.intervalMs)
