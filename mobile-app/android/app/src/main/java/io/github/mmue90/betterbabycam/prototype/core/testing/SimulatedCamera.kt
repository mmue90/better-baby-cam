package io.github.mmue90.betterbabycam.prototype.core.testing

import io.github.mmue90.betterbabycam.prototype.core.monitoring.HEARTBEAT_INTERVAL_MS
import io.github.mmue90.betterbabycam.prototype.core.monitoring.HeartbeatMonitor
import io.github.mmue90.betterbabycam.prototype.core.monitoring.HeartbeatReading

internal enum class SimulationMode(val label: String) {
    NORMAL("Normal"),
    LINK_LOSS("Verbindung unterbrochen"),
    ACK_LOSS("ACK unterdrückt"),
    SENSOR_FAULT("Sensorfehler"),
}

internal data class CameraReading(
    val id: Int,
    val mode: SimulationMode,
    val heartbeat: HeartbeatReading,
    val scheduledLossInMs: Long?,
)

// Absichtlich nur In-Process-Simulation ohne Netzwerk und ohne echte Mediendaten.
internal class SimulatedCamera(
    val id: Int,
    private val session: String,
    startedAtMs: Long,
) {
    private val monitor = HeartbeatMonitor(session, startedAtMs)
    private var heartbeatSequence = 0L
    private var nextPulseAt = startedAtMs + HEARTBEAT_INTERVAL_MS
    private var mode = SimulationMode.NORMAL
    private var lossAt: Long? = null

    fun setMode(value: SimulationMode) {
        mode = value
        lossAt = null
    }

    fun scheduleLoss(now: Long, delayMs: Long = 15_000L) {
        require(delayMs > 0)
        mode = SimulationMode.NORMAL
        lossAt = now + delayMs
    }

    fun tick(now: Long): CameraReading {
        if (lossAt?.let { now >= it } == true) {
            mode = SimulationMode.LINK_LOSS
            lossAt = null
        }
        // Verpasste Fristen vor einer neuen simulierten Nachricht erkennen.
        monitor.evaluate(now)
        if (now >= nextPulseAt) {
            // Keine rückdatierten oder nachgeholten Heartbeats nach einer Zeitgeberlücke.
            nextPulseAt = now + HEARTBEAT_INTERVAL_MS
            val ping = monitor.issueHeartbeat()
            if (mode != SimulationMode.LINK_LOSS) {
                monitor.receiveHeartbeat(session, ++heartbeatSequence, now,
                    mode != SimulationMode.SENSOR_FAULT)
                if (mode != SimulationMode.ACK_LOSS) monitor.receiveAck(session, ping, now)
            }
        }
        return CameraReading(id, mode, monitor.evaluate(now),
            lossAt?.let { (it - now).coerceAtLeast(0) })
    }
}
