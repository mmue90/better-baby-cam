package io.github.mmue90.betterbabycam.prototype.core.media

import org.webrtc.RTCStats

internal data class MediaProgress(val frames: Long,val samples: Long,val audioPackets: Long) {
    companion object {
        // Ausgewählte Kandidaten UND entschlüsselte Medienfortschritte; ein
        // bloßes CONNECTED oder ein Bytezähler allein reicht nicht aus.
        fun from(stats: Map<String,RTCStats>,local: String,remote: String): MediaProgress {
            val transports = stats.values.filter { it.type=="transport" && it.members["selectedCandidatePairId"] is String }
            require(transports.isNotEmpty())
            for(t in transports) {
                require(t.members["dtlsState"]=="connected")
                val pair = checkNotNull(stats[t.members["selectedCandidatePairId"] as String])
                require(pair.type=="candidate-pair" && pair.members["state"]=="succeeded")
                fun candidate(key: String,type: String,address: String) {
                    val c = checkNotNull(stats[pair.members[key] as? String])
                    require(c.type==type && c.members["candidateType"]=="host" && c.members["protocol"]=="udp")
                    require((c.members["address"] ?: c.members["ip"])==address)
                }
                candidate("localCandidateId","local-candidate",local)
                candidate("remoteCandidateId","remote-candidate",remote)
            }
            var frames = 0L
            var samples = 0L
            var audioPackets = 0L
            for(s in stats.values.filter { it.type=="inbound-rtp" }) {
                val m = s.members
                val codec = stats[m["codecId"] as? String]?.members?.get("mimeType") as? String
                if(codec.equals("video/H264",true)) frames += (m["framesDecoded"] as? Number)?.toLong() ?: 0L
                if(codec.equals("audio/opus",true)) {
                    samples += (m["totalSamplesReceived"] as? Number)?.toLong() ?: 0L
                    audioPackets += (m["packetsReceived"] as? Number)?.toLong() ?: 0L
                }
            }
            return MediaProgress(frames,samples,audioPackets)
        }
    }
}
