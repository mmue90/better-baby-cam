package io.github.mmue90.betterbabycam.prototype.core.media

import org.webrtc.RTCStats

// Nur feste Diagnosecodes und numerische Messwerte; keine Stats-IDs, IPs oder Rohreports.
internal enum class MediaStatsIssue {
    NO_SELECTED_PAIR, DTLS_NOT_CONNECTED, PAIR_MISSING, PAIR_NOT_SUCCEEDED,
    LOCAL_CANDIDATE_MISSING, REMOTE_CANDIDATE_MISSING,
    LOCAL_CANDIDATE_PROFILE, REMOTE_CANDIDATE_PROFILE,
    LOCAL_CANDIDATE_ADDRESS, REMOTE_CANDIDATE_ADDRESS,
    STATS_TIMEOUT, PEER_NOT_CONNECTED, FIRST_MEDIA_TIMEOUT,
    COUNTERS_REGRESSED, VIDEO_RATE, VIDEO_SINK_RATE, AUDIO_SAMPLE_RATE, AUDIO_PACKET_RATE,
    AUDIO_PLAYOUT_ERROR, AUDIO_PLAYOUT_NOT_STARTED,
    VIDEO_FRAME_STALE, VIDEO_STATS_STALE, AUDIO_SAMPLES_STALE, AUDIO_PACKETS_STALE,
    MEDIA_STATS_STALE, RENDER_STALE, RENDER_SURFACE_LOST, RENDERER_INIT, RENDERER_TIMEOUT,
    AUDIO_FOCUS_DENIED, AUDIO_FOCUS_LOST,
}
internal class MediaStatsException(val issue: MediaStatsIssue) : IllegalArgumentException(issue.name)

private fun requireMedia(ok: Boolean, issue: MediaStatsIssue) {
    if(!ok) throw MediaStatsException(issue)
}

internal data class MediaRates(val video: Double,val sink: Double,val audio: Double,val packets: Double) {
    fun check() {
        requireMedia(video in 20.0..30.0,MediaStatsIssue.VIDEO_RATE)
        requireMedia(sink in 20.0..30.0,MediaStatsIssue.VIDEO_SINK_RATE)
        requireMedia(audio in 40000.0..56000.0,MediaStatsIssue.AUDIO_SAMPLE_RATE)
        requireMedia(packets >= 35.0,MediaStatsIssue.AUDIO_PACKET_RATE)
    }
    fun summary(): String = "Raten: Video=%.1f/s, Sink=%.1f/s, Audio=%.0f/s, Audio-RTP=%.1f/s"
        .format(java.util.Locale.GERMANY,video,sink,audio,packets)
}

