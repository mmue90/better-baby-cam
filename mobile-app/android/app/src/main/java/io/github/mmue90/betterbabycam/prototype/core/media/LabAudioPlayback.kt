package io.github.mmue90.betterbabycam.prototype.core.media

import android.media.AudioManager
import org.webrtc.audio.JavaAudioDeviceModule
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger

// Nur Zustandszähler, keine PCM-Daten oder nativen Fehlertexte.
internal class LabAudioPlayback : JavaAudioDeviceModule.AudioTrackStateCallback,
    JavaAudioDeviceModule.AudioTrackErrorCallback {
    private val starts = AtomicInteger()
    private val stops = AtomicInteger()
    private val errors = AtomicInteger()
    private val active = AtomicBoolean()

    override fun onWebRtcAudioTrackStart() {
        starts.incrementAndGet()
        active.set(true)
    }
    override fun onWebRtcAudioTrackStop() {
        active.set(false)
        stops.incrementAndGet()
    }
    override fun onWebRtcAudioTrackInitError(errorMessage: String) { errors.incrementAndGet() }
    override fun onWebRtcAudioTrackStartError(errorCode: JavaAudioDeviceModule.AudioTrackStartErrorCode,
        errorMessage: String) { errors.incrementAndGet() }
    override fun onWebRtcAudioTrackError(errorMessage: String) { errors.incrementAndGet() }

    fun check() {
        if(errors.get() != 0) throw MediaStatsException(MediaStatsIssue.AUDIO_PLAYOUT_ERROR)
        if(starts.get() == 0 || !active.get())
            throw MediaStatsException(MediaStatsIssue.AUDIO_PLAYOUT_NOT_STARTED)
    }

    fun summary(manager: AudioManager): String {
        val volume = runCatching {
            "${manager.getStreamVolume(AudioManager.STREAM_MUSIC)}/${manager.getStreamMaxVolume(AudioManager.STREAM_MUSIC)}"
        }.getOrDefault("?")
        return "Audioausgabe: Starts=${starts.get()}, Stopps=${stops.get()}, aktiv=${active.get()}, " +
            "Fehler=${errors.get()}, Medienlautstärke=$volume."
    }
}
