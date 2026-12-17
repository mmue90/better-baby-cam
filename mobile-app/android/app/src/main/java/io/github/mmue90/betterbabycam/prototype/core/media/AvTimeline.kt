package io.github.mmue90.betterbabycam.prototype.core.media

import java.util.Locale

// Nur Zähler und relative Zeiten exportieren. IDs dienen ausschließlich dem Quellenvergleich.
internal class AvTimeline {
    private val rows = ArrayDeque<String>()
    private var last: Long? = null
    private var previous = emptyMap<String,Point>()
    private var first: String? = null
    private var discarded = 0

    private class Point(val id: String, val ssrc: Any?, val values: Map<String,Double>) {
        fun mean(old: Point?, name: String, count: String): Double? {
            if(old == null || id != old.id || ssrc != old.ssrc) return null
            fun delta(key: String) = values[key]?.let { now -> old.values[key]?.let { now-it } }
            val n = delta(count)?.takeIf { it > 0 } ?: return null
            return delta(name)?.takeIf { it >= 0 }?.let { 1000*it/n }
        }
    }

    private fun ms(value: Double?) = value?.takeIf { it.isFinite() }?.let {
        "%.2f".format(Locale.US,it)
    } ?: "?"

    @Synchronized fun sample(at: Long, inbound: Map<String,Map<String,Any?>>, sink: Long,
        render: Pair<Long,Long?>? = null) {
        val elapsed = last?.let { at-it }
        if(elapsed != null && elapsed < 1000) return
        val current = mutableMapOf<String,Point>()
        val row = buildString {
            append("AV1 t_ms=$at dt_ms=${elapsed ?: "?"} sink=$sink")
            append(" render_callbacks=${render?.first ?: "?"} render_age_ms=${render?.second ?: "?"}")
            for(kind in listOf("audio","video")) {
                val entry = inbound.entries.singleOrNull {
                    (it.value["kind"] ?: it.value["mediaType"]) == kind
                }
                val fields = entry?.value.orEmpty()
                val keys = listOf("jitterBufferDelay","jitterBufferTargetDelay","jitterBufferMinimumDelay",
                    "jitterBufferEmittedCount","totalDecodeTime","totalProcessingDelay","framesDecoded",
                    "framesRendered","estimatedPlayoutTimestamp")
                val numbers = keys.mapNotNull { key ->
                    (fields[key] as? Number)?.toDouble()?.takeIf { it.isFinite() && it >= 0 }?.let { key to it }
                }.toMap()
                val point = Point(entry?.key.orEmpty(),fields["ssrc"],numbers)
                if(entry != null) current[kind] = point
                fun avg(key: String, count: String = "jitterBufferEmittedCount") =
                    ms(point.mean(previous[kind],key,count))
                append(" $kind jb_ms=${avg("jitterBufferDelay")} target_ms=${avg("jitterBufferTargetDelay")}")
                append(" min_ms=${avg("jitterBufferMinimumDelay")}")
                if(kind == "video") {
                    append(" decode_ms=${avg("totalDecodeTime","framesDecoded")}")
                    append(" processing_ms=${avg("totalProcessingDelay","framesDecoded")}")
                    append(" rendered=${numbers["framesRendered"]?.toLong() ?: "?"}")
                }
            }
            fun estimate(kind: String) = current[kind]?.values?.get("estimatedPlayoutTimestamp")?.takeIf { it > 0 }
            val diff = estimate("audio")?.let { a -> estimate("video")?.let { v -> a-v } }
            append(" estimated_audio_minus_video_ms=${ms(diff)}")
        }
        if(first == null) first = row else {
            if(rows.size == 64) { rows.removeFirst(); discarded++ }
            rows.addLast(row)
        }
        last = at
        previous = current
    }

    @Synchronized fun text() = buildString {
        first?.let { appendLine(it) }
        if(discarded > 0) appendLine("AV1 verworfen=$discarded")
        rows.forEach { appendLine(it) }
    }
}