internal data class MediaProgress(val frames: Long,val samples: Long,val audioPackets: Long) {
    fun missing(sink: Long): List<String> = listOfNotNull(
        "H264-Frames".takeIf { frames <= 0 },
        "Video-Sink".takeIf { sink <= 0 },
        "Opus-Samples".takeIf { samples <= 0 },
        "Opus-RTP".takeIf { audioPackets <= 0 },
    )
    fun checkAfter(previous: MediaProgress) {
        requireMedia(frames >= previous.frames && samples >= previous.samples &&
            audioPackets >= previous.audioPackets,MediaStatsIssue.COUNTERS_REGRESSED)
    }
    companion object {
        // Absichtlich getrennt von der Zulassungsprüfung: auch bei ungültigem
        // Paar oder fehlender Codec-Zuordnung bleibt die Diagnose aussagekräftig.
        fun diagnostic(stats: Map<String,RTCStats>): String {
            val inbound = stats.values.filter { it.type == "inbound-rtp" }
            fun kind(s: RTCStats): String? {
                val m = s.members
                val reported = m["kind"] ?: m["mediaType"]
                if(reported == "video" || reported == "audio") return reported as String
                val mime = stats[m["codecId"] as? String]?.members?.get("mimeType") as? String
                return when {
                    mime?.startsWith("video/",true) == true -> "video"
                    mime?.startsWith("audio/",true) == true -> "audio"
                    else -> null
                }
            }
            fun counter(items: List<RTCStats>,field: String): String {
                if(items.isEmpty()) return "0"
                val values = items.mapNotNull { (it.members[field] as? Number)?.toLong()?.takeIf { n -> n >= 0 } }
                return if(values.size != items.size) "?" else values.sum().toString()
            }
            fun decimalCounter(items: List<RTCStats>,field: String): String {
                if(items.isEmpty()) return "0"
                val values = items.mapNotNull {
                    (it.members[field] as? Number)?.toDouble()?.takeIf { n -> n.isFinite() && n >= 0.0 }
                }
                return if(values.size != items.size) "?" else
                    "%.6f".format(java.util.Locale.GERMANY,values.sum())
            }
            val video = inbound.filter { kind(it) == "video" }
            val audio = inbound.filter { kind(it) == "audio" }
            fun codecCount(items: List<RTCStats>,mime: String) = items.count {
                (stats[it.members["codecId"] as? String]?.members?.get("mimeType") as? String).equals(mime,true)
            }
            return "Stats: Video-Streams=${video.size}, H264=${codecCount(video,"video/H264")}, " +
                "Video-RTP=${counter(video,"packetsReceived")}, Frames empfangen=${counter(video,"framesReceived")}, " +
                "dekodiert=${counter(video,"framesDecoded")}; Audio-Streams=${audio.size}, " +
                "Opus=${codecCount(audio,"audio/opus")}, Audio-RTP=${counter(audio,"packetsReceived")}, " +
                "Samples=${counter(audio,"totalSamplesReceived")}, verdeckte Samples=${counter(audio,"concealedSamples")}, " +
                "Audioenergie=${decimalCounter(audio,"totalAudioEnergy")}; unbekannte Streams=${inbound.size-video.size-audio.size}"
        }
        // Nur ausgewählte numerische Felder aus WebRTC-Stats. RTT/Jitter sind
        // Transportmesswerte, keine physische Glas-zu-Glas-Latenz oder AV-Sync.
        fun performanceDiagnostic(stats: Map<String,RTCStats>): String {
            val pairs = stats.values.filter { it.type == "transport" }
                .mapNotNull { stats[it.members["selectedCandidatePairId"] as? String] }
                .distinct()
            fun values(items: List<RTCStats>,field: String): String =
                items.mapNotNull { (it.members[field] as? Number)?.toDouble()?.takeIf { n ->
                    n.isFinite()
                } }.take(8).joinToString(",") { "%.6f".format(java.util.Locale.US,it) }.ifEmpty { "?" }
            fun inbound(mime: String) = stats.values.filter {
                it.type == "inbound-rtp" &&
                    (stats[it.members["codecId"] as? String]?.members?.get("mimeType") as? String).equals(mime,true)
            }
            val video = inbound("video/H264")
            val audio = inbound("audio/opus")
            return "rtt_s=${values(pairs,"currentRoundTripTime")} " +
                "video_jitter_s=${values(video,"jitter")} audio_jitter_s=${values(audio,"jitter")} " +
                "video_lost=${values(video,"packetsLost")} audio_lost=${values(audio,"packetsLost")} " +
                "video_dropped=${values(video,"framesDropped")} " +
                "video_jitter_buffer_s=${values(video,"jitterBufferDelay")} " +
                "audio_jitter_buffer_s=${values(audio,"jitterBufferDelay")} " +
                "video_jitter_buffer_count=${values(video,"jitterBufferEmittedCount")} " +
                "audio_jitter_buffer_count=${values(audio,"jitterBufferEmittedCount")}"
        }
        // Ausgewählte Kandidaten UND entschlüsselte Medienfortschritte; ein
        // bloßes CONNECTED oder ein Bytezähler allein reicht nicht aus.
        fun from(stats: Map<String,RTCStats>,local: String,remote: String): MediaProgress {
            val transports = stats.values.filter { it.type=="transport" && it.members["selectedCandidatePairId"] is String }
            requireMedia(transports.isNotEmpty(),MediaStatsIssue.NO_SELECTED_PAIR)
            for(t in transports) {
                requireMedia(t.members["dtlsState"]=="connected",MediaStatsIssue.DTLS_NOT_CONNECTED)
                val pair = stats[t.members["selectedCandidatePairId"] as String]
                    ?: throw MediaStatsException(MediaStatsIssue.PAIR_MISSING)
                requireMedia(pair.type=="candidate-pair" && pair.members["state"]=="succeeded",MediaStatsIssue.PAIR_NOT_SUCCEEDED)
                fun candidate(key: String,type: String,address: String,localSide: Boolean) {
                    val c = stats[pair.members[key] as? String] ?: throw MediaStatsException(
                        if(localSide) MediaStatsIssue.LOCAL_CANDIDATE_MISSING else MediaStatsIssue.REMOTE_CANDIDATE_MISSING)
                    requireMedia(c.type==type && c.members["candidateType"]=="host" && c.members["protocol"]=="udp",
                        if(localSide) MediaStatsIssue.LOCAL_CANDIDATE_PROFILE else MediaStatsIssue.REMOTE_CANDIDATE_PROFILE)
                    requireMedia((c.members["address"] ?: c.members["ip"])==address,
                        if(localSide) MediaStatsIssue.LOCAL_CANDIDATE_ADDRESS else MediaStatsIssue.REMOTE_CANDIDATE_ADDRESS)
                }
                candidate("localCandidateId","local-candidate",local,true)
                candidate("remoteCandidateId","remote-candidate",remote,false)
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
