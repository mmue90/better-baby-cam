package io.github.mmue90.betterbabycam.prototype.core.monitoring

import io.github.mmue90.betterbabycam.prototype.core.network.CameraTransport
import io.github.mmue90.betterbabycam.prototype.core.network.TransportEvent
import io.github.mmue90.betterbabycam.prototype.core.protocol.*
import java.security.SecureRandom
import java.util.UUID
import kotlin.random.Random

// Reine, serialisiert aufgerufene Sitzungslogik, ohne Android- oder Socket-Abhängigkeit.
internal class SessionSupervisor(
    private val transport: CameraTransport,
    private val clientId: String,
    private val clientBoot: String,
    private val serverId: String,
    private val startedAt: Long,
    private val jitter: (Long) -> Long = { Random.nextLong(0, it / 5 + 1) },
) {
    var childMode = false
    var processingClock: (() -> Long)? = null
    var trace: (String) -> Unit = {}
    private fun observed(now: Long) = maxOf(now, processingClock?.invoke() ?: now)
    var diagnostics = SessionDiagnostics()
        private set
    private var generation = 0L
    private var phase = Phase.IDLE
    private enum class Phase { IDLE, CONNECTING, HELLO, ACTIVE, BLOCKED, STOPPED }
    private var openedAt = startedAt
    private var retryAt = startedAt
    private var retryStep = 0
    private var nonce = ""
    private var session: String? = null
    private var peerBoot: String? = null
    private var previousSession: String? = null
    private var hbAt: Long? = null
    private var ackAt: Long? = null
    private var localHb: Long? = null
    private var localAck: Long? = null
    private var peerSequence = 0L
    private var peerUptime = 0L
    private var uptimeBoot: String? = null
    private var sentSequence = 0L
    private var ackSequence = 0L
    private var sentAt = 0L
    private var confirmed = false
    private var earlyAck: Long? = null
    private var nextHb = startedAt
    private var pending: String? = null
    private var requestedAt = 0L
    private var statusAt: Long? = null
    private var snapshot = false
    private var recoverySnapshotAt: Long? = null
    private var health: Health? = null
    private var sensorFaultAt: Long? = null
    private var linkFaultAt: Long? = null
    private var statusFault = false
    private var blocked = false
    private var disconnected = false
    private var lastNow = startedAt
    private var tokens = 16.0
    private var tokenAt = startedAt
    var status: LabBody.Status? = null
        private set
    // Kein unkorrelierter Push vor dem initialen bzw. erneuten Snapshot als Akku-Nachweis.
    fun eventSession(now: Long, standby: Boolean = false): String? {
        val current = confirmedStatus ?: return null
        val received = statusAt ?: return null
        if (!childMode || phase != Phase.ACTIVE || now - received !in 0L until 4000L ||
            current.supervision != "MONITORING" || !(standby || current.event.motion || current.event.sound)) return null
        return session
    }
    fun childBattery(now: Long): Battery? {
        val at = statusAt ?: return null
        if(!childMode || phase != Phase.ACTIVE || now-at !in 0L until 6000L) return null
        return confirmedStatus?.battery
    }
    val confirmedStatus: LabBody.Status? get() = if (snapshot) status else null

    private fun send(body: LabBody, now: Long): Boolean {
        val bytes = MessageCodec.encode(LabMessage(Envelope(clientId,clientBoot,session),body), LabRole.PARENT)
        if (!transport.send(bytes,now)) { fail(now,1011,cause = SessionFailure.SEND_FAILED); return false }
        return true
    }
    private fun request(now: Long) {
        if (pending != null) return
        val id = UUID.randomUUID().toString()
        pending = id
        requestedAt = now
        send(LabBody.GetStatus(id),now)
    }
    private fun fail(now: Long, code: Int, auth: Boolean = false, cause: SessionFailure = SessionFailure.PROTOCOL) {
        trace("control_loss cause=$cause code=$code generation=$generation")
        diagnostics = diagnostics.failed(cause,code)
        transport.close(code)
        previousSession = session ?: previousSession
        session = null; peerBoot = null; pending = null; status = null; statusAt = null
        snapshot = false; recoverySnapshotAt = null; health = null
        localHb = null; localAck = null; disconnected = true
        blocked = auth
        phase = if (auth) Phase.BLOCKED else Phase.IDLE
        if (auth || code == 1002 || code == 1007 || code == 1008 || code == 1009 || code == 1011) {
            if (linkFaultAt == null) linkFaultAt = now
        }
        val delay = listOf(1000L,2000L,4000L,8000L,15000L)[retryStep]
        retryStep = (retryStep + 1).coerceAtMost(4)
        retryAt = now + delay - jitter(delay).coerceIn(0,delay/5)
    }
    fun retryNow(now: Long) {
        // Nur explizite Labor-Bedienung; Authentifizierungsfehler nicht automatisch übergehen.
        if (phase == Phase.IDLE) retryAt = now
    }
    fun stop() { transport.close(1000); phase = Phase.STOPPED; status = null }
    private fun begin(now: Long) {
        generation++
        diagnostics = diagnostics.started()
        phase = Phase.CONNECTING
        openedAt = now
        tokens = 16.0; tokenAt = now
        transport.open(generation,now)
    }
    private fun heartbeat(now: Long) {
        if (sentSequence >= MAX_INTEGER) { fail(now,1000,cause = SessionFailure.SEQUENCE_LIMIT); return }
        val seq = sentSequence + 1
        if (send(LabBody.Heartbeat(seq,now,"monitoring",null),now)) {
            sentSequence = seq; sentAt = now; nextHb = now + HEARTBEAT_INTERVAL_MS
            confirmed = !transport.confirmsWrites; earlyAck = null
        }
    }
    private fun noteHealth(value: Health, now: Long, fromHeartbeat: Boolean) {
        if (fromHeartbeat) health = value
        if (!value.healthy) {
            if (sensorFaultAt == null || recoverySnapshotAt != null) sensorFaultAt = now
            recoverySnapshotAt = null
        }
    }
    private fun handle(event: TransportEvent, now: Long) {
        if (event.generation != generation || phase in setOf(Phase.IDLE,Phase.BLOCKED,Phase.STOPPED)) return
        when (event) {
            is TransportEvent.Closed -> {
                fail(now,event.code,cause = if(event.routeChanged) SessionFailure.ROUTE_CHANGED else SessionFailure.TRANSPORT)
                if (event.routeChanged) retryAt = now
            }
            is TransportEvent.Sent -> if (phase == Phase.ACTIVE && event.sequence == sentSequence && !confirmed) {
                if (event.finishedAt < event.startedAt || event.finishedAt > now || now-event.finishedAt >= WARNING_MS) {
                    fail(now,1011,cause = SessionFailure.WRITE_TIMEOUT); return
                }
                sentAt = event.startedAt; confirmed = true
                earlyAck?.let { acceptAck(event.sequence,it) }; earlyAck = null
            }
            is TransportEvent.AuthFailure -> fail(now,1008,true,SessionFailure.AUTHENTICATION)
            is TransportEvent.Open -> {
                if (phase != Phase.CONNECTING) { fail(now,1002); return }
                phase = Phase.HELLO; openedAt = now
                nonce = ByteArray(32).also { SecureRandom().nextBytes(it) }.joinToString("") { "%02x".format(it.toInt() and 255) }
                send(LabBody.HelloRequest(serverId,nonce),now)
            }
            is TransportEvent.Frame -> {
                val received = event.receivedAt ?: now
                if (received > now || now-received >= 500)
                    trace("control_frame age_ms=${now-received} generation=$generation")
                if (received > now || now-received >= WARNING_MS) { fail(now,1011,cause = SessionFailure.STALE_FRAME); return }
                tokens = (tokens + (now-tokenAt)*0.008).coerceAtMost(16.0); tokenAt = now
                if (tokens < 1.0) { fail(now,1008,cause = SessionFailure.LIMIT); return }; tokens -= 1
                val msg = try { MessageCodec.decode(event.bytes,LabRole.SIMULATOR,childMode) }
                    catch (e: ProtocolException) { fail(now,e.closeCode,e.incompatible,if(e.incompatible) SessionFailure.AUTHENTICATION else SessionFailure.PROTOCOL); return }
                val e = msg.envelope
                if (e.senderId != serverId) { fail(now,1002); return }
                if (phase == Phase.HELLO) {
                    val b = msg.body as? LabBody.HelloResponse
                    if (b == null || b.targetId != clientId || b.nonce != nonce ||
                        e.sessionId == null || e.sessionId == previousSession) { fail(now,1002); return }
                    session = e.sessionId; peerBoot = e.bootId; phase = Phase.ACTIVE; openedAt = now
                    peerSequence = 0; sentSequence = 0; ackSequence = 0; confirmed = false; earlyAck = null
                    if (uptimeBoot != e.bootId) { peerUptime = 0; uptimeBoot = e.bootId }
                    nextHb = now; localHb = null; localAck = null
                    request(now)
                    return
                }
                if (phase != Phase.ACTIVE || e.sessionId != session || e.bootId != peerBoot) {
                    fail(now,1002); return
                }
                when (val b = msg.body) {
                    is LabBody.Heartbeat -> {
                        if (b.sequence <= peerSequence) return
                        if ((peerSequence == 0L && b.sequence != 1L) || b.uptimeMs < peerUptime) { fail(now,1002); return }
                        peerSequence = b.sequence; peerUptime = b.uptimeMs
                        hbAt = received; localHb = received
                        noteHealth(requireNotNull(b.health),now,true)
                        send(LabBody.Ack(b.sequence),now)
                    }
                    is LabBody.Ack -> if (sentSequence > 0 && b.sequence == sentSequence && b.sequence > ackSequence) {
                        if (confirmed) acceptAck(b.sequence,received)
                        else if (earlyAck == null) earlyAck = received
                    }
                    is LabBody.Status -> {
                        if (b.requestId != null && b.requestId != pending) return
                        if (b.requestId != null) {
                            pending = null; snapshot = true; statusFault = false
                            if (b.health.healthy) recoverySnapshotAt = now
                        }
                        noteHealth(b.health,now,false)
                        status = b; statusAt = received
                    }
                    is LabBody.Error -> fail(now,1011,cause = SessionFailure.PEER_ERROR)
                    else -> fail(now,1002)
                }
            }
        }
    }
    private fun acceptAck(sequence: Long, received: Long) {
        if (received-sentAt in 0 until WARNING_MS && sequence > ackSequence) {
            ackSequence = sequence; ackAt = received; localAck = received
        }
    }
    private fun drain(now: Long) {
        // Auch synchrone Simulationsantworten begrenzen; alte Generationen ignorieren.
        var remaining = 32
        while (remaining > 0) {
            val events = transport.poll(now)
            if (events.isEmpty()) return
            if (events.size > remaining) { fail(now,1008,cause = SessionFailure.LIMIT); return }
            remaining -= events.size
            // Ein Frame kann nach Taktbeginn und vor poll() eingetroffen sein.
            for (event in events) handle(event,observed(now))
        }
    }
    fun tick(now: Long): HeartbeatReading = advance(now)
    private fun advance(start: Long): HeartbeatReading {
        var now = start
        require(now >= lastNow); lastNow = now
        if (phase == Phase.STOPPED) return HeartbeatReading(LabState.WAITING,"Gestoppt",0,0,false,false,null)
        // Globale Fristen vor Empfang auswerten, nicht durch Hello/Connect zurücksetzen.
        if (maxOf(now-(hbAt ?: startedAt),now-(ackAt ?: startedAt)) >= ALARM_MS && linkFaultAt == null)
            linkFaultAt = now
        if (phase == Phase.ACTIVE && maxOf(now-(localHb ?: openedAt),now-(localAck ?: openedAt)) >= ALARM_MS) {
            val hbExpired = now-(localHb ?: openedAt) >= ALARM_MS
            val ackExpired = now-(localAck ?: openedAt) >= ALARM_MS
            val cause = when {
                hbExpired && ackExpired -> SessionFailure.BOTH_TIMEOUT
                hbExpired -> SessionFailure.HEARTBEAT_TIMEOUT
                else -> SessionFailure.ACK_TIMEOUT
            }
            fail(now,1000,cause = cause)
        } else if (phase in setOf(Phase.CONNECTING,Phase.HELLO) && now-openedAt >= 5000) {
            fail(now,1000,cause = SessionFailure.CONNECT_TIMEOUT)
        } else if (phase == Phase.ACTIVE && pending != null && now-requestedAt >= 2000) {
            statusFault = true; fail(now,1011,cause = SessionFailure.STATUS_TIMEOUT)
        }
        if (phase == Phase.ACTIVE && statusAt?.let { now-it >= 30000 } == true) {
            status = null; statusAt = null; statusFault = true; snapshot = false; request(now)
        }
        if (phase == Phase.IDLE && now >= retryAt) begin(now)
        drain(now)
        now = observed(now)
        if (phase == Phase.ACTIVE && now >= nextHb) {
            if (transport.confirmsWrites && sentSequence > 0 && !confirmed) fail(now,1011,cause = SessionFailure.WRITE_TIMEOUT)
            else heartbeat(now)
        }
        drain(now)
        now = observed(now)
        if (phase == Phase.ACTIVE && sensorFaultAt != null && health?.healthy == true &&
            (recoverySnapshotAt ?: -1) <= sensorFaultAt!!) {
            request(now); drain(now)
            now = observed(now)
        }
        val hbAge = now-(hbAt ?: startedAt); val ackAge = now-(ackAt ?: startedAt)
        val fresh = phase == Phase.ACTIVE && localHb != null && localAck != null &&
            now-localHb!! < WARNING_MS && now-localAck!! < WARNING_MS && snapshot && status != null
        val sensorAt = sensorFaultAt
        if (fresh && sensorAt != null && health?.healthy == true && status?.health?.healthy == true &&
            localHb!! > sensorAt && localAck!! > sensorAt && (recoverySnapshotAt ?: -1) > sensorAt) sensorFaultAt = null
        val linkAt = linkFaultAt
        if (fresh && linkAt != null && localHb!! > linkAt && localAck!! > linkAt) linkFaultAt = null
        if (fresh && linkFaultAt == null) { disconnected = false; retryStep = 0 }
        val alarm = linkFaultAt != null || sensorFaultAt != null || statusFault || blocked
        val warning = disconnected || maxOf(hbAge,ackAge) >= WARNING_MS
        val state = when {
            alarm -> LabState.ALARM
            warning -> LabState.WARNING
            fresh && health?.healthy == true && status?.health?.healthy == true -> LabState.SIMULATED_OK
            else -> LabState.WAITING
        }
        val reason = when {
            blocked -> "Authentifizierung fehlgeschlagen"
            sensorFaultAt != null -> if (childMode) "Kinderclient meldet eine Sensor- oder Medienstörung"
                else "Simulierter Sensorfehler"
            statusFault -> "Status fehlt"
            hbAge >= WARNING_MS && ackAge >= WARNING_MS -> "Heartbeat und ACK fehlen"
            hbAge >= WARNING_MS -> "Heartbeat fehlt"
            ackAge >= WARNING_MS -> "ACK fehlt"
            linkFaultAt != null || disconnected -> "Wiederverbindung / Statusabgleich"
            state == LabState.SIMULATED_OK -> if (childMode) "Core-Status bestätigt" else "Testnachrichten empfangen"
            else -> "Warte auf Sitzung und Status"
        }
        return HeartbeatReading(state,reason,hbAge,ackAge,hbAt!=null,ackAt!=null,
            listOfNotNull(linkFaultAt,sensorFaultAt).minOrNull())
    }
}
