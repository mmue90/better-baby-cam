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

// Feste Diagnosecodes statt roher SDP-Zeilen oder nativer Fehlermeldungen.
internal enum class SdpIssue {
    SIZE_OR_DIRECTION, VERSION, INSECURE_KEYING, FINGERPRINT,
    NO_CANDIDATES, NO_WLAN_CANDIDATES, TOO_MANY_CANDIDATES, CANDIDATE_FORMAT,
    CANDIDATE_COMPONENT, CANDIDATE_TRANSPORT, CANDIDATE_TYPE,
    CANDIDATE_MDNS, CANDIDATE_IPV6, CANDIDATE_ADDRESS, CANDIDATE_PORT,
    CONNECTION_ADDRESS, RTCP_ADDRESS, MEDIA_COUNT, MEDIA_FORMAT,
    MEDIA_REJECTED, MEDIA_TRANSPORT, MEDIA_KIND, MEDIA_DIRECTION,
    RTCP_MUX, MEDIA_FINGERPRINT, VIDEO_CODEC, AUDIO_CODEC,
}
internal class MediaSdpException(val issue: SdpIssue) : IllegalArgumentException(issue.name)

private fun requireSdp(ok: Boolean, issue: SdpIssue) {
    if (!ok) throw MediaSdpException(issue)
}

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

    // Nur für die eigene native Answer, nie für fremde SDP. Kandidaten werden
    // ausschließlich entfernt, nicht umgeschrieben oder synthetisiert.
    // Verbindungs-/RTCP-Adressen, Medienports, ICE-Credentials und Fingerprints
    // bleiben unverändert; abweichende Default-Adressen führen zum Abbruch.
    fun localWlanAnswer(sdp: String,address: String): String {
        requireSdp(sdp.length in 1..LIMIT,SdpIssue.SIZE_OR_DIRECTION)
        val lines = sdp.lineSequence().map { it.trimEnd('\r') }.filter { it.isNotBlank() }.toList()
        val candidates = lines.filter { it.startsWith("a=candidate:") }
        requireSdp(candidates.isNotEmpty(),SdpIssue.NO_CANDIDATES)
        // Eingabe ebenfalls begrenzen, damit die Projektion keine unbegrenzte
        // Kandidatenliste kaschiert.
        requireSdp(candidates.size <= 16,SdpIssue.TOO_MANY_CANDIDATES)
        val allowed = candidates.filter { line ->
            val f = line.split(Regex("\\s+"))
            f.size >= 8 && f[1] == "1" && f[2].equals("udp",true) && f[4] == address &&
                (f[5].toIntOrNull() ?: 0) in 1..65535 && f[6] == "typ" && f[7] == "host" &&
                f.drop(8).none { it.equals("raddr",true) || it.equals("rport",true) }
        }.toSet()
        requireSdp(allowed.isNotEmpty(),SdpIssue.NO_WLAN_CANDIDATES)
        val projected = lines.filter { !it.startsWith("a=candidate:") || it in allowed }
            .joinToString("\r\n",postfix="\r\n")
        validateSdp(projected,address,"recvonly")
        return projected
    }

    fun validateSdp(sdp: String,address: String,direction: String) {
        requireSdp(sdp.length in 1..LIMIT && direction in listOf("sendonly","recvonly"),SdpIssue.SIZE_OR_DIRECTION)
        val lines = sdp.lineSequence().map { it.trimEnd('\r') }.filter { it.isNotBlank() }.toList()
        requireSdp(lines.firstOrNull() == "v=0",SdpIssue.VERSION)
        requireSdp(lines.none { it.startsWith("a=crypto:") || it.startsWith("a=key-mgmt:") },SdpIssue.INSECURE_KEYING)
        val fp = Regex("a=fingerprint:sha-256 (?:[0-9A-Fa-f]{2}:){31}[0-9A-Fa-f]{2}")
        val fps = lines.filter { it.startsWith("a=fingerprint:") }
        requireSdp(fps.isNotEmpty() && fps.all { fp.matches(it) } && fps.map { it.lowercase() }.distinct().size == 1,SdpIssue.FINGERPRINT)
        val candidates = lines.filter { it.startsWith("a=candidate:") }
        requireSdp(candidates.isNotEmpty(),SdpIssue.NO_CANDIDATES)
        requireSdp(candidates.size <= 16,SdpIssue.TOO_MANY_CANDIDATES)
        candidates.forEach {
            val f = it.split(Regex("\\s+"))
            requireSdp(f.size >= 8,SdpIssue.CANDIDATE_FORMAT)
            requireSdp(f[1] == "1",SdpIssue.CANDIDATE_COMPONENT)
            requireSdp(f[2].equals("udp",true),SdpIssue.CANDIDATE_TRANSPORT)
            // Keine mDNS-/IPv6-Auflösung oder Adressumschreibung; wie zuvor nur exakte IPv4.
            if (f[4] != address) {
                val issue = when {
                    f[4].endsWith(".local",true) -> SdpIssue.CANDIDATE_MDNS
                    ':' in f[4] -> SdpIssue.CANDIDATE_IPV6
                    else -> SdpIssue.CANDIDATE_ADDRESS
                }
                throw MediaSdpException(issue)
            }
            requireSdp((f[5].toIntOrNull() ?: 0) in 1..65535,SdpIssue.CANDIDATE_PORT)
            requireSdp(f[6] == "typ" && f[7] == "host",SdpIssue.CANDIDATE_TYPE)
        }
        requireSdp(lines.filter { it.startsWith("c=") }.all { it in listOf("c=IN IP4 $address","c=IN IP4 0.0.0.0") },SdpIssue.CONNECTION_ADDRESS)
        requireSdp(lines.filter { it.startsWith("a=rtcp:") }.all {
            val f = it.split(' ')
            f.size == 1 || f.drop(1) in listOf(listOf("IN","IP4",address),listOf("IN","IP4","0.0.0.0"))
        },SdpIssue.RTCP_ADDRESS)
        val starts = lines.indices.filter { lines[it].startsWith("m=") }
        requireSdp(starts.size == 2,SdpIssue.MEDIA_COUNT)
        val seen = mutableSetOf<String>()
        for ((i,start) in starts.withIndex()) {
            val part = lines.subList(start,starts.getOrElse(i+1) { lines.size })
            val f = part.first().split(Regex("\\s+"))
            requireSdp(f.size >= 4,SdpIssue.MEDIA_FORMAT)
            requireSdp(f[1] != "0" || "a=bundle-only" in part,SdpIssue.MEDIA_REJECTED)
            requireSdp(f[2] == "UDP/TLS/RTP/SAVPF",SdpIssue.MEDIA_TRANSPORT)
            requireSdp(f[0] in listOf("m=audio","m=video") && seen.add(f[0]),SdpIssue.MEDIA_KIND)
            requireSdp(part.count { it == "a=$direction" } == 1,SdpIssue.MEDIA_DIRECTION)
            requireSdp("a=rtcp-mux" in part,SdpIssue.RTCP_MUX)
            requireSdp(part.none { it in listOf("a=sendrecv","a=inactive","a="+if(direction=="sendonly") "recvonly" else "sendonly") },SdpIssue.MEDIA_DIRECTION)
            requireSdp(part.any { fp.matches(it) } || lines.take(starts.first()).any { fp.matches(it) },SdpIssue.MEDIA_FINGERPRINT)
            val codecs = part.mapNotNull {
                val m = Regex("a=rtpmap:([0-9]+) ([^ ]+)").matchEntire(it) ?: return@mapNotNull null
                m.groupValues[2].lowercase().takeIf { m.groupValues[1] in f.drop(3) }
            }
            if(f[0]=="m=video") requireSdp("h264/90000" in codecs,SdpIssue.VIDEO_CODEC)
            else requireSdp(codecs.any { it in listOf("opus/48000","opus/48000/2") },SdpIssue.AUDIO_CODEC)
        }
    }
}
