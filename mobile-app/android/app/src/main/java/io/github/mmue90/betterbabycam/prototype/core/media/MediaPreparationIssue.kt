package io.github.mmue90.betterbabycam.prototype.core.media

import io.github.mmue90.betterbabycam.prototype.core.network.WifiSelectionException
import io.github.mmue90.betterbabycam.prototype.core.network.WifiSelectionIssue

// Keine Rohfehler oder Adressen aus Netzwerk-, TLS- oder Identitätsprüfungen anzeigen.
internal enum class MediaPrepIssue(private val description: String) {
    ADDRESS("Gespeicherte Serveradresse ungültig."),
    WIFI_SELECTION("WLAN-Auswahl fehlgeschlagen."),
    WIFI_PERMISSION("Netzwerkzugriff der App prüfen (GrapheneOS: Netzwerkberechtigung)."),
    WIFI_NONE("Android meldet kein zulässiges WLAN. Verbindung und App-Netzwerkberechtigung prüfen."),
    WIFI_MULTIPLE("Mehrere WLAN-Netze verfügbar, aber keines als zulässiges Standard-WLAN bestätigt."),
    WIFI_CAPABILITIES("Android meldet unvollständige Netzwerkeigenschaften. WLAN-Verbindung prüfen."),
    LOCAL_ROUTE("Keine zulässige direkte WLAN-Route zum Sender."),
    ROUTE_CHANGED("WLAN oder direkte Route nicht mehr bestätigt."),
    OTHER_DEFAULT_NETWORK("Android verwendet ein anderes Standardnetz. WLAN als Standardnetz auswählen."),
    ICE_DEFAULT_ROUTE_LOST("WLAN nicht mehr als Standardnetz bestätigt. ICE-Versuch ohne Adaptermaske beendet."),
    CELLULAR("Mobilfunknetz aktiv, ohne dass WLAN als Standardnetz bestätigt ist."),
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
} catch(e: WifiSelectionException) {
    val mapped = when(e.issue) {
        WifiSelectionIssue.PERMISSION -> MediaPrepIssue.WIFI_PERMISSION
        WifiSelectionIssue.NONE -> MediaPrepIssue.WIFI_NONE
        WifiSelectionIssue.MULTIPLE -> MediaPrepIssue.WIFI_MULTIPLE
        WifiSelectionIssue.CAPABILITIES -> MediaPrepIssue.WIFI_CAPABILITIES
        WifiSelectionIssue.VPN -> MediaPrepIssue.VPN
    }
    throw MediaPreparationException(mapped)
} catch(_: Exception) {
    throw MediaPreparationException(issue)
}

// Normales Heim-WLAN mit Internet und Mobilfunk im Hintergrund ist zulässig.
// Die direkte WLAN-Route muss bestätigt sein; kein Ausweichen auf ein anderes Standardnetz.
internal fun mediaIsolationIssue(
    routeValid: Boolean,
    default: MediaDefaultNetwork,
    competitors: List<MediaPrepIssue>,
    defaultRouteRequired: Boolean = false,
): MediaPrepIssue? = when {
    !routeValid -> MediaPrepIssue.ROUTE_CHANGED
    default == MediaDefaultNetwork.OTHER -> MediaPrepIssue.OTHER_DEFAULT_NETWORK
    defaultRouteRequired && default != MediaDefaultNetwork.WIFI -> MediaPrepIssue.ICE_DEFAULT_ROUTE_LOST
    else -> competitors.firstOrNull { it != MediaPrepIssue.CELLULAR || default != MediaDefaultNetwork.WIFI }
}
