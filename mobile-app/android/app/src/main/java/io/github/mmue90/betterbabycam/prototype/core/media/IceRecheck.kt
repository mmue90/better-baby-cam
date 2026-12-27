package io.github.mmue90.betterbabycam.prototype.core.media

import org.webrtc.RTCStats

// Identitäten nur im RAM, niemals im Diagnoseexport. Eine Nachprüfung
// gilt ausschließlich für genau den zuletzt strikt bestätigten Transport.
internal data class IcePath(val transport: String,val pair: String,val local: String,val remote: String,
                            val localPort: Int?,val remotePort: Int?)
internal data class IceObservation(val path: IcePath,val state: String,val eligible: Boolean) {
    companion object {
        fun read(stats: Map<String,RTCStats>,local: String,remote: String): IceObservation? {
            val t = stats.values.filter { it.type == "transport" }.singleOrNull() ?: return null
            val id = t.members["selectedCandidatePairId"] as? String ?: return null
            val p = stats[id]?.takeIf { it.type == "candidate-pair" } ?: return null
            val l = stats[p.members["localCandidateId"] as? String] ?: return null
            val r = stats[p.members["remoteCandidateId"] as? String] ?: return null
            fun host(c: RTCStats,type: String,address: String) = c.type == type &&
                c.members["candidateType"] == "host" && c.members["protocol"] == "udp" &&
                (c.members["address"] ?: c.members["ip"]) == address
            fun port(c: RTCStats) = (c.members["port"] as? Number)?.toInt()?.takeIf { it in 1..65535 }
            val lp = port(l); val rp = port(r)
            val state = p.members["state"] as? String ?: return null
            return IceObservation(IcePath(t.id,id,l.id,r.id,lp,rp),state,
                t.members["dtlsState"] == "connected" && t.members["iceState"] in listOf("connected","completed") &&
                p.members["nominated"] == true && p.members["writable"] == true &&
                lp != null && rp != null && host(l,"local-candidate",local) && host(r,"remote-candidate",remote))
        }
    }
}

internal class IceRecheck(private val clock: () -> Long) {
    companion object { const val LIMIT_MS = 1000L; const val INTERVAL_MS = 100L }
    private var verified: IceObservation? = null
    private var started: Long? = null
    val pending: Boolean get() = started != null
    fun remember(value: IceObservation?) { check(!pending); verified = value }
    fun begin(value: IceObservation?): Boolean {
        val old = verified ?: return false
        if(pending || !old.eligible || old.state != "succeeded" ||
            value == null || !value.eligible || value.path != old.path || value.state != "in-progress") return false
        started = clock()
        return true
    }
    fun delay(attempt: Int) = when(attempt) {
        0 -> 15L
        1 -> 30L
        2 -> 60L
        else -> INTERVAL_MS
    }
    fun remaining(): Long = started?.let { (LIMIT_MS-(clock()-it)).coerceAtLeast(0) } ?: 0
    // false = nochmals prüfen; jede andere Abweichung ist fatal.
    fun inspect(value: IceObservation?): Boolean {
        if(!pending || remaining() <= 0 || value == null || !value.eligible || value.path != verified?.path)
            throw MediaStatsException(MediaStatsIssue.PAIR_NOT_SUCCEEDED)
        return when(value.state) {
            "in-progress" -> false
            "succeeded" -> true
            else -> throw MediaStatsException(MediaStatsIssue.PAIR_NOT_SUCCEEDED)
        }
    }
    fun complete(value: IceObservation) {
        check(inspect(value))
        started = null
        verified = value
    }
}
