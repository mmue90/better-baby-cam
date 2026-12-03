package io.github.mmue90.betterbabycam.prototype.core.network

// In-Process-Simulation und authentifizierter WSS-Transport.
// Zukünftiger WSS-Adapter muss Open erst nach vollständiger mTLS-/Peerprüfung melden.
// Alle Aufrufe serialisiert; poll/send/open/close dürfen nicht blockieren.
// send=true bedeutet lokale Übergabe an den Sendepfad, nicht Empfang am Peer.
// Vor WSS-Anbindung tatsächlichen Sendefortschritt und Queue-/Timeout-Limits nachweisen.
internal sealed interface TransportEvent {
    val generation: Long
    data class Open(override val generation: Long) : TransportEvent
    data class Frame(override val generation: Long, val bytes: ByteArray, val receivedAt: Long? = null) : TransportEvent
    data class Sent(override val generation: Long, val sequence: Long, val startedAt: Long, val finishedAt: Long) : TransportEvent
    data class Closed(override val generation: Long, val code: Int = 1000) : TransportEvent
    data class AuthFailure(override val generation: Long) : TransportEvent
}
internal interface CameraTransport {
    val confirmsWrites: Boolean get() = false
    fun open(generation: Long, now: Long)
    fun poll(now: Long): List<TransportEvent>
    fun send(bytes: ByteArray, now: Long): Boolean
    fun close(code: Int)
}
