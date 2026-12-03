package io.github.mmue90.betterbabycam.prototype.core.monitoring

import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.os.SystemClock
import io.github.mmue90.betterbabycam.prototype.MainActivity
import io.github.mmue90.betterbabycam.prototype.R
import io.github.mmue90.betterbabycam.prototype.core.testing.SimulatedCamera
import io.github.mmue90.betterbabycam.prototype.core.testing.SimulationMode
import java.util.UUID
import java.util.Locale

class MonitoringService : Service() {
    companion object {
        private val labClientId = UUID.randomUUID().toString()
        private val labBootId = UUID.randomUUID().toString()
        const val START = "lab.start"
        const val STOP = "lab.stop"
        const val MODE = "lab.mode"
        const val SCHEDULE = "lab.schedule"
        const val TEST_ALARM = "lab.test_alarm"
        const val CAMERA_ID = "camera_id"
        const val SIM_MODE = "simulation_mode"
        const val CONFIRM_STOP = "lab.confirm_stop"
        private const val STATUS_ID = 101
        private const val ALARM_ID = 102
    }

    // Der Spike hat weder Netzwerk noch blockierende Medienarbeit.
    // Alle Testbefehle und Ticks werden auf demselben Looper serialisiert.
    private val handler = Handler(Looper.getMainLooper())
    private var running = false
    private var startedAt = 0L
    private var wakeLock: PowerManager.WakeLock? = null
    private var cameras = emptyList<SimulatedCamera>()
    private lateinit var scheduler: SchedulerWatch
    private lateinit var output: AlarmOutput
    private var lastPulse: Long? = null
    private var testUntil = 0L
    private var toneFailed = false
    private var previousAlarmKey = ""
    private var notificationKey = ""
    private val stateKeys = mutableMapOf<Int, String>()
    private val events = ArrayDeque<String>()

    private val tickTask = object : Runnable {
        override fun run() {
            if (!running) return
            try {
                tick()
                handler.postDelayed(this, 250)
            } catch (error: Exception) {
                end("Testdienst fehlgeschlagen: ${error.javaClass.simpleName}")
            }
        }
    }

