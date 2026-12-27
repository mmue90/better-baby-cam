package io.github.mmue90.betterbabycam.prototype.core.monitoring

import android.os.SystemClock
import io.github.mmue90.betterbabycam.prototype.core.network.LocalAddress
import io.github.mmue90.betterbabycam.prototype.core.network.NetworkSelector
import io.github.mmue90.betterbabycam.prototype.core.network.WebSocketTransport
import io.github.mmue90.betterbabycam.prototype.core.security.LabIdentity
import io.github.mmue90.betterbabycam.prototype.core.security.LabPeer
import io.github.mmue90.betterbabycam.prototype.core.testing.CameraReading
import io.github.mmue90.betterbabycam.prototype.core.testing.SimulationMode

internal data class RemoteEndpoint(val serverId: String, val address: String, val child: Boolean = false)

// Je zugelassener Kamera eine getrennte Sitzung und ein eigener Transport.
internal class RemoteCamera(
    val id: Int, identity: LabIdentity, private val peer: LabPeer, endpoint: RemoteEndpoint,
    selector: NetworkSelector, bootId: String, startedAt: Long,
) {
    private val address = LocalAddress.parse(endpoint.address)
    private val transport = WebSocketTransport(identity,peer,address,
        { selector.select(address) },SystemClock::elapsedRealtime)
    private val supervisor = SessionSupervisor(transport,identity.manifest.clientId,bootId,peer.id,startedAt)
        .apply {
            childMode = endpoint.child
            processingClock = SystemClock::elapsedRealtime
            if (childMode) trace = { line ->
                io.github.mmue90.betterbabycam.prototype.core.media.MediaJournal.log("slot=$id $line")
            }
        }
    private val batteryMonitor = BatteryMonitor(startedAt)
    fun tick(now: Long): CameraReading {
        val hb = supervisor.tick(now)
        return CameraReading(id,SimulationMode.NORMAL,hb,null,
            remote = true, endpoint = "${address.hostAddress}:${peer.port}", status = supervisor.confirmedStatus,
            childServer = if (supervisor.childMode) peer.id else null,
            eventTarget = supervisor.eventSession(SystemClock.elapsedRealtime(),
                io.github.mmue90.betterbabycam.prototype.core.media.EventPlayback.standbyServer == peer.id
            )?.takeIf { hb.state == LabState.SIMULATED_OK }?.let {
                io.github.mmue90.betterbabycam.prototype.core.media.EventTarget(peer.id,checkNotNull(address.hostAddress),it)
            },
            battery = if (supervisor.childMode)
                batteryMonitor.observeChild(supervisor.childBattery(SystemClock.elapsedRealtime()),now)
            else batteryMonitor.observe(supervisor.confirmedStatus?.battery,now),
            diagnostics = supervisor.diagnostics)
    }
    fun retryNow(now: Long) = supervisor.retryNow(now)
    fun stop() = supervisor.stop()
}
