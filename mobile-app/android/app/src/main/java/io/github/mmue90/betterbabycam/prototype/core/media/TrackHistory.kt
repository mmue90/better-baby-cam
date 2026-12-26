// SPDX-License-Identifier: GPL-3.0-or-later
package io.github.mmue90.betterbabycam.prototype.core.media

// Nur sichtbare Zustandswechsel nach dem ersten Erfolg zählen.
internal class TrackHistory(private val write: (String) -> Unit) {
    private val seen = mutableSetOf<String>()
    private val since = mutableMapOf<String,Long>()

    fun observe(kind: String, ok: Boolean, now: Long, reason: String) {
        if(ok) {
            seen.add(kind)
            since.remove(kind)?.let { write("resume kind=$kind duration_ms=${now-it}") }
        } else if(kind in seen && kind !in since) {
            since[kind] = now
            write("gap kind=$kind reason=$reason")
        }
    }

    fun finish(now: Long) {
        since.forEach { (kind,start) -> write("gap_end kind=$kind recovered=false duration_ms=${now-start}") }
        since.clear()
        seen.clear()
    }
}
