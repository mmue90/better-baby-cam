package io.github.mmue90.betterbabycam.prototype.core.monitoring
import io.github.mmue90.betterbabycam.prototype.core.media.MediaJournal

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
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import io.github.mmue90.betterbabycam.prototype.MainActivity
import io.github.mmue90.betterbabycam.prototype.R
import io.github.mmue90.betterbabycam.prototype.core.testing.SimulatedCamera
import io.github.mmue90.betterbabycam.prototype.core.testing.SimulationMode
import io.github.mmue90.betterbabycam.prototype.core.security.IdentityStore
import io.github.mmue90.betterbabycam.prototype.core.network.NetworkSelector
import io.github.mmue90.betterbabycam.prototype.core.network.LocalAddress
import java.util.UUID
import java.util.Locale

class MonitoringService : Service() {
    companion object {
        private val labClientId = UUID.randomUUID().toString()
        private val labBootId = UUID.randomUUID().toString()
        const val START = "lab.start"
        const val CHILD_MODE = "lab.child_mode"
        const val START_NETWORK = "lab.start_network"
        const val PEER_IDS = "peer_ids"
        const val PEER_ADDRESSES = "peer_addresses"
        const val STOP = "lab.stop"
        const val MODE = "lab.mode"
        const val SCHEDULE = "lab.schedule"
        const val TEST_ALARM = "lab.test_alarm"
        const val DELAY_MS = "delay_ms"
        const val CAMERA_ID = "camera_id"
        const val SIM_MODE = "simulation_mode"
        const val CONFIRM_STOP = "lab.confirm_stop"
        const val SHOW_EVENTS = "lab.show_events"
        private const val STATUS_ID = 101
        private const val ALARM_ID = 102
        private const val EVENT_ID_BASE = 200
    }

    // Sitzungslogik auf dem Service-Looper; Socket-I/O und Identitätsladen auf Worker-Threads.
    // Alle Testbefehle und Ticks werden auf demselben Looper serialisiert.
    private val handler = Handler(Looper.getMainLooper())
    private var running = false
    private var startedAt = 0L
    private var wakeLock: PowerManager.WakeLock? = null
    private var cameras = emptyList<SimulatedCamera>()
    private var remoteCameras = emptyList<RemoteCamera>()
    private var childMode = false
    private var networkMode = false
    private var initializing = false
    private var loadFailed = false
    private var runGeneration = 0L
    private var wifiCallback: ConnectivityManager.NetworkCallback? = null
    private lateinit var scheduler: SchedulerWatch
    private lateinit var output: AlarmOutput
    private var lastPulse: Long? = null
    private var testUntil = 0L
    private var lastOutput: AlarmPulseResult? = null
    private var previousAlarmKey = ""
    private var previousPriority = AlarmPriority.NONE
    private val batteryKeys = mutableMapOf<Int,BatteryLevel>()
    private var notificationKey = ""
    private val stateKeys = mutableMapOf<Int, String>()
    private val diagnosticKeys = mutableMapOf<Int, SessionDiagnostics>()
    private val events = DiagnosticJournal()
    private val eventHistory = LabEventHistory()
    private var lastSample = 0L

