package io.github.mmue90.betterbabycam.prototype.core.media

// Prüfung des ausschließlich lokal erzeugten SDP-Offers. Kein Signaling-Parser
// für fremde Angebote, keine Authentifizierung oder Freigabe von Medien.
internal data class ReceiverCapabilities(val h264: Boolean, val opus: Boolean)
internal object ReceiverSdp {
    fun inspect(sdp: String): ReceiverCapabilities {
        require(sdp.length in 1..65536)
        val lines = sdp.lineSequence().map { it.trimEnd('\r') }.filter { it.isNotBlank() }.toList()
        require(lines.firstOrNull() == "v=0")
        require(lines.none { it.startsWith("a=candidate:") || it.startsWith("a=crypto:") || it.startsWith("a=key-mgmt:") })
        val fingerprint = Regex("a=fingerprint:sha-256 (?:[0-9A-Fa-f]{2}:){31}[0-9A-Fa-f]{2}")
        require(lines.any { fingerprint.matches(it) })
        require(lines.filter { it.startsWith("a=fingerprint:") }.all { fingerprint.matches(it) })
        val starts = lines.indices.filter { lines[it].startsWith("m=") }
        require(starts.size == 2)
        val codecs = mutableMapOf<String,Set<String>>()
        for ((i,start) in starts.withIndex()) {
            val part = lines.subList(start,starts.getOrElse(i+1) { lines.size })
            val fields = part.first().split(Regex("\\s+"))
            require(fields.size >= 4 && fields[1] != "0" && fields[2] == "UDP/TLS/RTP/SAVPF")
            val media = fields[0].removePrefix("m=")
            require(media in setOf("video","audio") && media !in codecs)
            require(part.count { it == "a=recvonly" } == 1)
            require(part.none { it in setOf("a=sendrecv","a=sendonly","a=inactive") })
            val sessionFingerprint = lines.take(starts.first()).any { fingerprint.matches(it) }
            require(sessionFingerprint || part.any { fingerprint.matches(it) })
            val payloads = fields.drop(3).toSet()
            codecs[media] = part.mapNotNull {
                val match = Regex("a=rtpmap:([0-9]+) ([^ ]+)").matchEntire(it) ?: return@mapNotNull null
                if (match.groupValues[1] in payloads) match.groupValues[2].lowercase() else null
            }.toSet()
        }
        return ReceiverCapabilities(codecs.getValue("video").contains("h264/90000"),
            codecs.getValue("audio").any { it == "opus/48000/2" || it == "opus/48000" })
    }
}
