package io.github.mmue90.betterbabycam.prototype.core.protocol

import com.google.gson.GsonBuilder
import com.google.gson.Strictness
import com.google.gson.stream.JsonReader
import com.google.gson.stream.JsonToken
import java.io.StringReader
import java.nio.ByteBuffer
import java.nio.charset.CodingErrorAction

// Gson nur als strikter JSON-Tokenizer; Feldtypen und Duplikate explizit prüfen.
internal object MessageCodec {
    private val gson = GsonBuilder().serializeNulls().setStrictness(Strictness.STRICT).create()
    private val uuid = Regex("[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
    private val hex = Regex("[0-9a-f]{64}")
    private val integer = Regex("0|[1-9][0-9]*")
    private fun demand(ok: Boolean) { if (!ok) throw ProtocolException() }

    fun decode(bytes: ByteArray, sender: LabRole, child: Boolean = false): LabMessage {
        if (bytes.size > MAX_MESSAGE_BYTES) throw ProtocolException(1009)
        val text = try {
            Charsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
                .onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(bytes)).toString()
        } catch (_: java.nio.charset.CharacterCodingException) { throw ProtocolException(1007) }
        return try {
            JsonReader(StringReader(text)).use { r ->
                r.strictness = Strictness.STRICT
                val obj = readObject(r, 1)
                demand(r.peek() == JsonToken.END_DOCUMENT)
                parse(obj, sender, child)
            }
        } catch (e: ProtocolException) { throw e }
        catch (_: Exception) { throw ProtocolException() }
    }

    private fun readObject(r: JsonReader, depth: Int): Map<String, Any?> {
        demand(depth <= 6 && r.peek() == JsonToken.BEGIN_OBJECT)
        val out = linkedMapOf<String, Any?>()
        r.beginObject()
        while (r.hasNext()) {
            val name = r.nextName()
            demand(!out.containsKey(name))
            out[name] = when (r.peek()) {
                JsonToken.BEGIN_OBJECT -> readObject(r, depth + 1)
                JsonToken.STRING -> r.nextString()
                JsonToken.BOOLEAN -> r.nextBoolean()
                JsonToken.NULL -> { r.nextNull(); null }
                JsonToken.NUMBER -> {
                    val raw = r.nextString()
                    demand(integer.matches(raw))
                    val value = raw.toLongOrNull() ?: throw ProtocolException()
                    demand(value <= MAX_INTEGER)
                    value
                }
                else -> throw ProtocolException()
            }
        }
        r.endObject()
        return out
    }