    private var previousTick = 0L
    private val tickTask = object : Runnable {
        override fun run() {
            if (!running) return
            try {
                val start = SystemClock.elapsedRealtime()
                val gap = if(previousTick == 0L) 0L else start-previousTick
                previousTick = start
                tick()
                val cost = SystemClock.elapsedRealtime()-start
                if(childMode && (gap >= 500 || cost >= 150))
                    MediaJournal.log("control_tick gap_ms=$gap work_ms=$cost")
                handler.postDelayed(this, if(childMode) (250L-cost).coerceAtLeast(25L) else 250L)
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
            START -> if (!running) {
                if (io.github.mmue90.betterbabycam.prototype.core.media.WebRtcReceiverProbe.running) stopSelf() else begin(null)
            }
            START_NETWORK -> if (!running) {
                if (io.github.mmue90.betterbabycam.prototype.core.media.WebRtcReceiverProbe.running) { stopSelf(); return START_NOT_STICKY }
                val ids = intent.getStringArrayListExtra(PEER_IDS).orEmpty()
                val addresses = intent.getStringArrayListExtra(PEER_ADDRESSES).orEmpty()
                if (ids.size != addresses.size || ids.size !in 1..4 || ids.distinct().size != ids.size) {
                    end("Start abgelehnt: Ungültige Serverauswahl.")
                } else begin(ids.zip(addresses).map { RemoteEndpoint(it.first,it.second,intent.getBooleanExtra(CHILD_MODE,false)) })
            }
            STOP -> {
                if(childMode) MediaJournal.log("control_stop reason=user")
                end("Labortest durch Nutzer gestoppt. Keine Kameraüberwachung.")
            }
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
                    val delay = intent.getLongExtra(DELAY_MS,15000L).coerceIn(15000L,86400000L)
                    it.scheduleLoss(now,delay)
                    record(now, "Kamera ${it.id}: Ausfall in ${delay/1000} s geplant")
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
    private fun begin(endpoints: List<RemoteEndpoint>?) {
        val blocker = AlarmChannels.blockingIssue(this)
        if (blocker != null) {
            end("Start abgelehnt: $blocker")
            return
        }
        try {
            childMode = endpoints?.firstOrNull()?.child == true
            if(childMode) MediaJournal.monitor(this,true)
            networkMode = endpoints != null
            initializing = networkMode
            loadFailed = false
            val notification = statusNotification(if (childMode) "Kinderclient wird verbunden" else "Test startet – keine echten Kameras")
            if (Build.VERSION.SDK_INT >= 34) {
                startForeground(STATUS_ID, notification, if (networkMode)
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE else ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
            } else {
                startForeground(STATUS_ID, notification, if (networkMode)
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE else 0)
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
            if (endpoints == null) cameras = (1..2).map { SimulatedCamera(it, startedAt, labClientId, labBootId) }
            running = true
            events.clear()
            eventHistory.clear()
            lastSample = startedAt
            stateKeys.clear()
            diagnosticKeys.clear()
            batteryKeys.clear()
            record(startedAt,"Ausgabekategorie: ${AlarmSettings(this).category().label}")
            record(startedAt, if (childMode) "Kinderclient-Status gestartet" else if (networkMode) "WSS-Labortest gestartet" else "Testlauf gestartet – interne Simulation")
            LabRuntime.publish(LabRunState(running = true, childMode = childMode, networkMode = networkMode, initializing = initializing,
                message = "Test startet – keine echte Überwachung"))
            if (endpoints != null) {
                watchWifi()
                loadRemote(endpoints,++runGeneration,startedAt)
            }
            handler.post(tickTask)
        } catch (error: Exception) {
            end("Start fehlgeschlagen: ${error.javaClass.simpleName}")
        }
    }

    private fun watchWifi() {
        val cm = getSystemService(ConnectivityManager::class.java)
        val generation = runGeneration + 1
        val callback = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: Network) {
                handler.post {
                    if (running && networkMode && generation == runGeneration) {
                        val now = SystemClock.elapsedRealtime()
                        remoteCameras.forEach { it.retryNow(now) }
                    }
                }
            }
        }
        // Callback beschleunigt den Reconnect, erlaubt aber keinen neuen Default-Socket.
        cm.registerNetworkCallback(NetworkRequest.Builder()
            .addTransportType(NetworkCapabilities.TRANSPORT_WIFI).build(),callback)
        wifiCallback = callback
    }

    private fun loadRemote(endpoints: List<RemoteEndpoint>, generation: Long, start: Long) {
        Thread({
            val result = runCatching {
                val identity = IdentityStore(applicationContext).load() ?: error("Keine Laboridentität.")
                val selector = NetworkSelector(applicationContext)
                endpoints.mapIndexed { index, endpoint ->
                    LocalAddress.parse(endpoint.address)
                    val peer = identity.manifest.peer(endpoint.serverId)
                    RemoteCamera(index+1,identity,peer,endpoint,selector,labBootId,start)
                }
            }
            handler.post {
                if (running && runGeneration == generation) {
                    initializing = false
                    result.onSuccess { remoteCameras = it }.onFailure {
                        loadFailed = true
                        record(SystemClock.elapsedRealtime(),"Laboridentität oder Serverauswahl ungültig")
                    }
                }
            }
        },"babycam-identity-load").apply { isDaemon = true; start() }
    }

    private fun record(now: Long, message: String) {
        val seconds = (now - startedAt).coerceAtLeast(0) / 1000.0
        events.add(String.format(Locale.GERMANY, "%9.3f s  %s", seconds, message))
    }

    private fun tick() {
        val now = SystemClock.elapsedRealtime()
        val previousTiming = scheduler.state
        scheduler.observe(now)
        if (scheduler.state != previousTiming) {
            record(now, "Zeitgeberlücke: ${scheduler.maxGapMs} ms (${scheduler.state})")
        }
        val readings = if (networkMode) remoteCameras.map { it.tick(now) } else cameras.map { it.tick(now) }
        readings.forEach {
            val newEvents = if (childMode) emptyList() else eventHistory.observe(it,(now-startedAt).coerceAtLeast(0))
            if (newEvents.isNotEmpty()) notifyEvent(it.id,newEvents,now)
            val hb = it.heartbeat
            val d = it.diagnostics
            if (diagnosticKeys.put(it.id,d) != d) {
                record(now,"Kamera ${it.id}: Versuche ${d.attempts}, Sitzungsabbrüche ${d.failures}; " +
                    "letzte Ursache: ${d.lastFailure?.label ?: "keine"}, Close ${d.lastCloseCode ?: "-"} " +
                    "(HB ${hb.heartbeatAgeMs} ms, ACK ${hb.ackAgeMs} ms)")
            }
            val key = "${hb.state}:${hb.reason}"
            if (stateKeys.put(it.id, key) != key) {
                record(now, "Kamera ${it.id}: ${hb.state} / ${hb.reason} " +
                    "(HB ${hb.heartbeatAgeMs} ms, ACK ${hb.ackAgeMs} ms)")
            }
        }
        if (now-lastSample >= 60000) {
            lastSample = now
            val phone = getSystemService(android.os.BatteryManager::class.java)
            val capacity = phone.getIntProperty(android.os.BatteryManager.BATTERY_PROPERTY_CAPACITY)
            val mem = android.os.Debug.getNativeHeapAllocatedSize()/1024
            record(now,"Stichprobe: Telefonakku ${if(capacity in 0..100) "$capacity %" else "unbekannt"}; " +
                "Native Heap ${mem} KiB; Prozess-CPU ${android.os.Process.getElapsedCpuTime()} ms; max Tick-Lücke ${scheduler.maxGapMs} ms")
            readings.forEach { camera ->
                record(now,"Kamera ${camera.id}: HB ${camera.heartbeat.heartbeatAgeMs} ms, ACK ${camera.heartbeat.ackAgeMs} ms, ${camera.heartbeat.state}")
            }
        }
        val alarmLabels = readings.filter { it.heartbeat.state == LabState.ALARM }
            .map { "Kamera ${it.id}: ${it.heartbeat.reason}" }.toMutableList()
        if (loadFailed || initializing && now-startedAt >= ALARM_MS) alarmLabels.add("Laboridentität / Netzwerkstart fehlgeschlagen")
        if (scheduler.state == TimingState.ALARM) alarmLabels.add("Zeitgeberlücke – Test unzuverlässig")
        val batteryLabels = readings.mapNotNull { camera ->
            val battery = camera.battery ?: return@mapNotNull null
            val previous = batteryKeys.put(camera.id,battery.level)
            if (previous != battery.level) {
                val text = battery.warning ?: if (battery.level == BatteryLevel.WAITING)
                    "Warte auf Akkustatus" else "Akkustand wieder normal"
                record(now,"Kamera ${camera.id}: $text")
            }
            battery.warning?.let { "Kamera ${camera.id}: $it" }
        }
        val key = alarmLabels.joinToString(" | ")
        val batteryKey = batteryLabels.joinToString(" | ")
        val testing = now < testUntil
        val priority = alarmPriority(key.isNotEmpty(),testing,batteryKey.isNotEmpty())
        val pulseKey = if (priority == AlarmPriority.ALARM) key else batteryKey
        if (priority != AlarmPriority.NONE) {
            if (pulseDue(now,lastPulse,priority,priority != previousPriority || pulseKey != previousAlarmKey)) {
                val result = output.pulse()
                if (lastOutput?.toneDescription != result.toneDescription) {
                    record(now,result.toneDescription)
                }
                if (lastOutput?.vibration != result.vibration) record(now,result.vibration.description)
                lastOutput = result
                lastPulse = now
            }
        } else if (lastPulse != null) {
            output.silence()
            lastPulse = null
        }
        previousAlarmKey = pulseKey
        previousPriority = priority
        val issue = listOfNotNull(
            AlarmChannels.blockingIssue(this),
            AlarmChannels.dndWarning(this),
            AlarmChannels.vibrationWarning(this),
        ).plus(lastOutput?.issues.orEmpty()).distinct().joinToString(" ").ifBlank { null }
        val warnings = readings.count { it.heartbeat.state == LabState.WARNING }
        val status = when {
            key.isNotEmpty() -> "LABORALARM: $key"
            testing -> "Testalarm aktiv"
            scheduler.state == TimingState.WARNING -> "Warnung: Zeitgeberlücke"
            warnings > 0 -> "$warnings Verbindungswarnung(en) – Labor"
            batteryKey.isNotEmpty() -> "AKKUWARNUNG: $batteryKey"
            initializing -> "Laboridentität wird geprüft …"
            readings.any { it.heartbeat.state == LabState.WAITING } -> "Warte auf Testverbindung(en)"
            childMode -> "${readings.size} Kinderclient(s) · nur Status, keine Medien"
            else -> "${readings.size} Testkameras – keine reale Überwachung"
        }
        val visibleStatus = if (batteryKey.isNotEmpty() && !status.startsWith("AKKUWARNUNG:")) "$status – AKKUWARNUNG: $batteryKey" else status
        if(childMode) {
            val control = readings.mapIndexed { slot,reading ->
                "slot=$slot hb=${reading.heartbeat.state} attempts=${reading.diagnostics.attempts} " +
                    "failures=${reading.diagnostics.failures} motion=${reading.status?.event?.motion} " +
                    "sound=${reading.status?.event?.sound} battery_pct=${reading.battery?.percent ?: "unknown"}"
            }.joinToString(" | ") + " priority=$priority alarm=${key.isNotEmpty()} warnings=$warnings"
            if(control != lastControl) MediaJournal.log("transition $control")
            lastControl = control
        }
        updateNotifications(visibleStatus, key, batteryKey, issue)
        LabRuntime.publish(LabRunState(
            running = true,
            childMode = childMode, networkMode = networkMode,
            initializing = initializing,
            elapsedMs = now - startedAt,
            cameras = readings,
            schedulerState = scheduler.state,
            maxTickGapMs = scheduler.maxGapMs,
            testAlarmActive = testing,
            outputIssue = issue,
            vibrationStatus = lastOutput?.vibration?.description,
            log = events.snapshot(),
            droppedEvents = events.dropped,
            eventHistory = eventHistory.snapshot(),
            message = visibleStatus,
        ))
    }

    private fun openApp(confirmStop: Boolean = false): PendingIntent {
        val intent = Intent(this, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        if (confirmStop) intent.action = CONFIRM_STOP
        return PendingIntent.getActivity(this, if (confirmStop) 2 else 1, intent,
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
    }

    @SuppressLint("MissingPermission")
    private fun notifyEvent(id: Int, kinds: List<EventKind>, now: Long) {
        // Kein Ereignisbenachrichtigungsfehler darf die Überwachung stoppen.
        try {
            val manager = getSystemService(NotificationManager::class.java)
            if (!manager.areNotificationsEnabled() ||
                (manager.getNotificationChannel(AlarmChannels.EVENT)?.importance ?: 0) == NotificationManager.IMPORTANCE_NONE) return
            val intent = Intent(this,MainActivity::class.java).setAction(SHOW_EVENTS)
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            val open = PendingIntent.getActivity(this,3,intent,PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
            manager.notify(EVENT_ID_BASE+id,Notification.Builder(this,AlarmChannels.EVENT)
                .setSmallIcon(R.drawable.ic_monitor)
                .setContentTitle("LABOR – simuliertes Ereignis")
                .setContentText("Kamera $id: ${kinds.joinToString(" / ") { it.label }}")
                .setCategory(Notification.CATEGORY_EVENT)
                .setVisibility(Notification.VISIBILITY_PRIVATE)
                .setAutoCancel(true)
                .setContentIntent(open)
                .build())
        } catch (_: Exception) {
            record(now,"Kamera $id: Ereignisbenachrichtigung fehlgeschlagen")
        }
    }

    @Suppress("DEPRECATION")
    private fun statusNotification(message: String): Notification =
        Notification.Builder(this, AlarmChannels.STATUS)
            .setSmallIcon(R.drawable.ic_monitor)
            .setContentTitle(if (childMode) "Kinderclient · Status im Labor" else if (networkMode) "Better Baby Cam – WSS-Labor" else "Better Baby Cam – interne Simulation")
            .setContentText(message)
            .setStyle(Notification.BigTextStyle().bigText(message))
            .setContentIntent(openApp())
            .addAction(R.drawable.ic_monitor, "Stopp …", openApp(true))
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .build()

    @SuppressLint("MissingPermission")
    private fun updateNotifications(status: String, alarm: String, batteryWarning: String, issue: String?) {
        val manager = getSystemService(NotificationManager::class.java)
        if (!AlarmChannels.notificationsAllowed(this)) {
            notificationKey = ""
            return
        }
        val text = listOfNotNull(status, issue).joinToString(" – ")
        val key = "$text|$alarm|$batteryWarning"
        if (key == notificationKey) return
        notificationKey = key
        manager.notify(STATUS_ID, statusNotification(text))
        val detail = listOf(alarm,batteryWarning).filter { it.isNotBlank() }.joinToString(" – ")
        if (detail.isEmpty()) manager.cancel(ALARM_ID)
        else manager.notify(ALARM_ID,
            Notification.Builder(this, AlarmChannels.ALARM)
                .setSmallIcon(R.drawable.ic_monitor)
                .setContentTitle(if (alarm.isNotEmpty()) "LABOR – Testalarm / Fehler" else "LABOR – Akkuwarnung")
                .setContentText(detail)
                .setStyle(Notification.BigTextStyle().bigText(detail))
                .setCategory(if (alarm.isNotEmpty() && AlarmSettings(this).category() == AlarmCategory.ALARM) Notification.CATEGORY_ALARM else Notification.CATEGORY_STATUS)
                .setContentIntent(openApp())
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .build())
    }

    private var lastControl = ""

    private fun cleanup() {
        previousTick = 0L
        lastControl = ""
        if(childMode) MediaJournal.monitor(this,false)
        running = false
        handler.removeCallbacksAndMessages(null)
        output.release()
        wakeLock?.let { if (it.isHeld) it.release() }
        wakeLock = null
        getSystemService(NotificationManager::class.java).apply {
            cancel(ALARM_ID)
            (1..4).forEach { cancel(EVENT_ID_BASE+it) }
        }
        stopForeground(STOP_FOREGROUND_REMOVE)
        cameras.forEach { it.stop() }
        cameras = emptyList()
        wifiCallback?.let { callback -> runCatching { getSystemService(ConnectivityManager::class.java).unregisterNetworkCallback(callback) } }
        wifiCallback = null
        remoteCameras.forEach { it.stop() }; remoteCameras = emptyList()
        childMode = false; networkMode = false; initializing = false; loadFailed = false; runGeneration++
        lastPulse = null
        previousAlarmKey = ""
        previousPriority = AlarmPriority.NONE
        batteryKeys.clear()
        diagnosticKeys.clear()
        notificationKey = ""
        testUntil = 0
        lastOutput = null
    }

    private fun end(message: String) {
        val finalState = LabRuntime.state
        if (running) record(SystemClock.elapsedRealtime(),message)
        val finalLog = events.snapshot()
        cleanup()
        LabRuntime.publish(finalState.copy(running = false, initializing = false, cameras = emptyList(), testAlarmActive = false,
            message = message, log = finalLog, droppedEvents = events.dropped))
        stopSelf()
    }

    override fun onDestroy() {
        val wasRunning = running
        if (wasRunning) record(SystemClock.elapsedRealtime(),"Testdienst beendet")
        val finalState = LabRuntime.state
        cleanup()
        if (wasRunning) {
            LabRuntime.publish(finalState.copy(running = false, initializing = false, cameras = emptyList(), testAlarmActive = false,
                message = "Testdienst beendet. Keine Kameraüberwachung.",
                log = events.snapshot(),
                droppedEvents = events.dropped,
            ))
        }
        super.onDestroy()
    }
}
