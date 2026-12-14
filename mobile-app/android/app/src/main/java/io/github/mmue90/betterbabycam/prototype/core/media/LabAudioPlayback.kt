package io.github.mmue90.betterbabycam.prototype.core.media

import android.media.AudioManager
import org.webrtc.audio.JavaAudioDeviceModule
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger

// Nur Zustandszähler, keine PCM-Daten oder nativen Fehlertexte.
internal class LabAudioPlayback(private val diagnostic: (String) -> Unit = {}) : JavaAudioDeviceModule.AudioTrackStateCallback,
    JavaAudioDeviceModule.AudioTrackErrorCallback {
    private val starts = AtomicInteger()
    private val stops = AtomicInteger()
    private val errors = AtomicInteger()
    private val active = AtomicBoolean()

    override fun onWebRtcAudioTrackStart() {
        starts.incrementAndGet()
        active.set(true)
        diagnostic("audio_track=START")
    }
    override fun onWebRtcAudioTrackStop() {
        active.set(false)
        stops.incrementAndGet()
        diagnostic("audio_track=STOP")
    }
    override fun onWebRtcAudioTrackInitError(errorMessage: String) {
        errors.incrementAndGet()
        diagnostic("audio_track=INIT_ERROR")
    }
    override fun onWebRtcAudioTrackStartError(errorCode: JavaAudioDeviceModule.AudioTrackStartErrorCode,
        errorMessage: String) {
        errors.incrementAndGet()
        diagnostic("audio_track=START_ERROR")
    }
    override fun onWebRtcAudioTrackError(errorMessage: String) {
        errors.incrementAndGet()
        diagnostic("audio_track=ERROR")
    }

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
