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
    const val EVENT = "lab_events_v1"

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
        // Ereignisse separat, ohne den kritischen Alarmkanal umzudefinieren.
        manager.createNotificationChannel(
            NotificationChannel(EVENT, "Labor – Bewegungs- und Geräuschereignisse", NotificationManager.IMPORTANCE_DEFAULT).apply {
                lockscreenVisibility = android.app.Notification.VISIBILITY_PRIVATE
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

    fun availability(context: Context): AlarmAvailability {
        val audio = context.getSystemService(AudioManager::class.java)
        val category = AlarmSettings(context).category()
        val stream = alarmStream(category)
        val ringerMode = audio.ringerMode
        val toneEnabled = audio.getStreamVolume(stream) > 0 && !audio.isStreamMute(stream) &&
            (category == AlarmCategory.ALARM || ringerMode == AudioManager.RINGER_MODE_NORMAL)
        val vibrationIssue = vibrationWarning(context)
        return AlarmAvailability(notificationsAllowed(context), toneEnabled, vibrationIssue)
    }

    fun blockingIssue(context: Context): String? = availability(context).blockingIssue

    fun modeDescription(context: Context): String = availability(context).description

    fun vibrationWarning(context: Context): String? = try {
        when {
            context.checkSelfPermission(Manifest.permission.VIBRATE) != PackageManager.PERMISSION_GRANTED -> VibrationResult.NO_PERMISSION.issue
            !alarmVibratorAvailable(context) -> VibrationResult.NO_VIBRATOR.issue
            notificationSilenced(context, AlarmSettings(context).category()) -> VibrationResult.SILENT_MODE.issue
            else -> null
        }
    } catch (_: Exception) { VibrationResult.FAILED.issue }

    fun dndWarning(context: Context): String? {
        val filter = context.getSystemService(NotificationManager::class.java).currentInterruptionFilter
        return if (filter != NotificationManager.INTERRUPTION_FILTER_ALL)
            "Nicht stören/Alarmfilter aktiv oder unbekannt. Ton und Vibration prüfen." else null
    }
}

private fun alarmStream(category: AlarmCategory): Int =
    if (category == AlarmCategory.ALARM) AudioManager.STREAM_ALARM else AudioManager.STREAM_NOTIFICATION

private fun notificationSilenced(context: Context, category: AlarmCategory): Boolean =
    category == AlarmCategory.NOTIFICATION &&
        context.getSystemService(AudioManager::class.java).ringerMode == AudioManager.RINGER_MODE_SILENT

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
    private var toneCategory: AlarmCategory? = null

    fun pulse(): AlarmPulseResult {
        val category = AlarmSettings(context).category()
        // Bei jedem Puls neu prüfen: auch Lautstärkeänderungen im laufenden Betrieb gelten.
        val toneEnabled = AlarmChannels.availability(context).toneEnabled
        if (!toneEnabled) runCatching { tone?.stopTone() }
        return attemptAlarmPulse(
            tone = {
                if (toneCategory != category) { tone?.release(); tone = null; toneCategory = category }
                val generator = tone ?: ToneGenerator(alarmStream(category), 85).also { tone = it }
                generator.startTone(ToneGenerator.TONE_PROP_BEEP2, 700)
            },
            vibration = { requestVibration(category) },
            toneEnabled = toneEnabled,
        )
    }

    @Suppress("DEPRECATION")
    private fun requestVibration(category: AlarmCategory): VibrationResult {
        if (context.checkSelfPermission(Manifest.permission.VIBRATE) != PackageManager.PERMISSION_GRANTED) {
            return VibrationResult.NO_PERMISSION
        }
        if (notificationSilenced(context, category)) return VibrationResult.SILENT_MODE
        val effect = VibrationEffect.createOneShot(350,VibrationEffect.DEFAULT_AMPLITUDE)
        // Ab API 33 direkt über den Manager anfordern, nicht über defaultVibrator.
        // Alarmklassifizierung beibehalten; keine Umgehung von Benutzereinstellungen.
        if (Build.VERSION.SDK_INT >= 33) {
            val manager = context.getSystemService(VibratorManager::class.java)
                ?: return VibrationResult.NO_VIBRATOR
            if (manager.vibratorIds.isEmpty()) return VibrationResult.NO_VIBRATOR
            val combined = CombinedVibration.createParallel(effect)
            val attributes = VibrationAttributes.createForUsage(if (category == AlarmCategory.ALARM)
                VibrationAttributes.USAGE_ALARM else VibrationAttributes.USAGE_NOTIFICATION)
            manager.vibrate(combined,attributes)
            return if (category == AlarmCategory.ALARM) VibrationResult.REQUESTED_MANAGER else VibrationResult.REQUESTED_NOTIFICATION_MANAGER
        }
        // Kompatibler Pfad für Android 10 bis 12L.
        val vibrator = alarmVibrator(context)
        if (vibrator == null || !vibrator.hasVibrator()) return VibrationResult.NO_VIBRATOR
        vibrator.vibrate(effect,AudioAttributes.Builder()
            .setUsage(if (category == AlarmCategory.ALARM) AudioAttributes.USAGE_ALARM else AudioAttributes.USAGE_NOTIFICATION)
            .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
            .build())
        return if (category == AlarmCategory.ALARM) VibrationResult.REQUESTED else VibrationResult.REQUESTED_NOTIFICATION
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
