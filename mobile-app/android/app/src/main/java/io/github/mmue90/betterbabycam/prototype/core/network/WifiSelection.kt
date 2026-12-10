package io.github.mmue90.betterbabycam.prototype.core.network

// Reine Entscheidungslogik, ohne Android-API oder Adressen im Fehlertext.
internal enum class WifiSelectionIssue { PERMISSION, NONE, MULTIPLE, CAPABILITIES, VPN }
internal class WifiSelectionException(val issue: WifiSelectionIssue) : IllegalStateException(issue.name)
internal data class WifiCandidate<T>(
    val network: T,
    val known: Boolean,
    val wifi: Boolean,
    val vpn: Boolean,
    val notVpn: Boolean,
) {
    val eligible: Boolean get() = known && wifi && !vpn && notVpn
}

internal fun <T> chooseWifi(
    default: WifiCandidate<T>?,
    available: () -> List<WifiCandidate<T>>,
): T {
    if (default != null) {
        if (!default.known) throw WifiSelectionException(WifiSelectionIssue.CAPABILITIES)
        if (default.vpn) throw WifiSelectionException(WifiSelectionIssue.VPN)
        if (default.eligible) return default.network
    }
    val candidates = available()
    // Nur explizit zulässiges WLAN; nie aus einem aktiven VPN ausweichen.
    val eligible = candidates.filter { it.eligible }.distinctBy { it.network }
    if (eligible.size > 1) throw WifiSelectionException(WifiSelectionIssue.MULTIPLE)
    if (eligible.isEmpty()) {
        val issue = if (candidates.any { !it.known }) WifiSelectionIssue.CAPABILITIES else WifiSelectionIssue.NONE
        throw WifiSelectionException(issue)
    }
    return eligible.single().network
}