    private fun Map<String, Any?>.str(key: String): String = this[key] as? String ?: throw ProtocolException()
    private fun Map<String, Any?>.id(key: String): String = str(key).also { demand(uuid.matches(it)) }
    private fun Map<String, Any?>.nullableId(key: String): String? = if (this[key] == null) null else id(key)
    private fun Map<String, Any?>.num(key: String): Long = this[key] as? Long ?: throw ProtocolException()
    private fun Map<String, Any?>.nullableNum(key: String): Long? = if (this[key] == null) null else num(key)
    private fun Map<String, Any?>.bool(key: String): Boolean = this[key] as? Boolean ?: throw ProtocolException()
    private fun Map<String, Any?>.nullableBool(key: String): Boolean? = if (this[key] == null) null else bool(key)
    @Suppress("UNCHECKED_CAST")
    private fun Map<String, Any?>.obj(key: String): Map<String, Any?> =
        this[key] as? Map<String, Any?> ?: throw ProtocolException()
    private fun Map<String, Any?>.fields(vararg names: String) = demand(keys == names.toSet())
    private fun Map<String, Any?>.health(): Health = obj("health").run {
        fields("camera","microphone","motion_detector","sound_detector","last_frame_age_ms","last_audio_age_ms")
        Health(bool("camera"),bool("microphone"),bool("motion_detector"),bool("sound_detector"),
            nullableNum("last_frame_age_ms"),nullableNum("last_audio_age_ms"))
    }
    private fun Map<String, Any?>.battery(): Battery = obj("battery").run {
        fields("percent","measurement_valid","external_power","charging")
        val b = Battery(nullableNum("percent"),bool("measurement_valid"),nullableBool("external_power"),nullableBool("charging"))
        demand(b.measurementValid == (b.percent != null) &&
            (b.percent == null || b.percent in 0..100) && (b.charging != true || b.externalPower == true))
        b
    }
    private fun Map<String, Any?>.event(): LabEvent = obj("event").run {
        fields("motion","sound"); LabEvent(bool("motion"),bool("sound"))
    }
    private fun parse(m: Map<String, Any?>, sender: LabRole, child: Boolean = false): LabMessage {
        val common = setOf("profile","version","type","sender_id","boot_id","session_id")
        fun exact(vararg additional: String) = demand(m.keys == common + additional)
        fun role(expected: LabRole) = demand(sender == expected)
        fun sequence() = m.num("sequence").also { demand(it >= 1) }
        fun nonce() = m.str("nonce").also { demand(hex.matches(it)) }
        if (m.str("profile") != PROFILE || m.num("version") != 1L) throw ProtocolException(incompatible = true)
        val type = m.str("type")
        val env = Envelope(m.id("sender_id"),m.id("boot_id"),m.nullableId("session_id"))
        demand((env.sessionId == null) == (type == "hello_request"))
        val body = when (type) {
            "hello_request" -> { role(LabRole.PARENT); exact("target_id","nonce"); LabBody.HelloRequest(m.id("target_id"),nonce()) }
            "hello_response" -> { role(LabRole.SIMULATOR); exact("target_id","nonce","simulated"); demand(m.bool("simulated") != child); LabBody.HelloResponse(m.id("target_id"),nonce()) }
            "heartbeat" -> {
                val health = if (sender == LabRole.SIMULATOR) {
                    exact("sequence","uptime_ms","state","health"); m.health()
                } else { exact("sequence","uptime_ms","state"); null }
                val state = m.str("state")
                demand(state in setOf("monitoring","degraded"))
                if (health != null) demand((state == "monitoring") == health.healthy)
                LabBody.Heartbeat(sequence(),m.num("uptime_ms"),state,health)
            }
            "heartbeat_ack" -> { exact("sequence"); LabBody.Ack(sequence()) }
            "get_status" -> { role(LabRole.PARENT); exact("request_id"); LabBody.GetStatus(m.id("request_id")) }
            "status" -> {
                role(LabRole.SIMULATOR)
                if (child) exact("request_id","simulated","health","battery","event","supervision")
                else exact("request_id","simulated","health","battery","event")
                demand(m.bool("simulated") != child)
                val health = m.health()
                val supervision = if (child) m.str("supervision").also {
                    demand(it in setOf("MONITORING","VERIFYING","IPC_LOST","MEDIA_UNHEALTHY","CORE_UNAVAILABLE"))
                    demand((it == "MONITORING") == health.healthy)
                } else null
                LabBody.Status(m.nullableId("request_id"),health,m.battery(),m.event(),supervision)
            }
            "error" -> {
                role(LabRole.SIMULATOR); exact("code","request_id")
                val code = m.str("code")
                demand(code in setOf("busy","unsupported","invalid_request","internal_error"))
                LabBody.Error(code,m.nullableId("request_id"))
            }
            else -> throw ProtocolException()
        }
        return LabMessage(env,body)
    }
    private fun Health.wire() = mapOf("camera" to camera,"microphone" to microphone,
        "motion_detector" to motionDetector,"sound_detector" to soundDetector,
        "last_frame_age_ms" to lastFrameAgeMs,"last_audio_age_ms" to lastAudioAgeMs)
    fun encode(message: LabMessage, sender: LabRole): ByteArray {
        val e = message.envelope
        val m = linkedMapOf<String, Any?>("profile" to PROFILE,"version" to 1,
            "sender_id" to e.senderId,"boot_id" to e.bootId,"session_id" to e.sessionId)
        fun fields(type: String, vararg pairs: Pair<String, Any?>) { m["type"] = type; m.putAll(pairs) }
        when (val b = message.body) {
            is LabBody.HelloRequest -> fields("hello_request","target_id" to b.targetId,"nonce" to b.nonce)
            is LabBody.HelloResponse -> fields("hello_response","target_id" to b.targetId,"nonce" to b.nonce,"simulated" to true)
            is LabBody.Heartbeat -> {
                fields("heartbeat","sequence" to b.sequence,"uptime_ms" to b.uptimeMs,"state" to b.state)
                b.health?.let { m["health"] = it.wire() }
            }
            is LabBody.Ack -> fields("heartbeat_ack","sequence" to b.sequence)
            is LabBody.GetStatus -> fields("get_status","request_id" to b.requestId)
            is LabBody.Status -> fields("status","request_id" to b.requestId,"simulated" to true,
                "health" to b.health.wire(),"battery" to mapOf("percent" to b.battery.percent,
                    "measurement_valid" to b.battery.measurementValid,"external_power" to b.battery.externalPower,
                    "charging" to b.battery.charging),
                "event" to mapOf("motion" to b.event.motion,"sound" to b.event.sound))
            is LabBody.Error -> fields("error","code" to b.code,"request_id" to b.requestId)
        }
        return gson.toJson(m).toByteArray(Charsets.UTF_8).also { decode(it,sender) }
    }
}
