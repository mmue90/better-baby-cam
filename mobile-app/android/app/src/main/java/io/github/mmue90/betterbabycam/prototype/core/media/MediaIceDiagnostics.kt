package io.github.mmue90.betterbabycam.prototype.core.media

import org.webrtc.RTCStats
import java.util.Locale

// Ausschließlich Diagnose. Keine Auswirkung auf READY, Lebenszeichen oder
// die Zulassungsprüfung in MediaProgress.from. Keine Rohstats im Export.
internal class MediaIceDiagnostics(private val clock: () -> Long) {
    private val start = clock()
    private val events = ArrayDeque<String>()
    private val callbacks = mutableMapOf<String,String>()
    private var dropped = 0L
    private var attempt = 0
    private var pairChanges = 0L
    private var lastIds: List<Pair<String,String?>>? = null
    private var lastStates: String? = null
    private var observed: String? = null
    private var validated: String? = null
    private var ending: String? = null

    private fun time(): String = "t=%.3fs".format(Locale.US,(clock()-start)/1000.0)

    private fun append(message: String) {
        if(events.size == 128) {
            events.removeFirst()
            dropped++
        }
        events.addLast("${time()} Versuch=$attempt $message")
    }

    @Synchronized fun beginAttempt(): Int {
        attempt++
        callbacks.clear()
        lastIds = null
        lastStates = null
        observed = null
        validated = null
        append("ICE-Versuch gestartet")
        return attempt
    }

    @Synchronized fun state(owner: Int, key: String, value: String) {
        if(owner != attempt || attempt == 0) return
        val allowed = when(key) {
            "peer","peer_poll" -> setOf("NEW","CONNECTING","CONNECTED","DISCONNECTED","FAILED","CLOSED")
            "ice" -> setOf("NEW","CHECKING","CONNECTED","COMPLETED","DISCONNECTED","FAILED","CLOSED")
            "gathering" -> setOf("NEW","GATHERING","COMPLETE")
            "signaling" -> setOf("STABLE","HAVE_LOCAL_OFFER","HAVE_LOCAL_PRANSWER","HAVE_REMOTE_OFFER","HAVE_REMOTE_PRANSWER","CLOSED")
            "receiving" -> setOf("true","false")
            else -> return
        }
        val safe = if(value in allowed) value else "unknown"
        if(callbacks.put(key,safe) != safe) append("$key=$safe")
    }

    @Synchronized fun polledPeer(value: String) = state(attempt,"peer_poll",value)

    private fun enumValue(value: Any?,allowed: Set<String>): String =
        when {
            value == null -> "missing"
            value is String && value in allowed -> value
            else -> "unknown"
        }

    private fun flag(value: Any?): String = (value as? Boolean)?.toString() ?: "?"
    private fun number(value: Any?): String =
        (value as? Number)?.toDouble()?.takeIf { it.isFinite() && it >= 0.0 }
            ?.toString() ?: "?"

    @Synchronized fun observe(stats: Map<String,RTCStats>,local: String,remote: String) {
        if(attempt == 0) return
        val transports = stats.values.filter { it.type == "transport" }.sortedBy { it.id }
        val ids = transports.take(4).map { it.id to (it.members["selectedCandidatePairId"] as? String) }
        val changed = lastIds != null && ids != lastIds
        if(changed) pairChanges++
        lastIds = ids
        val states = ArrayList<String>()
        val counters = ArrayList<String>()
        for((index,transport) in transports.take(4).withIndex()) {
            val m = transport.members
            val pairId = m["selectedCandidatePairId"] as? String
            val pair = stats[pairId]
            val pm = pair?.members.orEmpty()
            fun candidate(key: String,side: String,expected: String): String {
                val c = stats[pm[key] as? String] ?: return "missing"
                val cm = c.members
                val type = enumValue(cm["candidateType"],setOf("host","srflx","prflx","relay"))
                val protocol = enumValue(cm["protocol"],setOf("udp","tcp"))
                val address = cm["address"] ?: cm["ip"]
                val match = if(address == null) "?" else (address == expected).toString()
                return "type=$type,protocol=$protocol,address_match=$match,record_ok=${c.type == side}"
            }
            val pairState = when {
                pairId == null -> "not_selected"
                pair == null -> "missing"
                pair.type != "candidate-pair" -> "wrong_record_type"
                else -> enumValue(pm["state"],setOf("frozen","waiting","in-progress","failed","succeeded"))
            }
            states.add("transport[$index]: dtls=" +
                enumValue(m["dtlsState"],setOf("new","connecting","connected","closed","failed")) +
                " ice=" + enumValue(m["iceState"],setOf("new","checking","connected","completed","disconnected","failed","closed")) +
                " pair=$pairState nominated=${flag(pm["nominated"])} writable=${flag(pm["writable"])}" +
                " local(${candidate("localCandidateId","local-candidate",local)})" +
                " remote(${candidate("remoteCandidateId","remote-candidate",remote)})")
            val fields = listOf("requestsSent","requestsReceived","responsesSent","responsesReceived",
                "consentRequestsSent","packetsSent","packetsReceived","bytesSent","bytesReceived",
                "currentRoundTripTime","totalRoundTripTime","packetsDiscardedOnSend")
            counters.add("transport[$index] " + fields.joinToString(" ") { "$it=${number(pm[it])}" } +
                " selectedCandidatePairChanges=${number(m["selectedCandidatePairChanges"])}")
        }
        val status = "transports=${transports.size} " + states.joinToString(" | ")
        val stamp = time()
        observed = "$stamp Versuch=$attempt pair_changes_observed=$pairChanges $status\n" +
            counters.joinToString("\n")
        if(status != lastStates || changed) append("RTCStats pair_changed=$changed $status")
        lastStates = status
    }

    // Nur nach erfolgreicher unveränderter MediaProgress.from-Prüfung.
    @Synchronized fun markValidated() { validated = observed }

    @Synchronized fun terminal(outcome: String,lastAliveAgeMs: Long?) {
        // outcome wird ausschließlich aus festen internen Codes gebildet.
        ending = "${time()} $outcome last_alive_sent_age_ms=${lastAliveAgeMs ?: "?"}"
        append("Sitzungsende $ending")
    }

    @Synchronized fun text(): String = if(attempt == 0) "" else buildString {
        appendLine("ICE-Diagnose (Zustände und letzte Snapshots; keine Adressen oder Stats-IDs)")
        events.forEach { appendLine(it) }
        if(dropped > 0) appendLine("Ältere ICE-Ereignisse verworfen: $dropped")
        appendLine("Sitzungsende: ${ending ?: "?"}")
        appendLine("Letzte Beobachtung: ${observed ?: "?"}")
        appendLine("Letzte bestandene Paarprüfung: ${validated ?: "?"}")
    }
}
