package io.github.mmue90.betterbabycam.prototype.core.monitoring

internal const val HEARTBEAT_INTERVAL_MS = 2_000L
internal const val WARNING_MS = 4_000L
internal const val ALARM_MS = 6_000L

internal enum class LabState { WAITING, SIMULATED_OK, WARNING, ALARM }

internal data class HeartbeatReading(
    val state: LabState,
    val reason: String,
    val heartbeatAgeMs: Long,
    val ackAgeMs: Long,
    val heartbeatSeen: Boolean,
    val ackSeen: Boolean,
    val alarmSinceMs: Long?,
)

// Reine Zeit- und Zustandslogik. Zeitwerte stammen vom monotonen Taktgeber.
// Die Sitzungs-ID ist hier nur ein Testfilter, keine Authentifizierung.
internal class HeartbeatMonitor(
    private val sessionId: String,
    private val startedAtMs: Long,
) {
    private var lastHeartbeatAt: Long? = null
    private var lastAckAt: Long? = null
    private var lastHeartbeatSequence = -1L
    private var lastAckSequence = 0L
    private var sentSequence = 0L
    private var sensorsOk = true
    private var alarmSince: Long? = null

    fun issueHeartbeat(): Long = ++sentSequence

    fun receiveHeartbeat(session: String, sequence: Long, now: Long, healthy: Boolean): Boolean {
        if (session != sessionId || sequence <= lastHeartbeatSequence ||
            now < (lastHeartbeatAt ?: startedAtMs)) return false
        lastHeartbeatSequence = sequence
        lastHeartbeatAt = now
        sensorsOk = healthy
        return true
    }

    fun receiveAck(session: String, sequence: Long, now: Long): Boolean {
        // Für den Spike zählt ausschließlich die Antwort auf den zuletzt gesendeten Ping.
        if (session != sessionId || sequence != sentSequence || sequence <= lastAckSequence ||
            now < (lastAckAt ?: startedAtMs)) return false
        lastAckSequence = sequence
        lastAckAt = now
        return true
    }

    fun evaluate(now: Long): HeartbeatReading {
        val hbAge = (now - (lastHeartbeatAt ?: startedAtMs)).coerceAtLeast(0)
        val ackAge = (now - (lastAckAt ?: startedAtMs)).coerceAtLeast(0)
        val age = maxOf(hbAge, ackAge)
        val reason = when {
            !sensorsOk -> "Simulierter Sensorfehler"
            hbAge >= WARNING_MS && ackAge >= WARNING_MS -> "Heartbeat und ACK fehlen"
            hbAge >= WARNING_MS -> "Heartbeat fehlt"
            ackAge >= WARNING_MS -> "ACK fehlt"
            else -> null
        }
        if (!sensorsOk || age >= ALARM_MS) {
            if (alarmSince == null) alarmSince = now
        }
        val freshSince = alarmSince
        val hb = lastHeartbeatAt
        val ack = lastAckAt
        if (freshSince != null && sensorsOk && age < WARNING_MS &&
            hb != null && ack != null && hb > freshSince && ack > freshSince) {
            alarmSince = null
        }
        val state = when {
            alarmSince != null -> LabState.ALARM
            age >= WARNING_MS -> LabState.WARNING
            hb == null || ack == null -> LabState.WAITING
            else -> LabState.SIMULATED_OK
        }
        val label = when (state) {
            LabState.ALARM -> reason ?: "Warte auf frische Heartbeats und ACKs"
            LabState.WARNING -> reason ?: "Zeitüberschreitung"
            LabState.WAITING -> "Warte auf erste Testnachrichten"
            LabState.SIMULATED_OK -> "Testnachrichten empfangen"
        }
        return HeartbeatReading(state, label, hbAge, ackAge, hb != null, ack != null, alarmSince)
    }
}

internal enum class TimingState { OK, WARNING, ALARM }

internal class SchedulerWatch(startedAtMs: Long) {
    private var lastTick = startedAtMs
    var maxGapMs: Long = 0
        private set
    var state = TimingState.OK
        private set

    fun observe(now: Long) {
        val gap = (now - lastTick).coerceAtLeast(0)
        lastTick = now
        maxGapMs = maxOf(maxGapMs, gap)
        // Eine erkannte Zeitgeberlücke bleibt bis zum Neustart des Testlaufs sichtbar.
        if (gap >= ALARM_MS) state = TimingState.ALARM
        else if (gap >= WARNING_MS && state == TimingState.OK) state = TimingState.WARNING
    }
}
