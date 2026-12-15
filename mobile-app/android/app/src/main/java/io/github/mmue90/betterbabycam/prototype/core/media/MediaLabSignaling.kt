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
// /3: Mehrere vollständig neu authentifizierte Sitzungen pro explizitem Labortest.
internal const val REAL_MEDIA_LAB_ALPN = "babycam-real-media-lab/3"
private const val LIMIT = 65536
internal class MediaSignalingEof : IllegalArgumentException("SIGNALING_EOF")

// Feste Diagnosecodes statt roher SDP-Zeilen oder nativer Fehlermeldungen.
internal enum class SdpIssue {
    SIZE_OR_DIRECTION, VERSION, INSECURE_KEYING, FINGERPRINT,
    NO_CANDIDATES, NO_WLAN_CANDIDATES, TOO_MANY_CANDIDATES, CANDIDATE_FORMAT,
    CANDIDATE_COMPONENT, CANDIDATE_TRANSPORT, CANDIDATE_TYPE,
    CANDIDATE_MDNS, CANDIDATE_IPV6, CANDIDATE_ADDRESS, CANDIDATE_PORT,
    CONNECTION_ADDRESS, RTCP_ADDRESS, BUNDLE_LAYOUT, BUNDLE_NO_WLAN_CANDIDATE, MEDIA_COUNT, MEDIA_FORMAT,
    MEDIA_REJECTED, MEDIA_TRANSPORT, MEDIA_KIND, MEDIA_DIRECTION,
    RTCP_MUX, MEDIA_FINGERPRINT, VIDEO_CODEC, AUDIO_CODEC,
}
internal class MediaSdpException(val issue: SdpIssue) : IllegalArgumentException(issue.name)

private fun requireSdp(ok: Boolean, issue: SdpIssue) {
    if (!ok) throw MediaSdpException(issue)
}

// Eigenes, nur synthetisches Laborprofil. Keine Änderung des WSS-v1-Vertrags.
// Native Fehlertexte können SDP/IPs enthalten. Nur feste Kategorien und
// eng validierte Profilkennungen verlassen die Diagnose.
internal class NativeSdpFailure(val code: String) : IllegalStateException(code)

internal fun nativeSdpReason(error: String): String {
    val lower = error.lowercase(java.util.Locale.ROOT)
    return when {
        "codec" in lower || "h264" in lower || "profile" in lower -> "CODEC_OR_PROFILE"
        "m-line" in lower || "mline" in lower || "media section" in lower -> "MEDIA_SECTION"
        "bundle" in lower -> "BUNDLE"
        "state" in lower -> "SIGNALING_STATE"
        "transport" in lower || "dtls" in lower -> "TRANSPORT"
        else -> "OTHER"
    }
}

internal fun h264ProfileDiagnostic(sdp: String): String {
    // Ausschließlich sechs Hexzeichen aus H264-FMTP, keine SDP-Rohzeile.
    val pattern = Regex("""(?i)(?:^|[;\s])profile-level-id=([0-9a-f]{6})(?=[;\s]|$)""")
    return pattern.findAll(sdp).map { it.groupValues[1].lowercase(java.util.Locale.ROOT) }
        .distinct().take(8).toList().joinToString(",").ifEmpty { "keines" }
}

