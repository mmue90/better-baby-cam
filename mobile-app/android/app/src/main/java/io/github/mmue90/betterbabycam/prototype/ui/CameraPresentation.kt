package io.github.mmue90.betterbabycam.prototype.ui

import io.github.mmue90.betterbabycam.prototype.core.monitoring.BatteryLevel
import io.github.mmue90.betterbabycam.prototype.core.monitoring.LabState
import io.github.mmue90.betterbabycam.prototype.core.testing.CameraReading

// Beschlossene Referenzfarben; Text/Symbol bleiben auch ohne Farbe eindeutig.
internal enum class StatusTone(val hex: Int, val symbol: String, val label: String) {
    ACTIVE(0x22C55E,"●","Testüberwachung aktiv"),
    LIVE(0x3B82F6,"▶","Liveübertragung"),
    EVENT(0xEAB308,"◆","Ereignis gemeldet"),
    WARNING(0xF97316,"▲","Warnung"),
    ERROR(0xEF4444,"!","Kritischer Fehler"),
    UNKNOWN(0x94A3B8,"○","Inaktiv / unbekannt")
}
internal fun statusTone(camera: CameraReading?): StatusTone = when {
    camera == null -> StatusTone.UNKNOWN
    camera.heartbeat.state == LabState.ALARM || camera.battery?.level == BatteryLevel.CRITICAL -> StatusTone.ERROR
    camera.heartbeat.state == LabState.WARNING || camera.battery?.warning != null -> StatusTone.WARNING
    camera.heartbeat.state != LabState.SIMULATED_OK -> StatusTone.UNKNOWN
    camera.status?.event?.let { it.motion || it.sound } == true -> StatusTone.EVENT
    else -> StatusTone.ACTIVE
}
// LIVE darf erst bei bestätigtem tatsächlichem Medienfortschritt ausgewählt werden.
