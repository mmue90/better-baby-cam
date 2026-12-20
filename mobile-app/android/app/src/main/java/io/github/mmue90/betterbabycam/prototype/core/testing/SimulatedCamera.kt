package io.github.mmue90.betterbabycam.prototype.core.testing

import io.github.mmue90.betterbabycam.prototype.core.monitoring.HeartbeatReading
import io.github.mmue90.betterbabycam.prototype.core.monitoring.SessionSupervisor
import java.util.UUID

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
    val remote: Boolean = false,
    val endpoint: String? = null,
    val status: io.github.mmue90.betterbabycam.prototype.core.protocol.LabBody.Status? = null,
    val battery: io.github.mmue90.betterbabycam.prototype.core.monitoring.BatteryReading? = null,
    val eventTarget: io.github.mmue90.betterbabycam.prototype.core.media.EventTarget? = null,
    val childServer: String? = null,
    val diagnostics: io.github.mmue90.betterbabycam.prototype.core.monitoring.SessionDiagnostics = io.github.mmue90.betterbabycam.prototype.core.monitoring.SessionDiagnostics(),
)
// Bedienelemente der Alpha-1-Simulation bleiben erhalten; Nachrichten laufen jetzt
// über dieselbe Codec-/Sitzungsschicht wie die spätere externe Transportquelle.
internal class SimulatedCamera(val id: Int, startedAtMs: Long, clientId: String = UUID.randomUUID().toString(),
    clientBoot: String = UUID.randomUUID().toString()) {
    private val serverId = UUID.randomUUID().toString()
    private val transport = SimulationTransport(serverId,UUID.randomUUID().toString())
    private val supervisor = SessionSupervisor(transport,clientId,
        clientBoot,serverId,startedAtMs,{0L})
    private var lossAt: Long? = null
    private var reconnect = false

    fun setMode(value: SimulationMode) {
        reconnect = value == SimulationMode.NORMAL
        transport.mode = value; lossAt = null
    }
    fun scheduleLoss(now: Long, delayMs: Long = 15_000L) {
        require(delayMs in 15000..86400000)
        setMode(SimulationMode.NORMAL); lossAt = now + delayMs
    }
    fun tick(now: Long): CameraReading {
        if (lossAt?.let { now >= it } == true) { transport.mode = SimulationMode.LINK_LOSS; lossAt = null }
        if (reconnect) { supervisor.retryNow(now); reconnect = false }
        return CameraReading(id,transport.mode,supervisor.tick(now),lossAt?.let { (it-now).coerceAtLeast(0) },
            diagnostics = supervisor.diagnostics)
    }
    fun stop() = supervisor.stop()
}
