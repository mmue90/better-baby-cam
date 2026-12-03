package io.github.mmue90.betterbabycam.prototype.core.security

import com.google.gson.Strictness
import com.google.gson.stream.JsonReader
import com.google.gson.stream.JsonToken
import java.io.StringReader
import java.nio.ByteBuffer
import java.nio.charset.CodingErrorAction

internal const val MAX_IMPORT_BYTES = 65536
internal class IdentityException(message: String) : IllegalArgumentException(message)
internal fun requireIdentity(ok: Boolean, message: String = "Ungültige Laboridentität.") {
    if (!ok) throw IdentityException(message)
}
internal val uuidPattern = Regex("[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
internal val pinPattern = Regex("[0-9a-f]{64}")
internal data class LabPeer(val id: String, val dnsName: String, val port: Int, val pin: String)
internal data class PeerManifest(val clientId: String, val clientPin: String, val caFingerprint: String, val peers: List<LabPeer>) {
    fun peer(id: String): LabPeer = peers.singleOrNull { it.id == id }
        ?: throw IdentityException("Server nicht zugelassen.")
}
internal object PeerManifestCodec {
    fun decode(bytes: ByteArray): PeerManifest {
        requireIdentity(bytes.size in 1..MAX_IMPORT_BYTES)
        val text = Charsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
            .onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(bytes)).toString()
        return JsonReader(StringReader(text)).use { r ->
            r.strictness = Strictness.STRICT
            var id: String? = null
            var pin: String? = null
            var ca: String? = null
            var peers: List<LabPeer>? = null
            fields(r) { name ->
                when (name) {
                    "client_id" -> id = string(r,uuidPattern)
                    "client_spki_sha256" -> pin = string(r,pinPattern)
                    "ca_sha256" -> ca = string(r,pinPattern)
                    "servers" -> {
                        val list = mutableListOf<LabPeer>()
                        requireIdentity(r.peek() == JsonToken.BEGIN_ARRAY)
                        r.beginArray()
                        while (r.hasNext()) {
                            requireIdentity(list.size < 4)
                            list.add(peer(r))
                        }
                        r.endArray()
                        requireIdentity(list.isNotEmpty() && list.map { it.id }.toSet().size == list.size &&
                            list.map { it.pin }.toSet().size == list.size)
                        peers = list.toList()
                    }
                    else -> throw IdentityException("Unbekanntes Feld in peers.json.")
                }
            }
            requireIdentity(r.peek() == JsonToken.END_DOCUMENT)
            val client = id ?: throw IdentityException("Client-ID fehlt.")
            val clientPin = pin ?: throw IdentityException("Client-Pin fehlt.")
            val servers = peers ?: throw IdentityException("Serverliste fehlt.")
            requireIdentity(servers.none { it.id == client || it.pin == clientPin })
            PeerManifest(client,clientPin,ca ?: throw IdentityException("CA-Fingerprint fehlt."),servers)
        }
    }
    private fun fields(r: JsonReader, field: (String) -> Unit) {
        requireIdentity(r.peek() == JsonToken.BEGIN_OBJECT)
        val seen = mutableSetOf<String>()
        r.beginObject()
        while (r.hasNext()) {
            val name = r.nextName()
            requireIdentity(seen.add(name),"Doppeltes Feld in peers.json.")
            field(name)
        }
        r.endObject()
    }
    private fun string(r: JsonReader, pattern: Regex): String {
        requireIdentity(r.peek() == JsonToken.STRING)
        return r.nextString().also { requireIdentity(pattern.matches(it)) }
    }
    private fun peer(r: JsonReader): LabPeer {
        var id: String? = null
        var dns: String? = null
        var port: Int? = null
        var pin: String? = null
        fields(r) { name ->
            when (name) {
                "server_id" -> id = string(r,uuidPattern)
                "dns_name" -> dns = string(r,Regex("lab-[0-9a-f-]{36}\\.babycam\\.test"))
                "spki_sha256" -> pin = string(r,pinPattern)
                "port" -> {
                    requireIdentity(r.peek() == JsonToken.NUMBER)
                    val value = r.nextString()
                    requireIdentity(Regex("[1-9][0-9]{0,4}").matches(value))
                    port = value.toInt().also { requireIdentity(it in 1024..65535) }
                }
                else -> throw IdentityException("Unbekanntes Serverfeld.")
            }
        }
        val server = id ?: throw IdentityException("Server-ID fehlt.")
        val expected = "lab-$server.babycam.test"
        requireIdentity(dns == expected)
        return LabPeer(server,expected,port ?: throw IdentityException("Port fehlt."),
            pin ?: throw IdentityException("Server-Pin fehlt."))
    }
}
