package io.github.mmue90.betterbabycam.prototype.core.media

import android.media.AudioManager
import java.util.Locale

// Begrenztes Sitzungsprotokoll, keine Medien, Rufnummern oder nativen Rohtexte.
internal class MediaRuntimeDiagnostics(private val clock: () -> Long,private val origin: Long) {
    private val events = ArrayDeque<String>()
    private var discarded = 0L
    private var audioState: String? = null
    private var lastAudioPoll: Long? = null
    private var freshness: String? = null
    private var failureFreshness: String? = null

    private fun stamp() = "t=%.3fs".format(Locale.US,(clock()-origin)/1000.0)

    @Synchronized fun event(message: String) {
        if(events.size == 128) {
            events.removeFirst()
            discarded++
        }
        events.addLast("${stamp()} ${message.take(500)}")
    }

    @Synchronized fun audio(mode: Int?,volume: Int?,maximum: Int?,muted: Boolean?) {
        val safeMode = when(mode) {
            -2 -> "INVALID"
            -1 -> "CURRENT"
            0 -> "NORMAL"
            1 -> "RINGTONE"
            2 -> "IN_CALL"
            3 -> "IN_COMMUNICATION"
            4 -> "CALL_SCREENING"
            5 -> "CALL_REDIRECT"
            6 -> "COMMUNICATION_REDIRECT"
            null -> "?"
            else -> "OTHER"
        }
        val state = "audio_mode=$safeMode media_volume=${volume ?: "?"}/${maximum ?: "?"} muted=${muted ?: "?"}"
        if(state != audioState) event(state)
        audioState = state
    }

    fun pollAudio(manager: AudioManager?,force: Boolean = false) {
        // Binder-Abfragen nicht in Frame-/Audio-Callbacks oder im Frischewächter.
        synchronized(this) {
            val now = clock()
            if(!force && lastAudioPoll?.let { now-it < 500L } == true) return
            lastAudioPoll = now
        }
        if(manager == null) return
        val mode = runCatching { manager.mode }.getOrNull()
        val volume = runCatching { manager.getStreamVolume(AudioManager.STREAM_MUSIC) }.getOrNull()
        val maximum = runCatching { manager.getStreamMaxVolume(AudioManager.STREAM_MUSIC) }.getOrNull()
        val muted = runCatching { manager.isStreamMute(AudioManager.STREAM_MUSIC) }.getOrNull()
        audio(mode,volume,maximum,muted)
    }

    @Synchronized fun snapshot(value: String,firstFailure: String?) {
        freshness = "${stamp()} $value"
        if(firstFailure != null && failureFreshness == null) {
            failureFreshness = "${stamp()} $firstFailure"
            event("Frischefehler $firstFailure")
        }
    }

    @Synchronized fun text(): String = if(events.isEmpty() && freshness == null) "" else buildString {
        appendLine("Medien-/Android-Diagnose (relative Zeit; keine Medieninhalte)")
        events.forEach { appendLine(it) }
        if(discarded > 0) appendLine("Ältere Android-Ereignisse verworfen: $discarded")
        appendLine("Letzter Audiozustand: ${audioState ?: "?"}")
        appendLine("Letzte Frischebeobachtung: ${freshness ?: "?"}")
        appendLine("Erster Frischefehler: ${failureFreshness ?: "?"}")
    }
}
