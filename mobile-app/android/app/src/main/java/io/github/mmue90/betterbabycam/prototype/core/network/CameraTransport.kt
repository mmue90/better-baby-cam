package io.github.mmue90.betterbabycam.prototype.core.network

// Nur In-Process-Transport in Abschnitt 1. Kein Netzwerk und kein TLS-Nachweis.
// Zukünftiger WSS-Adapter muss Open erst nach vollständiger mTLS-/Peerprüfung melden.
// Alle Aufrufe serialisiert; poll/send/open/close dürfen nicht blockieren.
// send=true bedeutet lokale Übergabe an den Sendepfad, nicht Empfang am Peer.
// Vor WSS-Anbindung tatsächlichen Sendefortschritt und Queue-/Timeout-Limits nachweisen.
internal sealed interface TransportEvent {
    val generation: Long
    data class Open(override val generation: Long) : TransportEvent
    data class Frame(override val generation: Long, val bytes: ByteArray) : TransportEvent
    data class Closed(override val generation: Long) : TransportEvent
    data class AuthFailure(override val generation: Long) : TransportEvent
}
internal interface CameraTransport {
    fun open(generation: Long, now: Long)
    fun poll(now: Long): List<TransportEvent>
    fun send(bytes: ByteArray, now: Long): Boolean
    fun close(code: Int)
}
