package io.github.mmue90.betterbabycam.prototype.core.monitoring

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioAttributes
import android.media.AudioManager
import android.media.ToneGenerator
import android.os.Build
import android.os.CombinedVibration
import android.os.VibrationAttributes
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager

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

    fun vibrationWarning(context: Context): String? = try {
        when {
            context.checkSelfPermission(Manifest.permission.VIBRATE) != PackageManager.PERMISSION_GRANTED -> VibrationResult.NO_PERMISSION.issue
            !alarmVibratorAvailable(context) -> VibrationResult.NO_VIBRATOR.issue
            else -> null
        }
    } catch (_: Exception) { VibrationResult.FAILED.issue }

    fun dndWarning(context: Context): String? {
        val filter = context.getSystemService(NotificationManager::class.java).currentInterruptionFilter
        return if (filter != NotificationManager.INTERRUPTION_FILTER_ALL)
            "Nicht stören/Alarmfilter aktiv oder unbekannt. Ton und Vibration prüfen." else null
    }
}

// Ab Android 12 den Standardvibrator über den Manager beziehen.
@Suppress("DEPRECATION")
private fun alarmVibrator(context: Context): Vibrator? =
    if (Build.VERSION.SDK_INT >= 31) {
        context.getSystemService(VibratorManager::class.java)?.defaultVibrator
    } else {
        context.getSystemService(Vibrator::class.java)
    }

private fun alarmVibratorAvailable(context: Context): Boolean =
    if (Build.VERSION.SDK_INT >= 33) {
        context.getSystemService(VibratorManager::class.java)?.vibratorIds?.isNotEmpty() == true
    } else {
        alarmVibrator(context)?.hasVibrator() == true
    }

internal class AlarmOutput(private val context: Context) {
    private var tone: ToneGenerator? = null

    fun pulse(): AlarmPulseResult = attemptAlarmPulse(
        tone = {
            val generator = tone ?: ToneGenerator(AudioManager.STREAM_ALARM, 85).also { tone = it }
            generator.startTone(ToneGenerator.TONE_PROP_BEEP2, 700)
        },
        vibration = { requestVibration() },
    )

    @Suppress("DEPRECATION")
    private fun requestVibration(): VibrationResult {
        if (context.checkSelfPermission(Manifest.permission.VIBRATE) != PackageManager.PERMISSION_GRANTED) {
            return VibrationResult.NO_PERMISSION
        }
        val effect = VibrationEffect.createOneShot(350,VibrationEffect.DEFAULT_AMPLITUDE)
        // Ab API 33 direkt über den Manager anfordern, nicht über defaultVibrator.
        // Alarmklassifizierung beibehalten; keine Umgehung von Benutzereinstellungen.
        if (Build.VERSION.SDK_INT >= 33) {
            val manager = context.getSystemService(VibratorManager::class.java)
                ?: return VibrationResult.NO_VIBRATOR
            if (manager.vibratorIds.isEmpty()) return VibrationResult.NO_VIBRATOR
            val combined = CombinedVibration.createParallel(effect)
            val attributes = VibrationAttributes.createForUsage(VibrationAttributes.USAGE_ALARM)
            manager.vibrate(combined,attributes)
            return VibrationResult.REQUESTED_MANAGER
        }
        // Kompatibler Pfad für Android 10 bis 12L.
        val vibrator = alarmVibrator(context)
        if (vibrator == null || !vibrator.hasVibrator()) return VibrationResult.NO_VIBRATOR
        vibrator.vibrate(effect,AudioAttributes.Builder()
            .setUsage(AudioAttributes.USAGE_ALARM)
            .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
            .build())
        return VibrationResult.REQUESTED
    }

    fun silence() {
        runCatching { tone?.stopTone() }
        runCatching {
            if (Build.VERSION.SDK_INT >= 33) {
                context.getSystemService(VibratorManager::class.java)?.cancel()
            } else {
                alarmVibrator(context)?.cancel()
            }
        }
    }

    fun release() {
        silence()
        runCatching { tone?.release() }
        tone = null
    }
}
