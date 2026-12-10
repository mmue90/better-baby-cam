package io.github.mmue90.betterbabycam.prototype.core.media

import com.google.gson.Gson
import com.google.gson.Strictness
import com.google.gson.stream.JsonReader
import com.google.gson.stream.JsonToken
import java.io.InputStream
import java.io.OutputStream
import java.io.StringReader
import java.nio.ByteBuffer
import java.nio.charset.CodingErrorAction

internal const val MEDIA_LAB_ALPN = "babycam-media-lab/1"
private const val LIMIT = 65536

// Eigenes, nur synthetisches Laborprofil. Keine Änderung des WSS-v1-Vertrags.
internal object MediaLabSignaling {
    fun encode(kind: String,sdp: String? = null): ByteArray {
        require((kind in listOf("offer","answer")) == (sdp != null))
        require(kind in listOf("offer","answer","stop","done"))
        val fields = linkedMapOf("type" to kind)
        if (sdp != null) fields["sdp"] = sdp
        return (Gson().toJson(fields)+"\n").toByteArray(Charsets.UTF_8).also { require(it.size <= LIMIT) }
    }
    fun decode(raw: ByteArray,kind: String): String? {
        require(raw.size in 1 until LIMIT)
        val text = Charsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
            .onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(raw)).toString()
        val fields = linkedMapOf<String,String>()
        JsonReader(StringReader(text)).use { r ->
            r.strictness = Strictness.STRICT
            r.beginObject()
            while (r.hasNext()) {
                val key = r.nextName()
                require(key in listOf("type","sdp") && key !in fields && r.peek() == JsonToken.STRING)
                fields[key] = r.nextString()
            }
            r.endObject()
            require(r.peek() == JsonToken.END_DOCUMENT)
        }
        require(fields["type"] == kind)
        require(fields.keys == if(kind in listOf("offer","answer")) setOf("type","sdp") else setOf("type"))
        return fields["sdp"]
    }
    fun read(input: InputStream,kind: String,check: () -> Unit): String? {
        val buffer = java.io.ByteArrayOutputStream()
        while (buffer.size() < LIMIT) {
            check()
            val n = input.read()
            require(n >= 0)
            if (n == 10) return decode(buffer.toByteArray(),kind)
            buffer.write(n)
        }
        error("Signaling-Größe")
    }
    fun write(output: OutputStream,kind: String,sdp: String? = null) {
        output.write(encode(kind,sdp)); output.flush()
    }

    fun validateSdp(sdp: String,address: String,direction: String) {
        require(sdp.length in 1..LIMIT && direction in listOf("sendonly","recvonly"))
        val lines = sdp.lineSequence().map { it.trimEnd('\r') }.filter { it.isNotBlank() }.toList()
        require(lines.firstOrNull() == "v=0")
        require(lines.none { it.startsWith("a=crypto:") || it.startsWith("a=key-mgmt:") })
        val fp = Regex("a=fingerprint:sha-256 (?:[0-9A-Fa-f]{2}:){31}[0-9A-Fa-f]{2}")
        val fps = lines.filter { it.startsWith("a=fingerprint:") }
        require(fps.isNotEmpty() && fps.all { fp.matches(it) } && fps.map { it.lowercase() }.distinct().size == 1)
        val candidates = lines.filter { it.startsWith("a=candidate:") }
        require(candidates.size in 1..16)
        candidates.forEach {
            val f = it.split(Regex("\\s+"))
            require(f.size >= 8 && f[1] == "1" && f[2].equals("udp",true) && f[4] == address &&
                (f[5].toIntOrNull() ?: 0) in 1..65535 && f[6] == "typ" && f[7] == "host")
        }
        require(lines.filter { it.startsWith("c=") }.all { it in listOf("c=IN IP4 $address","c=IN IP4 0.0.0.0") })
        require(lines.filter { it.startsWith("a=rtcp:") }.all {
            val f = it.split(' ')
            f.size == 1 || f.drop(1) in listOf(listOf("IN","IP4",address),listOf("IN","IP4","0.0.0.0"))
        })
        val starts = lines.indices.filter { lines[it].startsWith("m=") }
        require(starts.size == 2)
        val seen = mutableSetOf<String>()
        for ((i,start) in starts.withIndex()) {
            val part = lines.subList(start,starts.getOrElse(i+1) { lines.size })
            val f = part.first().split(Regex("\\s+"))
            require(f.size >= 4 && (f[1] != "0" || "a=bundle-only" in part) && f[2] == "UDP/TLS/RTP/SAVPF")
            require(f[0] in listOf("m=audio","m=video") && seen.add(f[0]))
            require(part.count { it == "a=$direction" } == 1 && "a=rtcp-mux" in part)
            require(part.none { it in listOf("a=sendrecv","a=inactive","a="+if(direction=="sendonly") "recvonly" else "sendonly") })
            require(part.any { fp.matches(it) } || lines.take(starts.first()).any { fp.matches(it) })
            val codecs = part.mapNotNull {
                val m = Regex("a=rtpmap:([0-9]+) ([^ ]+)").matchEntire(it) ?: return@mapNotNull null
                m.groupValues[2].lowercase().takeIf { m.groupValues[1] in f.drop(3) }
            }
            require(if(f[0]=="m=video") "h264/90000" in codecs else codecs.any { it in listOf("opus/48000","opus/48000/2") })
        }
    }
}
