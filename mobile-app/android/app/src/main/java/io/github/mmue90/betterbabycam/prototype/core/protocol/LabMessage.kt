package io.github.mmue90.betterbabycam.prototype.core.protocol

internal const val PROFILE = "babycam.lab"
internal const val MAX_INTEGER = 9007199254740991L
internal const val MAX_MESSAGE_BYTES = 16384

internal enum class LabRole { PARENT, SIMULATOR }
internal data class Envelope(val senderId: String, val bootId: String, val sessionId: String?)
internal data class Health(
    val camera: Boolean, val microphone: Boolean,
    val motionDetector: Boolean, val soundDetector: Boolean,
    val lastFrameAgeMs: Long?, val lastAudioAgeMs: Long?,
) {
    val healthy: Boolean get() = camera && microphone && motionDetector && soundDetector &&
        lastFrameAgeMs != null && lastFrameAgeMs in 0..2000 &&
        lastAudioAgeMs != null && lastAudioAgeMs in 0..1000
}
internal data class Battery(
    val percent: Long?, val measurementValid: Boolean,
    val externalPower: Boolean?, val charging: Boolean?,
)
internal data class LabEvent(val motion: Boolean, val sound: Boolean) {
    fun windowLabel(confirmed: Boolean): String = when {
        !confirmed -> "nicht bestätigt"
        motion && sound -> "Bewegung und Geräusch"
        motion -> "Bewegung"
        sound -> "Geräusch"
        else -> "kein Ereignis"
    }
}
internal sealed interface LabBody {
    data class HelloRequest(val targetId: String, val nonce: String) : LabBody
    data class HelloResponse(val targetId: String, val nonce: String) : LabBody
    data class Heartbeat(val sequence: Long, val uptimeMs: Long, val state: String, val health: Health?) : LabBody
    data class Ack(val sequence: Long) : LabBody
    data class GetStatus(val requestId: String) : LabBody
    data class Status(val requestId: String?, val health: Health, val battery: Battery, val event: LabEvent, val supervision: String? = null) : LabBody
    data class Error(val code: String, val requestId: String?) : LabBody
}
internal data class LabMessage(val envelope: Envelope, val body: LabBody)
internal class ProtocolException(val closeCode: Int = 1002, val incompatible: Boolean = false) : IllegalArgumentException("Ungültige Labornachricht")
