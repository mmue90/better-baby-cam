package io.github.mmue90.betterbabycam.prototype.core.media

import android.os.Debug
import android.os.Process
import android.os.SystemClock
import java.util.Locale

// Begrenztes, nur numerisches/textuelles Laborprotokoll im RAM. Keine Medien,
// SDP, Adressen, RTCStats-IDs oder nativen Rohmeldungen. Export nur auf Wunsch.
internal class MediaLabReport(
    private val stage: String,
    private val profile: MediaLabProfile,
    private val clock: () -> Long = { SystemClock.elapsedRealtime() },
) {
    private val started = clock()
    private val attempt = started
    fun trace(value: String) = MediaJournal.log("stage=$stage attempt_ms=$attempt $value")
    init { trace("begin profile_s=${profile.seconds}") }
    var videoPackets = 0L
    val ice = MediaIceDiagnostics(clock)
    val runtime = MediaRuntimeDiagnostics(clock,started)
    val network = MediaNetworkDiagnostics(clock,started).also { it.record = ::trace }
    private val entries = ArrayList<String>()
    private var dropped = 0
    private var lastSample = Long.MIN_VALUE
    private var final = ""

    @Synchronized fun event(message: String) {
        trace(message.take(1800))
        if(entries.size >= 400) {
            dropped++
            return
        }
        entries.add("t=%.3fs %s".format(Locale.US,(clock()-started)/1000.0,message.take(1800)))
    }

    @Synchronized fun sampleDue(force: Boolean = false): Boolean {
        val now = clock()
        if(!force && lastSample != Long.MIN_VALUE && now-lastSample < 10000L) return false
        lastSample = now
        return true
    }

    @Synchronized fun finish(message: String) { final = message.take(16000) }

    @Synchronized fun text(): String = buildString {
        if(stage == "I4.6") appendLine("Babycam I4.6 · Bereitschaft · Diagnose v2")
        else appendLine("Babycam $stage · Profil ${profile.seconds}s · Diagnose v1")
        appendLine(final.ifEmpty { "Test noch nicht abgeschlossen." })
        appendLine()
        appendLine("Zeitreihe (monotone relative Zeit; keine Bild-/Toninhalte)")
        entries.forEach { appendLine(it) }
        if(dropped > 0) appendLine("Weitere Einträge verworfen: $dropped")
        val iceText = ice.text()
        if(iceText.isNotEmpty()) {
            appendLine()
            append(iceText)
        }
        val networkText = network.text()
        if(networkText.isNotEmpty()) {
            appendLine()
            append(networkText)
        }
        val runtimeText = runtime.text()
        if(runtimeText.isNotEmpty()) {
            appendLine()
            append(runtimeText)
        }
    }

    fun sample(progress: MediaProgress,sink: Long,diagnostic: String,extra: String,force: Boolean = false) {
        if(!sampleDue(force)) return
        val runtime = Runtime.getRuntime()
        val pss = runCatching { Debug.getPss() }.getOrNull()
        event("frames=${progress.frames} sink=$sink audio_samples=${progress.samples} " +
            "audio_packets=${progress.audioPackets} cpu_ms=${Process.getElapsedCpuTime()} " +
            "pss_kib=${pss ?: "?"} java_heap_bytes=${runtime.totalMemory()-runtime.freeMemory()} " +
            "$extra; $diagnostic")
    }
}
