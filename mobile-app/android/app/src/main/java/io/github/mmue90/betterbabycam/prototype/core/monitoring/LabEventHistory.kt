package io.github.mmue90.betterbabycam.prototype.core.monitoring

import io.github.mmue90.betterbabycam.prototype.core.testing.CameraReading

internal enum class EventKind(val label: String) {
    MOTION("Bewegung"), SOUND("Geräusch"), WARNING("Warnung"), ERROR("Fehler"), RECOVERY("Wiederherstellung")
}
internal data class LabHistoryEntry(val cameraId: Int, val kind: EventKind, val elapsedMs: Long, val detail: String)
internal class LabEventHistory(private val limit: Int = 512) {
    init { require(limit in 1..512) }
    private data class Previous(val motion: Boolean?, val sound: Boolean?, val state: LabState, val reason: String, val battery: BatteryLevel?)
    private val previous = mutableMapOf<Int,Previous>()
    private val entries = ArrayDeque<LabHistoryEntry>()
    private var cached: List<LabHistoryEntry>? = null
    fun clear() { previous.clear(); entries.clear(); cached = null }
    private fun add(id: Int, kind: EventKind, elapsed: Long, detail: String) {
        if (entries.size == limit) entries.removeFirst()
        entries.addLast(LabHistoryEntry(id,kind,elapsed,detail))
        cached = null
    }
    fun observe(camera: CameraReading, elapsed: Long): List<EventKind> {
        val hb = camera.heartbeat
        // Status bei Transportverlust nicht als aktuelle Beobachtung behandeln.
        val event = camera.status?.event
        val old = previous[camera.id]
        val next = Previous(event?.motion,event?.sound,hb.state,hb.reason,camera.battery?.level)
        val motionStarted = next.motion == true && old?.motion != true
        val soundStarted = next.sound == true && old?.sound != true
        if (motionStarted) add(camera.id,EventKind.MOTION,elapsed,"Simulierte Bewegung gemeldet")
        if (soundStarted) add(camera.id,EventKind.SOUND,elapsed,"Simuliertes Geräusch gemeldet")
        if (old?.state != next.state || old?.reason != next.reason) {
            when (next.state) {
                LabState.ALARM -> add(camera.id,EventKind.ERROR,elapsed,hb.reason)
                LabState.WARNING -> add(camera.id,EventKind.WARNING,elapsed,hb.reason)
                LabState.SIMULATED_OK -> if (old?.state in listOf(LabState.WARNING,LabState.ALARM))
                    add(camera.id,EventKind.RECOVERY,elapsed,"Frischer Status und Verbindung wiederhergestellt")
                LabState.WAITING -> Unit
            }
        }
        if (old?.battery != next.battery) {
            val warning = camera.battery?.warning
            if (warning != null) add(camera.id,if(next.battery == BatteryLevel.CRITICAL) EventKind.ERROR else EventKind.WARNING,elapsed,warning)
        }
        previous[camera.id] = next
        return listOfNotNull(EventKind.MOTION.takeIf { motionStarted },EventKind.SOUND.takeIf { soundStarted })
    }
    fun snapshot(): List<LabHistoryEntry> = cached ?: entries.toList().also { cached = it }
}