    override fun onCreate() {
        super.onCreate()
        AlarmChannels.create(this)
        output = AlarmOutput(this)
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            START -> if (!running) begin()
            STOP -> end("Simulation durch Nutzer gestoppt. Keine Kameraüberwachung.")
            MODE -> if (running) {
                val camera = cameras.find { it.id == intent.getIntExtra(CAMERA_ID, -1) }
                val mode = SimulationMode.entries.find { it.name == intent.getStringExtra(SIM_MODE) }
                if (camera != null && mode != null) {
                    camera.setMode(mode)
                    record(SystemClock.elapsedRealtime(), "Kamera ${camera.id}: ${mode.label}")
                }
            } else stopSelf()
            SCHEDULE -> if (running) {
                val now = SystemClock.elapsedRealtime()
                cameras.find { it.id == intent.getIntExtra(CAMERA_ID, -1) }?.let {
                    it.scheduleLoss(now)
                    record(now, "Kamera ${it.id}: Ausfall in 15 s geplant")
                }
            } else stopSelf()
            TEST_ALARM -> if (running) {
                testUntil = SystemClock.elapsedRealtime() + 3_000
                lastPulse = null
            } else stopSelf()
            else -> if (!running) stopSelf()
        }
        return START_NOT_STICKY
    }

    @SuppressLint("WakelockTimeout")
    private fun begin() {
        val blocker = AlarmChannels.blockingIssue(this)
        if (blocker != null) {
            end("Start abgelehnt: $blocker")
            return
        }
        try {
            val notification = statusNotification("Test startet – keine echten Kameras")
            if (Build.VERSION.SDK_INT >= 34) {
                startForeground(STATUS_ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
            } else {
                startForeground(STATUS_ID, notification)
            }
            wakeLock = getSystemService(PowerManager::class.java)
                .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "BetterBabyCam:LabMonitoring")
                .apply {
                    setReferenceCounted(false)
                    // Nur während des explizit gestarteten Tests; Freigabe bei jedem Stop.
                    acquire()
                }
            startedAt = SystemClock.elapsedRealtime()
            scheduler = SchedulerWatch(startedAt)
            cameras = (1..2).map { SimulatedCamera(it, startedAt, labClientId, labBootId) }
            running = true
            events.clear()
            stateKeys.clear()
            record(startedAt, "Testlauf gestartet – nur Simulation")
            handler.post(tickTask)
        } catch (error: Exception) {
            end("Start fehlgeschlagen: ${error.javaClass.simpleName}")
        }
    }

    private fun record(now: Long, message: String) {
        val seconds = (now - startedAt).coerceAtLeast(0) / 1000.0
        events.addLast(String.format(Locale.GERMANY, "%6.1f s  %s", seconds, message))
        while (events.size > 30) events.removeFirst()
    }

    private fun tick() {
        val now = SystemClock.elapsedRealtime()
        val previousTiming = scheduler.state
        scheduler.observe(now)
        if (scheduler.state != previousTiming) {
            record(now, "Zeitgeberlücke: ${scheduler.maxGapMs} ms (${scheduler.state})")
        }
        val readings = cameras.map { it.tick(now) }
        readings.forEach {
            val hb = it.heartbeat
            val key = "${hb.state}:${hb.reason}"
            if (stateKeys.put(it.id, key) != key) {
                record(now, "Kamera ${it.id}: ${hb.state} / ${hb.reason} " +
                    "(HB ${hb.heartbeatAgeMs} ms, ACK ${hb.ackAgeMs} ms)")
            }
        }
        val alarmLabels = readings.filter { it.heartbeat.state == LabState.ALARM }
            .map { "Kamera ${it.id}: ${it.heartbeat.reason}" }.toMutableList()
        if (scheduler.state == TimingState.ALARM) alarmLabels.add("Zeitgeberlücke – Test unzuverlässig")
        val key = alarmLabels.joinToString(" | ")
        val testing = now < testUntil
        val active = key.isNotEmpty() || testing
        if (active) {
            val pulseAt = lastPulse
            if (pulseAt == null || now - pulseAt >= 2_000 || key != previousAlarmKey) {
                toneFailed = !output.pulse()
                lastPulse = now
                if (toneFailed) record(now, "Alarmton konnte nicht gestartet werden")
            }
        } else if (lastPulse != null) {
            output.silence()
            lastPulse = null
        }
        previousAlarmKey = key
        val issue = listOfNotNull(
            AlarmChannels.blockingIssue(this),
            AlarmChannels.dndWarning(this),
            if (toneFailed) "Letzter Tonstart fehlgeschlagen." else null,
        ).joinToString(" ").ifBlank { null }
        val warnings = readings.count { it.heartbeat.state == LabState.WARNING }
        val status = when {
            key.isNotEmpty() -> "LABORALARM: $key"
            testing -> "Testalarm aktiv"
            scheduler.state == TimingState.WARNING -> "Warnung: Zeitgeberlücke"
            warnings > 0 -> "$warnings simulierte Verbindungswarnung(en)"
            else -> "2 Testkameras – keine reale Überwachung"
        }
        updateNotifications(status, key, issue)
        LabRuntime.publish(LabRunState(
            running = true,
            elapsedMs = now - startedAt,
            cameras = readings,
            schedulerState = scheduler.state,
            maxTickGapMs = scheduler.maxGapMs,
            testAlarmActive = testing,
            outputIssue = issue,
            log = events.toList(),
            message = status,
        ))
    }

    private fun openApp(confirmStop: Boolean = false): PendingIntent {
        val intent = Intent(this, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        if (confirmStop) intent.action = CONFIRM_STOP
        return PendingIntent.getActivity(this, if (confirmStop) 2 else 1, intent,
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
    }

    @Suppress("DEPRECATION")
    private fun statusNotification(message: String): Notification =
        Notification.Builder(this, AlarmChannels.STATUS)
            .setSmallIcon(R.drawable.ic_monitor)
            .setContentTitle("Better Baby Cam – nur Simulation")
            .setContentText(message)
            .setStyle(Notification.BigTextStyle().bigText(message))
            .setContentIntent(openApp())
            .addAction(R.drawable.ic_monitor, "Stopp …", openApp(true))
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .build()

    @SuppressLint("MissingPermission")
    private fun updateNotifications(status: String, alarm: String, issue: String?) {
        val manager = getSystemService(NotificationManager::class.java)
        if (!AlarmChannels.notificationsAllowed(this)) {
            notificationKey = ""
            return
        }
        val text = listOfNotNull(status, issue).joinToString(" – ")
        val key = "$text|$alarm"
        if (key == notificationKey) return
        notificationKey = key
        manager.notify(STATUS_ID, statusNotification(text))
        if (alarm.isEmpty()) manager.cancel(ALARM_ID)
        else manager.notify(ALARM_ID,
            Notification.Builder(this, AlarmChannels.ALARM)
                .setSmallIcon(R.drawable.ic_monitor)
                .setContentTitle("LABOR – simulierter Alarm")
                .setContentText(alarm)
                .setStyle(Notification.BigTextStyle().bigText(alarm))
                .setCategory(Notification.CATEGORY_ALARM)
                .setContentIntent(openApp())
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .build())
    }

    private fun cleanup() {
        running = false
        handler.removeCallbacksAndMessages(null)
        output.release()
        wakeLock?.let { if (it.isHeld) it.release() }
        wakeLock = null
        getSystemService(NotificationManager::class.java).cancel(ALARM_ID)
        stopForeground(STOP_FOREGROUND_REMOVE)
        cameras.forEach { it.stop() }
        cameras = emptyList()
        lastPulse = null
        previousAlarmKey = ""
        notificationKey = ""
        testUntil = 0
        toneFailed = false
    }

    private fun end(message: String) {
        val finalLog = events.toList()
        cleanup()
        LabRuntime.publish(LabRunState(message = message, log = finalLog))
        stopSelf()
    }

    override fun onDestroy() {
        val wasRunning = running
        cleanup()
        if (wasRunning) {
            LabRuntime.publish(LabRunState(
                message = "Testdienst beendet. Keine Kameraüberwachung.",
                log = events.toList(),
            ))
        }
        super.onDestroy()
    }
}
