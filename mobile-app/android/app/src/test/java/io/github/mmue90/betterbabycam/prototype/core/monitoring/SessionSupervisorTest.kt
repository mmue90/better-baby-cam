package io.github.mmue90.betterbabycam.prototype.core.monitoring

import io.github.mmue90.betterbabycam.prototype.core.network.*
import io.github.mmue90.betterbabycam.prototype.core.protocol.*
import org.junit.Assert.*
import org.junit.Test

class SessionSupervisorTest {
    private class Fake : CameraTransport {
        override var confirmsWrites = false
        var generation = 0L
        val out = mutableListOf<LabMessage>()
        val incoming = mutableListOf<TransportEvent>()
        var closeCode: Int? = null
        override fun open(generation: Long, now: Long) {
            this.generation = generation; incoming.add(TransportEvent.Open(generation))
        }
        override fun send(bytes: ByteArray, now: Long): Boolean {
            out.add(MessageCodec.decode(bytes,LabRole.PARENT)); return true
        }
        override fun poll(now: Long) = incoming.toList().also { incoming.clear() }
        override fun close(code: Int) { closeCode = code; incoming.clear() }
    }
    private val parent = "11111111-1111-4111-8111-111111111111"
    private val camera = "22222222-2222-4222-8222-222222222222"
    private val boot = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
    private val peerBoot = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
    private val session = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
    private val healthy = Health(true,true,true,true,20,10)
    private val f = Fake()
    private val s = SessionSupervisor(f,parent,boot,camera,0,{0L})
    private var currentSession = session
    private fun push(body: LabBody, sid: String = currentSession, b: String = peerBoot, gen: Long = f.generation) {
        f.incoming.add(TransportEvent.Frame(gen,MessageCodec.encode(
            LabMessage(Envelope(camera,b,sid),body),LabRole.SIMULATOR)))
    }
    private fun hello(now: Long) {
        s.tick(now)
        val h = f.out.last().body as LabBody.HelloRequest
        push(LabBody.HelloResponse(parent,h.nonce))
        s.tick(now+1)
    }
    private fun request() = f.out.mapNotNull { it.body as? LabBody.GetStatus }.last().requestId
    private fun ping() = f.out.mapNotNull { it.body as? LabBody.Heartbeat }.last().sequence
    private fun status(id: String? = request(), h: Health = healthy) =
        LabBody.Status(id,h,Battery(76,true,false,false),LabEvent(false,false))
    private fun hb(seq: Long, h: Health = healthy, uptime: Long = seq*2000) =
        LabBody.Heartbeat(seq,uptime,if(h.healthy) "monitoring" else "degraded",h)
    private fun establish() {
        hello(0)
        push(hb(1)); push(LabBody.Ack(ping())); push(status())
        assertEquals(LabState.SIMULATED_OK,s.tick(2).state)
    }
    @Test fun requiresCorrelatedSnapshot() {
        hello(0); push(hb(1)); push(LabBody.Ack(ping())); push(status(null))
        assertEquals(LabState.WAITING,s.tick(2).state)
        push(status("dddddddd-dddd-4ddd-8ddd-dddddddddddd"))
        assertEquals(LabState.WAITING,s.tick(3).state)
        push(status())
        assertEquals(LabState.SIMULATED_OK,s.tick(4).state)
    }
    @Test fun confirmedBatteryStatusRequiresSnapshotAndIsClearedOnDisconnect() {
        hello(0); push(hb(1)); push(LabBody.Ack(ping())); push(status(null))
        s.tick(2)
        assertNull(s.confirmedStatus)
        push(status()); s.tick(3)
        assertEquals(76L,s.confirmedStatus?.battery?.percent)
        f.incoming.add(TransportEvent.Closed(f.generation))
        s.tick(4)
        assertNull(s.confirmedStatus)
    }
    @Test fun wrongNonceClosesBeforeProgress() {
        s.tick(0); push(LabBody.HelloResponse(parent,"00".repeat(32)))
        assertEquals(LabState.ALARM,s.tick(1).state)
        assertEquals(1002,f.closeCode)
    }
    @Test fun wrongBootClosesAndClearsStatus() {
        establish()
        push(hb(2),b=boot)
        assertEquals(LabState.ALARM,s.tick(10).state)
        assertNull(s.status); assertEquals(1002,f.closeCode)
    }
    @Test fun oldAckAndDuplicateHeartbeatDoNotRefresh() {
        establish()
        s.tick(2001)
        push(hb(1)); push(LabBody.Ack(1))
        val r = s.tick(3000)
        assertEquals(2998L,r.heartbeatAgeMs); assertEquals(2998L,r.ackAgeMs)
        assertEquals(LabState.WARNING,s.tick(4002).state)
        assertEquals(LabState.ALARM,s.tick(6002).state)
    }
    @Test fun staleStatusRequestCannotBeSatisfiedByPush() {
        hello(0); push(hb(1)); push(LabBody.Ack(ping())); push(status(null))
        s.tick(2)
        assertEquals(LabState.ALARM,s.tick(2001).state)
        assertNull(s.status)
    }
    @Test fun firstHeartbeatMustStartAtOne() {
        hello(0); push(hb(2))
        assertEquals(LabState.ALARM,s.tick(2).state)
        assertEquals(1002,f.closeCode)
    }
    @Test fun authenticationFailureBlocksRetry() {
        s.tick(0); f.incoming.add(TransportEvent.AuthFailure(f.generation))
        assertEquals(LabState.ALARM,s.tick(1).state)
        s.retryNow(20000); s.tick(20000)
        assertEquals(1L,f.generation)
    }
    @Test fun lateGenerationCannotRestoreDisconnectedSession() {
        establish()
        val old = f.generation
        f.incoming.add(TransportEvent.Closed(old)); s.tick(3)
        s.tick(6002)
        // Neuer Hello-Versuch, alte Socket-Callbacks dürfen ihn nicht beeinflussen.
        if (f.generation == old) s.tick(8000)
        push(hb(2),gen=old)
        assertEquals(LabState.ALARM,s.tick(8001).state)
        assertNull(s.status)
    }
    @Test fun sensorRecoveryNeedsNewHealthySnapshotAndFreshAck() {
        establish(); push(hb(2,healthy.copy(camera=false))); s.tick(2001)
        assertEquals(LabState.ALARM,s.tick(2002).state)
        push(hb(3)); push(LabBody.Ack(ping()))
        assertEquals(LabState.ALARM,s.tick(2003).state)
        push(status()); assertEquals(LabState.SIMULATED_OK,s.tick(2004).state)
    }
    @Test fun rateLimitClosesConnection() {
        establish()
        repeat(17) { push(LabBody.Ack(1)) }
        assertEquals(LabState.ALARM,s.tick(3).state)
        assertEquals(1008,f.closeCode)
    }
    @Test fun queuedHeartbeatDoesNotCountUntilActualWrite() {
        f.confirmsWrites = true
        hello(0)
        push(hb(1)); push(LabBody.Ack(ping())); push(status())
        assertEquals(LabState.WAITING,s.tick(2).state)
        f.incoming.add(TransportEvent.Sent(f.generation,ping(),1,3))
        assertEquals(LabState.SIMULATED_OK,s.tick(3).state)
    }
    @Test fun ackBeforeActualWriteCannotRefresh() {
        f.confirmsWrites = true
        hello(0)
        push(hb(1)); push(LabBody.Ack(ping())); push(status())
        assertEquals(LabState.WAITING,s.tick(2).state)
        f.incoming.add(TransportEvent.Sent(f.generation,ping(),3,3))
        assertEquals(LabState.WAITING,s.tick(3).state)
    }
    @Test fun missingWriteConfirmationAlarms() {
        f.confirmsWrites = true
        hello(0)
        push(hb(1)); push(status()); s.tick(2)
        assertEquals(LabState.ALARM,s.tick(2001).state)
        assertEquals(1011,f.closeCode)
    }
    @Test fun arrivalDuringTickUsesProcessingTime() {
        establish()
        s.processingClock = { 2005L }
        val message = LabMessage(Envelope(camera,peerBoot,session),hb(2))
        f.incoming.add(TransportEvent.Frame(f.generation,MessageCodec.encode(message,LabRole.SIMULATOR),2004))
        s.tick(2001)
        assertNull(f.closeCode)
    }
    @Test fun futureFrameStillRejected() {
        establish()
        s.processingClock = { 2005L }
        val message = LabMessage(Envelope(camera,peerBoot,session),hb(2))
        f.incoming.add(TransportEvent.Frame(f.generation,MessageCodec.encode(message,LabRole.SIMULATOR),2006))
        s.tick(2001)
        assertEquals(1011,f.closeCode)
    }
    @Test fun staleBufferedFrameDoesNotRefresh() {
        establish()
        val message = LabMessage(Envelope(camera,peerBoot,session),hb(2))
        f.incoming.add(TransportEvent.Frame(f.generation,MessageCodec.encode(message,LabRole.SIMULATOR),3))
        assertEquals(LabState.ALARM,s.tick(4003).state)
        assertNull(s.status)
    }
    @Test fun freshHeartbeatsCannotKeepExpiredBatteryStatusValid() {
        establish()
        // HB und ACK bleiben gültig, Status-Pushes fehlen gezielt.
        for (i in 1..15) {
            val t = 2001L + (i-1)*2000L
            s.tick(t)
            push(hb((i+1).toLong())); push(LabBody.Ack(ping()))
            s.tick(t+1)
        }
        // Exakt 30 s nach initialem Snapshot; neue Anfrage muss korreliert sein.
        assertEquals(LabState.ALARM,s.tick(30002).state)
        assertNull(s.confirmedStatus)
        push(status(null)); s.tick(30003)
        assertNull(s.confirmedStatus)
        push(status()); assertEquals(LabState.SIMULATED_OK,s.tick(30004).state)
        assertEquals(76L,s.confirmedStatus?.battery?.percent)
    }
    @Test fun diagnosticSeparatesAckTimeoutFromTransportClose() {
        establish()
        s.tick(2001); push(hb(2)); s.tick(2002)
        s.tick(4001); push(hb(3)); s.tick(4002)
        assertEquals(LabState.ALARM,s.tick(6002).state)
        assertEquals(SessionFailure.ACK_TIMEOUT,s.diagnostics.lastFailure)
        assertEquals(1L,s.diagnostics.failures)
        s.tick(7002)
        assertEquals(2L,s.diagnostics.attempts)
    }
    @Test fun routeChangeRecordedWithoutAddressOrPeerId() {
        establish()
        f.incoming.add(TransportEvent.Closed(f.generation,routeChanged=true))
        s.tick(3)
        assertEquals(SessionFailure.ROUTE_CHANGED,s.diagnostics.lastFailure)
        assertEquals(1L,s.diagnostics.failures)
        assertNull(s.confirmedStatus)
    }
    @Test fun noContactDeadlineNotResetByConnect() {
        s.tick(0)
        s.tick(5000)
        assertEquals(LabState.ALARM,s.tick(6000).state)
    }
}
