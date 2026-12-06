package io.github.mmue90.betterbabycam.prototype.core.monitoring

// Nur technische Kategorien und Zähler, keine IP, ID, Nutzdaten oder Exception-Texte.
internal enum class SessionFailure(val label: String) {
    TRANSPORT("Transport geschlossen"),
    ROUTE_CHANGED("WLAN-Route geändert"),
    AUTHENTICATION("Authentifizierung/Version"),
    CONNECT_TIMEOUT("Verbindungs-/Hello-Frist"),
    HEARTBEAT_TIMEOUT("Heartbeat-Frist"),
    ACK_TIMEOUT("ACK-Frist"),
    BOTH_TIMEOUT("Heartbeat- und ACK-Frist"),
    STATUS_TIMEOUT("Statusanfrage-Frist"),
    SEND_FAILED("Sendeanforderung fehlgeschlagen"),
    WRITE_TIMEOUT("Sendebestätigung fehlt/ungültig"),
    STALE_FRAME("Verspätete Empfangsverarbeitung"),
    PROTOCOL("Protokollfehler"),
    LIMIT("Raten-/Puffergrenze"),
    PEER_ERROR("Fehlermeldung der Gegenstelle"),
    SEQUENCE_LIMIT("Sequenzgrenze"),
}

internal data class SessionDiagnostics(
    val attempts: Long = 0,
    val failures: Long = 0,
    val lastFailure: SessionFailure? = null,
    val lastCloseCode: Int? = null,
) {
    fun started() = copy(attempts = attempts + 1)
    fun failed(reason: SessionFailure, code: Int) =
        copy(failures = failures + 1,lastFailure = reason,lastCloseCode = code)
}
