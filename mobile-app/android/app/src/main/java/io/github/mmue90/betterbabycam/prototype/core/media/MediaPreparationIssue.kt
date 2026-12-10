package io.github.mmue90.betterbabycam.prototype.core.media

// Keine Rohfehler oder Adressen aus Netzwerk-, TLS- oder Identitätsprüfungen anzeigen.
internal enum class MediaPrepIssue(private val description: String) {
    ADDRESS("Gespeicherte Serveradresse ungültig."),
    WIFI_SELECTION("Kein eindeutig auswählbares WLAN oder aktives VPN."),
    LOCAL_ROUTE("Keine zulässige direkte WLAN-Route zum Sender."),
    ROUTE_CHANGED("WLAN oder direkte Route nicht mehr bestätigt."),
    NO_DEFAULT_NETWORK("Android meldet kein aktives Standardnetz. Offline-WLAN weiter verwenden bestätigen."),
    OTHER_DEFAULT_NETWORK("Android verwendet nicht das ausgewählte WLAN als Standardnetz."),
    CELLULAR("Zusätzliches Mobilfunknetz aktiv."),
    VPN("Zusätzliches VPN aktiv."),
    ETHERNET("Zusätzliches Ethernet-Netz aktiv."),
    OTHER_INTERNET("Weiteres Netz mit Internet-Fähigkeit aktiv."),
    NETWORK_UNKNOWN("Eigenschaften eines weiteren Netzes nicht verfügbar."),
    IDENTITY("Gespeicherte Laboridentität fehlt oder konnte nicht validiert werden."),
    TLS_CONTEXT("Labor-TLS-Kontext konnte nicht aufgebaut werden."),
    WIFI_SOCKET("WLAN-gebundener Socket konnte nicht erstellt werden.");

    fun message(): String = "[$name]: $description"
}
internal enum class MediaDefaultNetwork { WIFI, NONE, OTHER }
internal class MediaPreparationException(val issue: MediaPrepIssue) : IllegalStateException(issue.message())

internal fun <T> mediaPrepare(issue: MediaPrepIssue, action: () -> T): T = try {
    action()
} catch(e: MediaPreparationException) {
    throw e
} catch(_: Exception) {
    throw MediaPreparationException(issue)
}

// Keine Änderung des bisherigen booleschen Zulassungsvertrags.
internal fun mediaIsolationIssue(
    routeValid: Boolean,
    default: MediaDefaultNetwork,
    competitors: List<MediaPrepIssue>,
): MediaPrepIssue? = when {
    !routeValid -> MediaPrepIssue.ROUTE_CHANGED
    default == MediaDefaultNetwork.NONE -> MediaPrepIssue.NO_DEFAULT_NETWORK
    default == MediaDefaultNetwork.OTHER -> MediaPrepIssue.OTHER_DEFAULT_NETWORK
    else -> competitors.firstOrNull()
}