internal object MediaLabSignaling {
    fun encode(kind: String,sdp: String? = null): ByteArray {
        require((kind in listOf("offer","answer")) == (sdp != null))
        require(kind in listOf("offer","answer","stop","done","ready","alive") ||
            MediaLabProfile.entries.any { it.ready == kind })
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
            if(n < 0) throw MediaSignalingEof()
            if (n == 10) return decode(buffer.toByteArray(),kind)
            buffer.write(n)
        }
        error("Signaling-Größe")
    }
    fun write(output: OutputStream,kind: String,sdp: String? = null) {
        output.write(encode(kind,sdp)); output.flush()
    }

    // Nur nach bestätigter Medienphase. Kein EOF oder fremdes Paket als DONE werten.
    fun stopAndAwaitDone(input: InputStream,output: OutputStream,check: () -> Unit) {
        check()
        write(output,"stop")
        read(input,"done",check)
        check()
    }

    // Nur für die eigene native Answer, nie für fremde SDP. Kandidaten werden
    // ausschließlich entfernt, nicht umgeschrieben oder synthetisiert.
    // Bei eindeutigem BUNDLE-Transport werden die Default-Ziele aus einem
    // tatsächlich vorhandenen WLAN-Kandidaten abgeleitet (RFC 8839/8843).
    // ICE-Credentials, Fingerprints und übrige SDP-Attribute bleiben erhalten.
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
        val filtered = lines.filter { !it.startsWith("a=candidate:") || it in allowed }
        val projected = alignLocalBundleDefaults(filtered,address)
            .joinToString("\r\n",postfix="\r\n")
        validateSdp(projected,address,"recvonly")
        return projected
    }

    // RFC 8839: c= und m= bilden das Default-Ziel. Bei BUNDLE stammt der
    // gemeinsame Transport aus dem ersten MID der BUNDLE-Gruppe (RFC 8843).
    // Keine Annahme eines gemeinsamen Ports ohne eindeutige Gruppenzuordnung.
    private fun alignLocalBundleDefaults(lines: List<String>,address: String): List<String> {
        val starts = lines.indices.filter { lines[it].startsWith("m=") }
        val groups = lines.filter { it.startsWith("a=group:BUNDLE") }
        if(groups.isEmpty()) return lines // Kein neuer Reparaturpfad für ungebündelte SDP.
        requireSdp(starts.size == 2 && groups.size == 1,SdpIssue.BUNDLE_LAYOUT)
        val session = lines.take(starts.first())
        requireSdp(groups.single() in session,SdpIssue.BUNDLE_LAYOUT)
        val group = groups.single().split(Regex("\\s+"))
        requireSdp(group.size == 3 && group[0] == "a=group:BUNDLE" &&
            group[1] != group[2],SdpIssue.BUNDLE_LAYOUT)
        val parts = starts.mapIndexed { i,start ->
            lines.subList(start,starts.getOrElse(i+1) { lines.size })
        }
        val mids = parts.map { part ->
            val values = part.filter { it.startsWith("a=mid:") }
            requireSdp(values.size == 1,SdpIssue.BUNDLE_LAYOUT)
            values.single().removePrefix("a=mid:")
        }
        requireSdp(mids.toSet() == group.drop(1).toSet(),SdpIssue.BUNDLE_LAYOUT)
        val tagIndex = mids.indexOf(group[1])
        val tag = parts[tagIndex]
        val mediaFields = parts.map { part ->
            val f = part.first().split(Regex("\\s+"))
            requireSdp(f.size >= 4 && f[2] == "UDP/TLS/RTP/SAVPF",SdpIssue.MEDIA_FORMAT)
            requireSdp("a=rtcp-mux" in part,SdpIssue.RTCP_MUX)
            val port = f[1].toIntOrNull()
            requireSdp(port != null && port in 0..65535,SdpIssue.MEDIA_FORMAT)
            requireSdp(port != 0 || "a=bundle-only" in part,SdpIssue.MEDIA_REJECTED)
            f
        }
        requireSdp(mediaFields[tagIndex][1].toInt() != 0,SdpIssue.BUNDLE_LAYOUT)
        // Alle Kandidaten hier sind bereits auf WLAN-IP, UDP, Komponente 1,
        // Typ host und gültigen Port gefiltert. Nur Kandidaten des BUNDLE-Tags
        // verwenden, niemals den Port aus einem anderen Transport übernehmen.
        val choices = tag.filter { it.startsWith("a=candidate:") }.mapNotNull { line ->
            val f = line.split(Regex("\\s+"))
            val priority = f[3].toLongOrNull()
            if(priority == null || priority !in 1L..4294967295L) null
            else f[5].toInt() to priority
        }
        requireSdp(choices.isNotEmpty(),SdpIssue.BUNDLE_NO_WLAN_CANDIDATE)
        fun connection(scope: List<String>): String? {
            val cs = scope.filter { it.startsWith("c=") }
            requireSdp(cs.size <= 1,SdpIssue.CONNECTION_ADDRESS)
            cs.firstOrNull()?.let { value ->
                val f = value.split(Regex("\\s+"))
                requireSdp(f.size == 3 && f[0] == "c=IN" && f[1] in listOf("IP4","IP6") &&
                    f[2].isNotEmpty() && '/' !in f[2],SdpIssue.CONNECTION_ADDRESS)
            }
            return cs.firstOrNull()
        }
        val sessionC = connection(session)
        val tagC = connection(tag) ?: sessionC
        requireSdp(tagC != null,SdpIssue.CONNECTION_ADDRESS)
        val oldPort = mediaFields[tagIndex][1].toInt()
        val chosenPort = if(tagC == "c=IN IP4 $address" && choices.any { it.first == oldPort })
            oldPort else choices.maxBy { it.second }.first
        val newC = "c=IN IP4 $address"
        val output = session.map { if(it.startsWith("c=")) newC else it }.toMutableList()
        for((i,part) in parts.withIndex()) {
            requireSdp(connection(part) != null || sessionC != null,SdpIssue.CONNECTION_ADDRESS)
            requireSdp(part.count { it.startsWith("a=rtcp:") } <= 1,SdpIssue.RTCP_ADDRESS)
            val f = mediaFields[i].toMutableList()
            // Null-Port eines bundle-only-Abschnitts nicht aktivieren.
            if(f[1].toInt() != 0) f[1] = chosenPort.toString()
            output.add(f.joinToString(" "))
            for(line in part.drop(1)) {
                output.add(when {
                    line.startsWith("c=") -> newC
                    line.startsWith("a=rtcp:") -> {
                        val fields = line.split(Regex("\\s+"))
                        val port = fields[0].removePrefix("a=rtcp:").toIntOrNull()
                        requireSdp(port != null && port in 1..65535 &&
                            (fields.size == 1 || fields.size == 4 && fields[1] == "IN" &&
                                fields[2] in listOf("IP4","IP6") && '/' !in fields[3]),SdpIssue.RTCP_ADDRESS)
                        // RTCP-mux: gemeinsamer, tatsächlich erzeugter UDP-Port.
                        "a=rtcp:$chosenPort IN IP4 $address"
                    }
                    else -> line
                })
            }
        }
        return output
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
