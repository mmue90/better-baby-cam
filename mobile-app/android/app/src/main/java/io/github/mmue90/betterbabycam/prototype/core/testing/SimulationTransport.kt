package io.github.mmue90.betterbabycam.prototype.core.testing

import io.github.mmue90.betterbabycam.prototype.core.network.*
import io.github.mmue90.betterbabycam.prototype.core.protocol.*
import java.util.UUID

// Synthetische Gegenstelle; kein Zertifikat, kein Socket, keine echte Kamera.
internal class SimulationTransport(private val serverId: String, private val bootId: String) : CameraTransport {
    var mode = SimulationMode.NORMAL
    private var generation = 0L
    private var active = false
    private var session: String? = null
    private var client: String? = null
    private var seq = 0L
    private var nextHb = 0L
    private var nextStatus = 0L
    private val queue = ArrayDeque<TransportEvent>()
    private fun health() = Health(mode != SimulationMode.SENSOR_FAULT,true,true,true,20,10)
    private fun push(body: LabBody) {
        check(queue.size < 8)
        queue.addLast(TransportEvent.Frame(generation,MessageCodec.encode(
            LabMessage(Envelope(serverId,bootId,session),body),LabRole.SIMULATOR)))
    }
    private fun status(requestId: String?) = LabBody.Status(requestId,health(),
        Battery(null,false,null,null),LabEvent(false,false))
    override fun open(generation: Long, now: Long) {
        this.generation = generation; active = true; session = null; seq = 0
        queue.clear()
        if (mode == SimulationMode.LINK_LOSS) {
            queue.addLast(TransportEvent.Closed(generation)); active = false
        } else queue.addLast(TransportEvent.Open(generation))
    }
    override fun send(bytes: ByteArray, now: Long): Boolean {
        if (!active) return false
        if (mode == SimulationMode.LINK_LOSS) return true
        val m = MessageCodec.decode(bytes,LabRole.PARENT)
        when (val b = m.body) {
            is LabBody.HelloRequest -> {
                client = m.envelope.senderId; session = UUID.randomUUID().toString()
                push(LabBody.HelloResponse(requireNotNull(client),b.nonce))
                nextHb = now; nextStatus = now + 10000
            }
            is LabBody.GetStatus -> push(status(b.requestId))
            is LabBody.Heartbeat -> if (mode != SimulationMode.ACK_LOSS) push(LabBody.Ack(b.sequence))
            is LabBody.Ack -> Unit
            else -> return false
        }
        return true
    }
    override fun poll(now: Long): List<TransportEvent> {
        if (active && session != null && mode != SimulationMode.LINK_LOSS) {
            if (now >= nextHb) {
                val h = health()
                push(LabBody.Heartbeat(++seq,now,if(h.healthy) "monitoring" else "degraded",h))
                nextHb = now + 2000
            }
            if (now >= nextStatus) { push(status(null)); nextStatus = now+10000 }
        }
        return queue.toList().also { queue.clear() }
    }
    override fun close(code: Int) { active = false; session = null; queue.clear() }
}
