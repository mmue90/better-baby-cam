package io.github.mmue90.betterbabycam.prototype.core.media

// libwebrtc AdapterType-Bits. UNKNOWN ist 0 und daher nicht über diese Maske filterbar.
// ANY bezeichnet den Fallback bei fehlender Enumeration auf die OS-Standardroute.
internal const val ICE_ADAPTER_WIFI = 1 shl 1
internal const val ICE_ADAPTER_ANY = 1 shl 5

internal fun mediaIceIgnoreMask(allowDefaultRoute: Boolean): Int {
    val allowed = ICE_ADAPTER_WIFI or (if(allowDefaultRoute) ICE_ADAPTER_ANY else 0)
    return Int.MAX_VALUE and allowed.inv()
}

// Gerätebefund A/B: die native Maske filtert auf GrapheneOS auch das nutzbare WLAN.
// Die alte Maske bleibt als Vergleich in der lokalen Diagnose und für den
// restriktiven Versuch ohne bestätigtes Standardnetz erhalten.
internal fun mediaLabIceIgnoreMask(confirmedDefaultWifi: Boolean): Int =
    if(confirmedDefaultWifi) 0 else mediaIceIgnoreMask(false)


// Maximal zwei lokale Answer-Versuche innerhalb eines gemeinsamen Budgets.
// Nur fehlende Kandidaten sind wiederholbar; kein Retry bei Sicherheitsfehlern.
internal const val A3B_ANSWER_BUDGET_MS = 25000L
internal fun mayRetryLocalIce(attempt: Int,issue: SdpIssue,remainingMs: Long): Boolean =
    attempt == 1 && remainingMs >= 8000L && issue in setOf(
        SdpIssue.NO_CANDIDATES,SdpIssue.NO_WLAN_CANDIDATES,SdpIssue.BUNDLE_NO_WLAN_CANDIDATE)

internal fun describeIceCandidates(sdp: String,address: String): String {
    require(sdp.length <= 65536)
    val counts = IntArray(5)
    for(line in sdp.lineSequence().filter { it.startsWith("a=candidate:") }) {
        val f = line.trimEnd('\r').split(Regex("\\s+"))
        val index = when {
            f.size < 8 || f[1] != "1" || !f[2].equals("udp",true) ||
                (f[5].toIntOrNull() ?: 0) !in 1..65535 || f[6] != "typ" || f[7] != "host" ||
                f.drop(8).any { it.equals("raddr",true) || it.equals("rport",true) } -> 4
            f[4] == address -> 0
            f[4].endsWith(".local",true) -> 1
            ':' in f[4] -> 2
            else -> 3
        }
        counts[index]++
    }
    return "WLAN=${counts[0]}, mDNS=${counts[1]}, IPv6=${counts[2]}, andere Adresse=${counts[3]}, anderes Profil=${counts[4]}"
}
