package io.github.mmue90.betterbabycam.prototype.core.monitoring

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioManager
import android.media.ToneGenerator
import android.os.Build
import android.os.VibrationEffect
import android.os.Vibrator

internal object AlarmChannels {
    const val STATUS = "lab_status_v1"
    const val ALARM = "lab_alarm_v1"

    fun create(context: Context) {
        val manager = context.getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(
            NotificationChannel(STATUS, "Labor – laufender Test", NotificationManager.IMPORTANCE_LOW)
        )
        manager.createNotificationChannel(
            NotificationChannel(ALARM, "Labor – Alarme", NotificationManager.IMPORTANCE_HIGH).apply {
                // Der separate Alarmgenerator erzeugt wiederholte Töne ohne Doppelton.
                setSound(null, null)
                enableVibration(false)
            }
        )
    }

    fun notificationsAllowed(context: Context): Boolean {
        if (Build.VERSION.SDK_INT >= 33 &&
            context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) !=
            PackageManager.PERMISSION_GRANTED) return false
        val manager = context.getSystemService(NotificationManager::class.java)
        return manager.areNotificationsEnabled() &&
            listOf(STATUS, ALARM).all {
                (manager.getNotificationChannel(it)?.importance ?: 0) >
                    NotificationManager.IMPORTANCE_NONE
            }
    }

    fun blockingIssue(context: Context): String? {
        if (!notificationsAllowed(context)) return "Benachrichtigungen oder Alarmkanal deaktiviert."
        val audio = context.getSystemService(AudioManager::class.java)
        if (audio.getStreamVolume(AudioManager.STREAM_ALARM) == 0) return "Alarm-Lautstärke ist 0."
        return null
    }

    fun dndWarning(context: Context): String? {
        val filter = context.getSystemService(NotificationManager::class.java).currentInterruptionFilter
        return if (filter != NotificationManager.INTERRUPTION_FILTER_ALL)
            "Nicht stören/Alarmfilter aktiv oder unbekannt. Hörbarkeit prüfen." else null
    }
}

internal class AlarmOutput(private val context: Context) {
    private var tone: ToneGenerator? = null

    @Suppress("DEPRECATION")
    fun pulse(): Boolean {
        val started = runCatching {
            val generator = tone ?: ToneGenerator(AudioManager.STREAM_ALARM, 85).also { tone = it }
            generator.startTone(ToneGenerator.TONE_PROP_BEEP2, 700)
        }.getOrDefault(false)
        runCatching {
            val vibrator = context.getSystemService(Vibrator::class.java)
            if (vibrator?.hasVibrator() == true) {
                vibrator.vibrate(VibrationEffect.createOneShot(350, VibrationEffect.DEFAULT_AMPLITUDE))
            }
        }
        return started
    }

    @Suppress("DEPRECATION")
    fun silence() {
        runCatching { tone?.stopTone() }
        runCatching { context.getSystemService(Vibrator::class.java)?.cancel() }
    }

    fun release() {
        silence()
        runCatching { tone?.release() }
        tone = null
    }
}
