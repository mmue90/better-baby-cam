package io.github.mmue90.betterbabycam.prototype
import io.github.mmue90.betterbabycam.prototype.core.media.MediaJournal

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.app.Dialog
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.os.BatteryManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.view.WindowInsets
import android.widget.Button
import android.widget.EditText
import android.text.InputType
import io.github.mmue90.betterbabycam.prototype.core.security.IdentityStore
import io.github.mmue90.betterbabycam.prototype.core.security.identityReadDescription
import io.github.mmue90.betterbabycam.prototype.core.network.LocalAddress
import io.github.mmue90.betterbabycam.prototype.core.storage.ServerAddressStore
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import android.view.View
import io.github.mmue90.betterbabycam.prototype.core.media.WebRtcReceiverProbe
import io.github.mmue90.betterbabycam.prototype.core.media.LabVideoPreview
import io.github.mmue90.betterbabycam.prototype.core.media.MediaLabProfile
import android.graphics.drawable.GradientDrawable
import io.github.mmue90.betterbabycam.prototype.ui.StatusTone
import io.github.mmue90.betterbabycam.prototype.ui.statusTone
import io.github.mmue90.betterbabycam.prototype.core.monitoring.EventKind
import io.github.mmue90.betterbabycam.prototype.core.monitoring.LabHistoryEntry
import io.github.mmue90.betterbabycam.prototype.core.network.DiscoveryManager
import io.github.mmue90.betterbabycam.prototype.core.monitoring.AlarmCategory
import io.github.mmue90.betterbabycam.prototype.core.monitoring.AlarmSettings
import io.github.mmue90.betterbabycam.prototype.core.monitoring.DiagnosticExport
import io.github.mmue90.betterbabycam.prototype.core.monitoring.AlarmChannels
import io.github.mmue90.betterbabycam.prototype.core.monitoring.LabRuntime
import io.github.mmue90.betterbabycam.prototype.core.monitoring.LabState
import io.github.mmue90.betterbabycam.prototype.core.monitoring.MonitoringService
import io.github.mmue90.betterbabycam.prototype.core.monitoring.TimingState
import io.github.mmue90.betterbabycam.prototype.core.testing.SimulationMode
import kotlin.math.roundToInt
import java.util.Locale

class MainActivity : Activity() {
    private val handler = Handler(Looper.getMainLooper())
    private lateinit var content: LinearLayout
    private lateinit var summary: TextView
    private lateinit var preflight: TextView
    private lateinit var phoneBattery: TextView
    private lateinit var timing: TextView
    private lateinit var history: TextView
    private lateinit var start: Button
    private lateinit var startChild: Button
    private lateinit var startNetwork: Button
    private lateinit var identityButton: Button
    private lateinit var identityStatus: TextView
    private var identityCheckGeneration = 0L
    private var setupLoading = false
    private var discovery: DiscoveryManager? = null
    private var networkDialog: AlertDialog? = null
    private var exportSnapshot: String? = null
    private lateinit var alarmSettingsButton: Button
    private var lifecycleActive = false
    private var previewForeground = false
    private val cameraTitles = mutableListOf<TextView>()
    private lateinit var stop: Button
    private lateinit var test: Button
    private val cameraStatus = mutableListOf<TextView>()
    private val cameraCards = mutableListOf<LinearLayout>()
    private val cameraRows = mutableListOf<LinearLayout>()
    private val pages = mutableListOf<ScrollView>()
    private val navButtons = mutableListOf<Button>()
    private lateinit var eventList: LinearLayout
    private lateinit var gridButton: Button
    private lateinit var webRtcStatus: TextView
    private lateinit var webRtcButton: Button
    private lateinit var iceDiagButton: Button
    private lateinit var mediaLabButton: Button
    private lateinit var liveLabButton: Button
    private lateinit var realLabButton: Button
    private lateinit var mediaReportExportButton: Button
    private lateinit var mediaReportCopyButton: Button
    private val playback = io.github.mmue90.betterbabycam.prototype.core.media.EventPlayback()
    private lateinit var playbackButton: Button
    private var livePreview: LabVideoPreview? = null
    private var livePreviewDialog: Dialog? = null
    private var livePreviewStop: Button? = null
    private var livePreviewCopy: Button? = null
    private var livePreviewExport: Button? = null
    private lateinit var mediaCancelButton: Button
    private val cameraDetails = MutableList(4) { "Nicht verfügbar" }
    private var page = 0
    private var gridMode = false
    private var kindFilter: EventKind? = null
    private var cameraFilter: Int? = null
    private var renderedEvents: List<LabHistoryEntry>? = null
    private var eventPageSize = 100
    private lateinit var connectionSettingsButton: Button
    private var detailCamera: Int? = null
    private var detailStatus: TextView? = null
    private var detailDialog: AlertDialog? = null
    private var alarmOverviewDialog: AlertDialog? = null
    private var detailControls: LinearLayout? = null
    private var detailControlMode: Boolean? = null
    private val uiPreferences by lazy { getSharedPreferences("app-ui-v1",MODE_PRIVATE) }
    private val refresh = object : Runnable {
        override fun run() {
            render()
            handler.postDelayed(this, 500)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        MediaJournal.open(this)
        AlarmChannels.create(this)
        gridMode = uiPreferences.getBoolean("grid",false)
        buildUi()
        showPage(savedInstanceState?.getInt("page",0)?.coerceIn(0,2) ?: 0)
        handleIntent(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleIntent(intent)
    }

    private fun handleIntent(intent: Intent) {
        if (intent.action == MonitoringService.CONFIRM_STOP) {
            intent.action = null
            confirmStop()
        } else if (intent.action == MonitoringService.SHOW_EVENTS) {
            intent.action = null
            showPage(1)
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        outState.putInt("page",page)
        super.onSaveInstanceState(outState)
    }

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density).roundToInt()

    @Suppress("DEPRECATION")
    private fun buildUi() {
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Color.rgb(17,24,39)) }
        val header = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setPadding(dp(16),dp(10),dp(16),dp(6))
        }
        root.addView(header)
        content = header
        label("Better Baby Cam · LABOR",22f)
        label("Laborbetrieb – nicht zur Überwachung eines Kindes",13f).setTextColor(0xFFEAB308.toInt())
        summary = label("",16f).apply {
            maxLines = 4
            setOnClickListener { showAlarmOverview() }
            isClickable = true
        }
        label("Alarmdetails · Status antippen",12f).setTextColor(0xFF94A3B8.toInt())
        phoneBattery = label("",13f)
        val frame = android.widget.FrameLayout(this)
        root.addView(frame,LinearLayout.LayoutParams(-1,0,1f))
        fun newPage() {
            val scroll = ScrollView(this).apply { isFillViewport = true }
            content = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                setPadding(dp(16),dp(8),dp(16),dp(16))
            }
            scroll.addView(content); pages.add(scroll); frame.addView(scroll)
        }
        newPage()
        label("Überwachung",24f)
        start = button("Interne Simulation starten") { startMonitoring() }
        startChild = button("Kinderclient verbinden · Dauerbetrieb") { networkSetup(child = true) }
        playbackButton = button("I4.5 · Ereignisvorschau aktivieren") {
            if (playback.enabled) {
                playback.disable()
                render()
            } else {
                val id = LabRuntime.state.cameras.singleOrNull()?.childServer ?: return@button
                AlertDialog.Builder(this).setTitle("Ereignisvorschau · beaufsichtigtes Labor ohne Kind")
                    .setMessage("Bei Ereignissen Kamera und Mikrofon automatisch wiedergeben? I4.6 hält ICE/DTLS bereits in Ruhe verbunden und benötigt den Pi-Modus standby. Nur im Vordergrund mit einem ausdrücklich freigegebenen Pi. Bis zum Verlassen der App oder Abschalten. Keine Aufzeichnung.")
                    .setPositiveButton("I4.5") { _,_ -> playback.arm(id); render() }
                    .setNeutralButton("I4.6 · Bereitschaft") { _,_ -> playback.arm(id,true); render() }
                    .setNegativeButton("Abbrechen",null).show()
            }
        }
        startNetwork = button("WSS-Labortest / Geräte suchen") { networkSetup() }
        stop = button("Testüberwachung stoppen") { confirmStop() }
        gridButton = button("") {
            gridMode = !gridMode
            uiPreferences.edit().putBoolean("grid",gridMode).apply()
            updateCameraLayout()
        }
        for (rowIndex in 0..1) {
            val row = LinearLayout(this)
            content.addView(row,LinearLayout.LayoutParams(-1,-2))
            cameraRows.add(row)
            for (column in 0..1) {
                val id = rowIndex*2+column+1
                val card = LinearLayout(this).apply {
                    orientation = LinearLayout.VERTICAL
                    setPadding(dp(10),dp(8),dp(10),dp(8))
                    background = GradientDrawable().apply { setColor(0xFF202C3D.toInt()); cornerRadius = dp(12).toFloat() }
                    isClickable = true
                    setOnClickListener { showCamera(id) }
                }
                row.addView(card); cameraCards.add(card)
                val old = content; content = card
                cameraTitles.add(label("Testkamera $id",18f))
                label("Kein Livebild · Labor",13f).setTextColor(0xFF94A3B8.toInt())
                cameraStatus.add(label("",14f))
                button("Details") { showCamera(id) }
                content = old
            }
        }
        updateCameraLayout()
        newPage()
        label("Ereignisse",24f)
        label("Simulierte Ereignisse des letzten Testlaufs · flüchtig, max. 512 Einträge",14f)
        button("Ereignisart filtern") {
            val kinds = listOf(null)+EventKind.entries
            AlertDialog.Builder(this).setTitle("Ereignisart")
                .setItems(kinds.map { it?.label ?: "Alle" }.toTypedArray()) { _,i ->
                    kindFilter = kinds[i]; eventPageSize = 100; renderedEvents = null; renderEvents()
                }.show()
        }
        button("Kinderclient filtern") {
            AlertDialog.Builder(this).setTitle("Kinderclient")
                .setItems(arrayOf("Alle","Kamera 1","Kamera 2","Kamera 3","Kamera 4")) { _,i ->
                    cameraFilter = i.takeIf { it != 0 }; eventPageSize = 100; renderedEvents = null; renderEvents()
                }.show()
        }
        eventList = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        content.addView(eventList)
        newPage()
        label("Einstellungen",24f)
        label("Kinderclient hinzufügen / koppeln",18f)
        identityButton = button("Labor-Zertifikate verwalten") { startActivity(Intent(this,IdentityActivity::class.java)) }
        identityStatus = label("Laboridentität wird geprüft …",14f)
        label("Produktkopplung, BLE und Fernkonfiguration noch nicht verfügbar.",13f)
        button("Einrichtungsassistent") { showSetup() }
        label("Audio und Alarmierung",18f)
        alarmSettingsButton = button("Alarmierung einstellen") { chooseAlarmCategory() }
        test = button("Testalarm (3 s)") { command(MonitoringService.TEST_ALARM) }
        preflight = label("",14f)
        button("Benachrichtigungseinstellungen") {
            startActivity(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE,packageName))
        }
        label("Benachrichtigungen",18f)
        button("Ereignisbenachrichtigungen") {
            startActivity(Intent(Settings.ACTION_CHANNEL_NOTIFICATION_SETTINGS)
                .putExtra(Settings.EXTRA_APP_PACKAGE,packageName)
                .putExtra(Settings.EXTRA_CHANNEL_ID,AlarmChannels.EVENT))
        }
        label("Testereignisse als Text; keine Kamerabilder auf dem Sperrbildschirm.",13f)
        label("Verbindung und Server",18f)
        connectionSettingsButton = button("WSS-Server / Adressen") { networkSetup() }
        label("Hintergrundbetrieb und Energie",18f)
        button("Android-App-Einstellungen") {
            startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,android.net.Uri.parse("package:$packageName")))
        }
        label("Datenschutz und Speicherung",18f)
        label("Keine Medienaufzeichnung. Keine Sperrbildschirmvorschau. Ereignisse nur im RAM.",14f)
        label("Diagnose / App-Informationen",18f)
        label("Build: ${BuildConfig.LAB_BUILD_REVISION.take(12)}",13f)
        webRtcButton = button("WebRTC-Empfängerprüfung (Labor)") { runWebRtcProbe() }
        iceDiagButton = button("ICE-Netzwerkdiagnose (lokal)") {
            if(!LabRuntime.state.running && !setupLoading && !WebRtcReceiverProbe.running) {
                WebRtcReceiverProbe.startIceDiagnostics(applicationContext)
                render()
            }
        }
        mediaLabButton = button("A3b – synthetischer Medienempfang (15 s)") { startMediaLab() }
        liveLabButton = button("A3c – synthetisches Livebild (15 s)") { startMediaLab(true) }
        realLabButton = button("D10c – echte Kamera und Mikrofon (Laufzeit wählen)") {
            val profiles = MediaLabProfile.entries
            AlertDialog.Builder(this).setTitle("D10c-Testprofil")
                .setItems((profiles.map { it.label } + "60 s · AV2 B · Audiopuffer 12 Pakete").toTypedArray()) { _,i ->
                    val reduced = i == profiles.size
                    val selected = if (reduced) profiles.single { it.seconds.toLong() == 60L } else profiles[i]
                    startMediaLab(true,true,selected,reduced)
                }.setNegativeButton("Abbrechen",null).show()
        }
        mediaCancelButton = button("Medien-/ICE-Labortest abbrechen") { WebRtcReceiverProbe.cancelMedia() }
        webRtcStatus = label("",14f)
        mediaReportCopyButton = button("Letztes Medienprotokoll kopieren") { copyMediaReport() }
        button("Letztes Medienprotokoll als Datei exportieren") {
            mediaReportText()?.let { exportSnapshot = it; exportMediaReport(false) }
                ?: Toast.makeText(this,"Noch kein Medienbericht.",Toast.LENGTH_SHORT).show()
        }
        mediaReportExportButton = button("Gesamtes Medienprotokoll exportieren") { exportMediaReport() }
        button("Medienverlauf löschen") {
            AlertDialog.Builder(this).setMessage("Alle internen Medienprotokolle löschen?")
                .setNegativeButton("Abbrechen",null)
                .setPositiveButton("Löschen") { _,_ -> MediaJournal.clear() }.show()
        }
        timing = label("",15f)
        history = label("",13f)
        button("Diagnoseprotokoll exportieren") { exportLog() }
        val nav = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        root.addView(nav,LinearLayout.LayoutParams(-1,-2))
        listOf("Überwachung","Ereignisse","Einstellungen").forEachIndexed { index,name ->
            navButtons.add(Button(this).apply {
                text = name; isAllCaps = false
                setOnClickListener { showPage(index) }
                nav.addView(this,LinearLayout.LayoutParams(0,-2,1f))
            })
        }
        root.setOnApplyWindowInsetsListener { view,insets ->
            if (Build.VERSION.SDK_INT >= 30) {
                val bars = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
                view.setPadding(bars.left,bars.top,bars.right,bars.bottom)
            } else view.setPadding(insets.systemWindowInsetLeft,insets.systemWindowInsetTop,
                insets.systemWindowInsetRight,insets.systemWindowInsetBottom)
            insets
        }
        setContentView(root); root.requestApplyInsets()
        showPage(0)
        render()
    }

    private fun showPage(index: Int) {
        if(index != 2) {
            WebRtcReceiverProbe.cancelMedia(WebRtcReceiverProbe.StopReason.PAGE)
            livePreviewDialog?.dismiss()
        }
        page = index
        pages.forEachIndexed { i,v -> v.visibility = if(i == page) View.VISIBLE else View.GONE }
        navButtons.forEachIndexed { i,b ->
            b.isSelected = i == page
            b.setTextColor(if(i == page) 0xFF93C5FD.toInt() else Color.WHITE)
            b.contentDescription = if(i == page) "${b.text}, ausgewählt" else b.text
        }
        if (page == 1) renderEvents()
    }

    private fun updateCameraLayout() {
        gridButton.text = if(gridMode) "Ansicht: Raster · zur Liste wechseln" else "Ansicht: Liste · zum Raster wechseln"
        cameraRows.forEach { it.orientation = if(gridMode) LinearLayout.HORIZONTAL else LinearLayout.VERTICAL }
        cameraCards.forEach {
            it.layoutParams = LinearLayout.LayoutParams(if(gridMode) 0 else -1,-2,if(gridMode) 1f else 0f)
                .apply { setMargins(dp(3),dp(4),dp(3),dp(4)) }
        }
    }

    private fun showSetup() {
        if (LabRuntime.state.running) { Toast.makeText(this,"Bitte Testüberwachung zuerst stoppen.",Toast.LENGTH_SHORT).show(); return }
        AlertDialog.Builder(this).setTitle("Einrichtung · Labor")
            .setMessage("Für interne Simulation sind keine Zertifikate nötig. Für WSS zuerst eine Laboridentität importieren, danach im WLAN suchen. Produktkopplung ist noch nicht verfügbar.")
            .setPositiveButton("Laboridentität importieren") { _,_ ->
                uiPreferences.edit().putBoolean("setup_seen",true).apply()
                showPage(2); startActivity(Intent(this,IdentityActivity::class.java))
            }
            .setNeutralButton("Interne Simulation") { _,_ ->
                uiPreferences.edit().putBoolean("setup_seen",true).apply(); showPage(0); startMonitoring()
            }
            .setNegativeButton("Später") { _,_ -> uiPreferences.edit().putBoolean("setup_seen",true).apply() }
            .show()
    }

    private fun renderEvents() {
        val items = LabRuntime.state.eventHistory
        if (renderedEvents === items) return
        renderedEvents = items
        eventList.removeAllViews()
        eventList.addView(TextView(this).apply {
            text = "Filter: ${kindFilter?.label ?: "Alle Arten"} · ${cameraFilter?.let { "Kamera $it" } ?: "Alle Kameras"}"
        })
        val filtered = items.asReversed().filter { (kindFilter == null || it.kind == kindFilter) && (cameraFilter == null || it.cameraId == cameraFilter) }
        if (filtered.isEmpty()) eventList.addView(TextView(this).apply { text = "Keine passenden Ereignisse." })
        filtered.take(eventPageSize).forEach { entry ->
            eventList.addView(Button(this).apply {
                isAllCaps = false
                text = "${seconds(entry.elapsedMs)} · Kamera ${entry.cameraId} · ${entry.kind.label}"
                setOnClickListener {
                    AlertDialog.Builder(this@MainActivity).setTitle(entry.kind.label)
                        .setMessage("Kamera ${entry.cameraId} · ${seconds(entry.elapsedMs)} seit Teststart\n${entry.detail}\nNur simuliert; keine Aufzeichnung.")
                        .setPositiveButton("Schließen",null).show()
                }
            })
        }
        if (filtered.size > eventPageSize) eventList.addView(Button(this).apply {
            isAllCaps = false
            text = "Weitere Ereignisse (${filtered.size-eventPageSize})"
            setOnClickListener { eventPageSize = (eventPageSize+100).coerceAtMost(512); renderedEvents = null; renderEvents() }
        })
    }

    private fun alarmOverviewMessage(): String {
        val state = LabRuntime.state
        val lines = state.cameras.mapNotNull { camera ->
            val warning = listOfNotNull(
                camera.heartbeat.reason.takeIf { camera.heartbeat.state in listOf(LabState.WARNING,LabState.ALARM) },
                camera.battery?.warning).joinToString(" · ")
            warning.takeIf { it.isNotBlank() }?.let { "Kamera ${camera.id}: $it" }
        }
        val issues = listOfNotNull(state.message,state.outputIssue,AlarmChannels.blockingIssue(this),
            AlarmChannels.dndWarning(this),AlarmChannels.vibrationWarning(this))
        return (issues+lines).distinct().joinToString("\n\n")
    }

    private fun showAlarmOverview() {
        alarmOverviewDialog = AlertDialog.Builder(this).setTitle("Alarme · Labor")
            .setMessage(alarmOverviewMessage()).setPositiveButton("Schließen",null)
            .create().also { dialog -> dialog.setOnDismissListener { alarmOverviewDialog = null }; dialog.show() }
    }

    private fun showCamera(id: Int) {
        detailCamera = id
        val panel = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(16),dp(8),dp(16),dp(8)) }
        detailStatus = TextView(this).apply { textSize = 16f; panel.addView(this) }
        panel.addView(TextView(this).apply { text = "Kein Livebild verfügbar. WebRTC noch im Laboraufbau."; setPadding(0,dp(8),0,dp(8)) })
        panel.addView(Button(this).apply {
            text = "Kinderclient-Einstellungen"; isAllCaps = false
            setOnClickListener {
                AlertDialog.Builder(this@MainActivity).setTitle("Kinderclient $id")
                    .setMessage("Fernkonfiguration (R22) noch nicht verfügbar. Keine Einstellungen wurden an den Kinderclient übertragen.")
                    .setPositiveButton("Schließen",null).show()
            }
        })
        detailControls = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; panel.addView(this) }
        detailControlMode = null
        detailDialog = AlertDialog.Builder(this).setTitle("Kinderclient $id · Labor")
            .setView(ScrollView(this).apply { addView(panel) }).setPositiveButton("Schließen",null)
            .create().also { d -> d.setOnDismissListener { detailCamera = null; detailStatus = null; detailControls = null; detailDialog = null }; d.show() }
        updateDetail()
    }

    private fun updateDetail() {
        val id = detailCamera ?: return
        detailStatus?.text = cameraDetails.getOrNull(id-1) ?: "Nicht verfügbar"
        val state = LabRuntime.state
        val allow = state.running && !state.networkMode && state.cameras.any { it.id == id }
        if (allow == detailControlMode) return
        detailControlMode = allow
        val panel = detailControls ?: return
        panel.removeAllViews()
        if (!allow) return
        fun control(name: String, action: () -> Unit) {
            panel.addView(Button(this).apply { text = name; isAllCaps = false; setOnClickListener { action() } })
        }
        control("Verbindung trennen") { mode(id,SimulationMode.LINK_LOSS) }
        control("ACK unterdrücken") { mode(id,SimulationMode.ACK_LOSS) }
        control("Sensorfehler auslösen") { mode(id,SimulationMode.SENSOR_FAULT) }
        control("Verzögerten Ausfall planen") { chooseDelay(id) }
        control("Kamera wiederverbinden") { mode(id,SimulationMode.NORMAL) }
    }

    private fun label(value: String, size: Float): TextView = TextView(this).apply {
        text = value
        textSize = size
        setPadding(0, dp(5), 0, dp(5))
        content.addView(this)
    }

    private fun button(value: String, action: () -> Unit): Button = Button(this).apply {
        text = value
        isAllCaps = false
        setOnClickListener { action() }
        content.addView(this)
    }

    private fun startLivePreview(serverId: String,address: String,realMedia: Boolean = false,
                                 profile: MediaLabProfile = MediaLabProfile.QUICK, reduced: Boolean = false,
                                 eventSession: String? = null) {
        if(!lifecycleActive || !previewForeground || WebRtcReceiverProbe.running) return
        if(eventSession == null && (page != 2 || LabRuntime.state.running)) return
        val preview = LabVideoPreview(this,realMedia,profile)
        val dialog = object : Dialog(this,android.R.style.Theme_Material_NoActionBar) {
            override fun onWindowFocusChanged(hasFocus: Boolean) {
                super.onWindowFocusChanged(hasFocus)
                WebRtcReceiverProbe.noteMediaLifecycle(if(hasFocus) "dialog_focus_gained" else "dialog_focus_lost")
            }
        }
        dialog.setCancelable(false)
        val panel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(TextView(this@MainActivity).apply {
                text = if(eventSession != null && playback.standby) "I4.6 · Ereignisbereitschaft" else if(eventSession != null) "I4.5 · Ereignis · Kamera und Mikrofon" else if(reduced) "D10c · AV2 B · 60 s" else if(realMedia) "D10c · ${profile.label}" else "A3c · synthetisches Livebild"
                textSize = 20f
                setPadding(dp(12),dp(8),dp(12),dp(8))
            },LinearLayout.LayoutParams(-1,-2))
            addView(preview.view,LinearLayout.LayoutParams(-1,0,1f))
        }
        val controls = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        fun dialogButton(label: String, action: () -> Unit) = Button(this).apply {
            text = label
            isAllCaps = false
            setOnClickListener { action() }
        }
        val stopButton = dialogButton("Abbrechen") {
            if(eventSession != null) playback.disable()
            if(preview.completed) dialog.dismiss()
            else {
                livePreviewStop?.isEnabled = false
                livePreviewStop?.text = "Wird beendet …"
                if(eventSession != null) WebRtcReceiverProbe.cancelMedia()
                else WebRtcReceiverProbe.requestUserMediaCancellation()
            }
        }
        val copyButton = dialogButton("Kopieren") { copyMediaReport() }.apply { isEnabled = false }
        val exportButton = dialogButton("Exportieren") {
            if(preview.completed) {
                dialog.dismiss()
                if(eventSession != null) exportMediaReport()
                else mediaReportText()?.let { exportSnapshot = it; exportMediaReport(false) }
            }
        }.apply { isEnabled = false }
        listOf(stopButton,copyButton,exportButton).forEach {
            controls.addView(it,LinearLayout.LayoutParams(0,-2,1f))
        }
        panel.addView(controls,LinearLayout.LayoutParams(-1,-2))
        @Suppress("DEPRECATION")
        fun applyInsets() {
            panel.setOnApplyWindowInsetsListener { view,insets ->
                if(Build.VERSION.SDK_INT >= 30) {
                    val bars = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
                    view.setPadding(bars.left,bars.top,bars.right,bars.bottom)
                } else view.setPadding(insets.systemWindowInsetLeft,insets.systemWindowInsetTop,
                    insets.systemWindowInsetRight,insets.systemWindowInsetBottom)
                insets
            }
        }
        applyInsets()
        dialog.setContentView(panel)
        dialog.setOnDismissListener {
            WebRtcReceiverProbe.noteMediaLifecycle("dialog_dismiss")
            if(livePreview === preview) {
                if(eventSession != null) playback.finish(android.os.SystemClock.elapsedRealtime())
                if(!preview.completed) {
                    preview.closeGate()
                    WebRtcReceiverProbe.cancelMedia(WebRtcReceiverProbe.StopReason.DIALOG)
                }
                livePreview = null
                livePreviewDialog = null
                livePreviewStop = null
                livePreviewCopy = null
                livePreviewExport = null
            }
        }
        livePreview = preview
        livePreviewDialog = dialog
        livePreviewStop = stopButton
        livePreviewCopy = copyButton
        livePreviewExport = exportButton
        // Live-Kamera bleibt geschützt. Erst nach bestätigter Freigabe der
        // Renderfläche wird ausschließlich die Ergebnisansicht screenshotfähig.
        if(realMedia) dialog.window?.addFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE)
        dialog.window?.addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        dialog.show()
        dialog.window?.setLayout(-1,-1)
        panel.requestApplyInsets()
        if(!WebRtcReceiverProbe.startMedia(applicationContext,serverId,address,preview,realMedia,profile,reduced,eventSession)) {
            dialog.dismiss()
        }
    }

    private fun startMediaLab(showPreview: Boolean = false,realMedia: Boolean = false,
                              profile: MediaLabProfile = MediaLabProfile.QUICK, reduced: Boolean = false) {
        if(LabRuntime.state.running || setupLoading || WebRtcReceiverProbe.running) return
        setupLoading = true; render()
        Thread({
            val result = runCatching {
                val manifest = IdentityStore(applicationContext).requireStored().manifest
                manifest to ServerAddressStore(applicationContext).load(manifest)
            }
            runOnUiThread {
                setupLoading = false
                if(isDestroyed || isFinishing || !lifecycleActive || page != 2 || LabRuntime.state.running) return@runOnUiThread
                render()
                val (manifest,addresses) = result.getOrElse {
                    Toast.makeText(this,identityReadDescription(it),Toast.LENGTH_LONG).show()
                    return@runOnUiThread
                }
                val peers = manifest.peers.filter { it.id in addresses }
                if(peers.isEmpty()) { Toast.makeText(this,"Serveradresse zuerst speichern.",Toast.LENGTH_LONG).show(); return@runOnUiThread }
                AlertDialog.Builder(this).setTitle(if(realMedia) "D10c · reale Medien im Labor" else if(showPreview) "A3c · direktes lokales WLAN" else "A3b · direktes lokales WLAN")
                    .setMessage(if(realMedia) "Echte Kamera- und Mikrofondaten werden ausschließlich im beaufsichtigten Labor ohne Kind übertragen. Pi und Smartphone direkt im WLAN, VPN aus. Nur den ausdrücklich gestarteten D10c-Sender mit --seconds ${profile.seconds} verwenden. Keine Produktüberwachung." else "Normales Heim-WLAN mit Internet ist geeignet. Pi und Smartphone müssen direkt erreichbar sein. VPN ausschalten; Mobilfunk darf bei WLAN als Standardnetz aktiv bleiben. Nur synthetischen D10a-Sender starten, keinen gewöhnlichen WSS-Server am selben Port. Keine echte Überwachung.")
                    .setNegativeButton("Abbrechen",null)
                    .setPositiveButton("Server wählen") { _,_ ->
                        AlertDialog.Builder(this).setTitle("Provisionierten Medien-Sender wählen")
                            .setItems(peers.map { "${addresses[it.id]}:${it.port}" }.toTypedArray()) { _,i ->
                                if(lifecycleActive && page == 2 && !LabRuntime.state.running && !setupLoading) {
                                    if(showPreview) startLivePreview(peers[i].id,addresses.getValue(peers[i].id),realMedia,profile,reduced)
                                    else WebRtcReceiverProbe.startMedia(applicationContext,peers[i].id,addresses.getValue(peers[i].id))
                                    render()
                                }
                            }.setNegativeButton("Abbrechen",null).show()
                    }.show()
            }
        },"babycam-media-setup").apply { isDaemon = true; start() }
    }

    private fun runWebRtcProbe() {
        if (LabRuntime.state.running || setupLoading) return
        WebRtcReceiverProbe.start(applicationContext)
        render()
    }

    private fun startMonitoring(ids: ArrayList<String>? = null, ips: ArrayList<String>? = null, child: Boolean = false) {
        if (WebRtcReceiverProbe.running) { Toast.makeText(this,"WebRTC-Prüfung zuerst beenden lassen.",Toast.LENGTH_SHORT).show(); return }
        if (Build.VERSION.SDK_INT >= 33 &&
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)
            return
        }
        val issue = AlarmChannels.blockingIssue(this)
        if (issue != null) {
            Toast.makeText(this, issue, Toast.LENGTH_LONG).show()
            return
        }
        try {
            val intent = Intent(this, MonitoringService::class.java).setAction(
                if (ids == null) MonitoringService.START else MonitoringService.START_NETWORK)
            if (ids != null) {
                intent.putExtra(MonitoringService.CHILD_MODE,child)
                intent.putStringArrayListExtra(MonitoringService.PEER_IDS,ids)
                intent.putStringArrayListExtra(MonitoringService.PEER_ADDRESSES,ips)
            }
            startForegroundService(intent)
        } catch (error: Exception) {
            Toast.makeText(this, "Start fehlgeschlagen: ${error.javaClass.simpleName}", Toast.LENGTH_LONG).show()
        }
    }

    private fun networkSetup(child: Boolean = false) {
        if (setupLoading || LabRuntime.state.running || WebRtcReceiverProbe.running) return
        setupLoading = true; render()
        Thread({
            val result = runCatching {
                val manifest = IdentityStore(applicationContext).requireStored().manifest
                manifest to ServerAddressStore(applicationContext).load(manifest)
            }
            runOnUiThread {
                setupLoading = false
                if (isFinishing || isDestroyed || !lifecycleActive || LabRuntime.state.running) return@runOnUiThread
                render()
                val (manifest,savedAddresses) = result.getOrElse {
                    Toast.makeText(this,identityReadDescription(it),Toast.LENGTH_LONG).show()
                    return@runOnUiThread
                }
                val panel = LinearLayout(this).apply {
                    orientation = LinearLayout.VERTICAL; setPadding(dp(20),dp(8),dp(20),dp(8))
                }
                panel.addView(TextView(this).apply {
                    text = "Verbinde das Smartphone mit dem vorgesehenen WLAN. Für I4.2 die Pi-Adresse manuell eintragen. Nur numerische lokale IPv4-Adressen. Adressen werden beim Starten oder Speichern lokal gemerkt. Leere Felder werden nicht überwacht und beim Speichern entfernt; Ports stammen aus peers.json."
                })
                val scanStatus = TextView(this).apply { text = "mDNS: noch nicht gesucht. Fundstellen sind keine Authentifizierung."; panel.addView(this) }
                val entries = manifest.peers.mapIndexed { index, peer ->
                    panel.addView(TextView(this).apply { text = "Server ${index+1}: ${peer.id}\nPort ${peer.port}" })
                    EditText(this).apply {
                        hint = "z. B. 192.168.1.50"
                        inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
                        isSingleLine = true
                        filters = arrayOf(android.text.InputFilter.LengthFilter(15))
                        setText(savedAddresses[peer.id].orEmpty())
                        panel.addView(this)
                    }
                }
                val scanner = DiscoveryManager(this,manifest)
                discovery = scanner
                val scanButton = Button(this).apply { text = "Im WLAN suchen (10 s)"; isAllCaps = false; panel.addView(this) }
                val useButton = Button(this).apply { text = "Gefundene Adressen übernehmen"; isAllCaps = false; isEnabled = false; panel.addView(this) }
                var hints = emptyMap<String,String>()
                scanButton.setOnClickListener {
                    hints = emptyMap(); useButton.isEnabled = false; scanButton.isEnabled = false
                    scanStatus.text = "Suche läuft …"
                    scanner.scan { result,message ->
                        if (!lifecycleActive || networkDialog?.isShowing != true) return@scan
                        hints = result
                        scanStatus.text = message + result.entries.joinToString("") { (id,address) ->
                            "\nServer ${manifest.peers.indexOfFirst { it.id == id }+1}: $address"
                        }
                        scanButton.isEnabled = true; useButton.isEnabled = result.isNotEmpty()
                    }
                }
                useButton.setOnClickListener {
                    if (!scanner.canUse(hints)) {
                        hints = emptyMap(); useButton.isEnabled = false
                        scanStatus.text = "WLAN-Route geändert – bitte erneut suchen."
                        return@setOnClickListener
                    }
                    for ((index,field) in entries.withIndex()) hints[manifest.peers[index].id]?.let { field.setText(it) }
                    hints = emptyMap(); useButton.isEnabled = false
                    scanStatus.append("\nAdresshinweise übernommen. Erst Starten prüft mTLS.")
                }
                val dialog = AlertDialog.Builder(this).setTitle(if (child) "Kinderclient · nur Status über WLAN" else "WSS-Labortest konfigurieren")
                    .setView(ScrollView(this).apply { addView(panel) })
                    .setNegativeButton("Abbrechen",null).setNeutralButton("Speichern",null)
                    .setPositiveButton("Starten",null).create()
                networkDialog = dialog
                dialog.setOnDismissListener { scanner.cancel(); discovery = null; networkDialog = null }
                dialog.setOnShowListener {
                    fun saveSelection(startTest: Boolean) {
                        if (setupLoading || LabRuntime.state.running) return
                        val addresses = linkedMapOf<String,String>()
                        for ((index, field) in entries.withIndex()) {
                            val value = field.text.toString().trim()
                            if (value.isEmpty()) continue
                            if (runCatching { LocalAddress.parse(value) }.isFailure) {
                                field.error = "Ungültige lokale IPv4-Adresse"; return
                            }
                            addresses[manifest.peers[index].id] = value
                        }
                        if (startTest && addresses.isEmpty()) {
                            Toast.makeText(this,"Mindestens einen Server auswählen.",Toast.LENGTH_SHORT).show()
                            return
                        }
                        scanner.cancel(); scanButton.isEnabled = false; useButton.isEnabled = false
                        setupLoading = true; render()
                        dialog.setCancelable(false)
                        val buttons = listOf(AlertDialog.BUTTON_POSITIVE,AlertDialog.BUTTON_NEGATIVE,AlertDialog.BUTTON_NEUTRAL)
                        buttons.forEach { dialog.getButton(it).isEnabled = false }
                        entries.forEach { it.isEnabled = false }
                        Thread({
                            val saved = runCatching {
                                val current = IdentityStore(applicationContext).load()?.manifest
                                check(current == manifest)
                                ServerAddressStore(applicationContext).save(manifest,addresses)
                            }
                            runOnUiThread {
                                setupLoading = false
                                if (isFinishing || isDestroyed) return@runOnUiThread
                                render()
                                if (saved.isFailure) {
                                    Toast.makeText(this,"Adressen konnten nicht gespeichert werden. Bitte erneut versuchen.",Toast.LENGTH_LONG).show()
                                    dialog.setCancelable(true)
                                    buttons.forEach { dialog.getButton(it).isEnabled = true }
                                    entries.forEach { it.isEnabled = true }
                                    scanButton.isEnabled = true
                                    return@runOnUiThread
                                }
                                dialog.dismiss()
                                if (startTest && !LabRuntime.state.running && lifecycleActive) {
                                    startMonitoring(ArrayList(addresses.keys),ArrayList(addresses.values),child)
                                } else {
                                    Toast.makeText(this,"Serveradressen gespeichert.",Toast.LENGTH_SHORT).show()
                                }
                            }
                        },"babycam-address-save").apply { isDaemon = true; start() }
                    }
                    dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener { saveSelection(true) }
                    dialog.getButton(AlertDialog.BUTTON_NEUTRAL).setOnClickListener { saveSelection(false) }
                }
                dialog.show()
            }
        },"babycam-peer-load").apply { isDaemon = true; start() }
    }

    private fun command(action: String, id: Int = -1, mode: SimulationMode? = null, delay: Long = 15000L) {
        if (!LabRuntime.state.running) return
        try {
            startService(Intent(this, MonitoringService::class.java).setAction(action)
                .putExtra(MonitoringService.CAMERA_ID, id)
                .putExtra(MonitoringService.DELAY_MS,delay)
                .putExtra(MonitoringService.SIM_MODE, mode?.name))
        } catch (error: Exception) {
            Toast.makeText(this, "Testbefehl fehlgeschlagen: ${error.javaClass.simpleName}", Toast.LENGTH_LONG).show()
        }
    }

    private fun chooseDelay(id: Int) {
        val delays = longArrayOf(15000,60000,300000,1800000,28800000)
        AlertDialog.Builder(this).setTitle("Ausfall verzögern")
            .setItems(arrayOf("15 Sekunden","1 Minute","5 Minuten","30 Minuten","8 Stunden")) { _,index ->
                command(MonitoringService.SCHEDULE,id,delay = delays[index])
            }.setNegativeButton("Abbrechen",null).show()
    }

    private fun chooseAlarmCategory() {
        if (LabRuntime.state.running) return
        val settings = AlarmSettings(this)
        val categories = AlarmCategory.entries
        var selected = settings.category().ordinal
        AlertDialog.Builder(this).setTitle("Android-Ausgabekategorie")
            .setSingleChoiceItems(categories.map { it.label }.toTypedArray(),selected) { _,index -> selected = index }
            .setNegativeButton("Abbrechen",null)
            .setPositiveButton("Speichern") { _,_ -> settings.save(categories[selected]); render() }.show()
    }

    @Suppress("DEPRECATION")
    private fun mediaReportText(): String? {
        val report = WebRtcReceiverProbe.lastMediaReport ?: return null
        val version = packageManager.getPackageInfo(packageName,0).versionName.orEmpty()
        return "App: $version / ${BuildConfig.LAB_BUILD_REVISION}; Android SDK ${Build.VERSION.SDK_INT}\n$report"
    }

    private fun copyMediaReport() {
        val report = mediaReportText() ?: return
        val clipboard = getSystemService(ClipboardManager::class.java) ?: return
        clipboard.setPrimaryClip(ClipData.newPlainText("Babycam Medienprotokoll",report))
        Toast.makeText(this,"Medienprotokoll kopiert.",Toast.LENGTH_SHORT).show()
    }

    private fun exportMediaReport(history: Boolean = true) {
        startActivityForResult(Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE); type = "text/plain"
            putExtra(Intent.EXTRA_TITLE,"babycam-medien-${System.currentTimeMillis()}.txt")
        },if(history) 202 else 201)
    }

    private fun exportLog() {
        val state = LabRuntime.state
        if (state.log.isEmpty()) { Toast.makeText(this,"Noch kein Testprotokoll.",Toast.LENGTH_SHORT).show(); return }
        val version = packageManager.getPackageInfo(packageName,0).versionName.orEmpty()
        exportSnapshot = DiagnosticExport.format(state,"$version / ${BuildConfig.LAB_BUILD_REVISION}",Build.VERSION.SDK_INT,AlarmSettings(this).category())
        startActivityForResult(Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE); type = "text/plain"
            putExtra(Intent.EXTRA_TITLE,"babycam-labor.txt")
        },201)
    }

    @Deprecated("Dateiauswahl im Labor-Views-Prototyp")
    override fun onActivityResult(requestCode: Int,resultCode: Int,data: Intent?) {
        super.onActivityResult(requestCode,resultCode,data)
        if (requestCode != 201 && requestCode != 202) return
        val snapshot = exportSnapshot; exportSnapshot = null
        val uri = data?.data
        if (resultCode != RESULT_OK || uri == null || (requestCode == 201 && snapshot == null)) return
        Thread({
            val ok = runCatching {
                val stream = contentResolver.openOutputStream(uri,"wt") ?: error("Keine Datei.")
                stream.use {
                    if(requestCode == 202) MediaJournal.export(it)
                    else it.write(checkNotNull(snapshot).toByteArray())
                }
            }.isSuccess
            runOnUiThread { if (!isDestroyed) Toast.makeText(this,if(ok) "Protokoll exportiert." else "Export fehlgeschlagen.",Toast.LENGTH_LONG).show() }
        },"babycam-export").apply { isDaemon = true; start() }
    }

    private fun mode(id: Int, value: SimulationMode) = command(MonitoringService.MODE, id, value)

    private fun confirmStop() {
        if (!LabRuntime.state.running) return
        AlertDialog.Builder(this)
            .setTitle("Testüberwachung beenden?")
            .setMessage("Alle Laborsitzungen, Töne und der Hintergrunddienst werden gestoppt.")
            .setNegativeButton("Abbrechen", null)
            .setPositiveButton("Beenden") { _, _ -> command(MonitoringService.STOP) }
            .show()
    }

    private fun seconds(ms: Long): String = String.format(Locale.GERMANY, "%.1f s", ms / 1000.0)

    private fun render() {
        val state = LabRuntime.state
        val outputWarning = state.outputIssue ?: AlarmChannels.blockingIssue(this)
        summary.text = state.message + if(outputWarning != null) "\n▲ Alarmausgabe eingeschränkt – Details antippen" else ""
        val alarm = state.cameras.any { statusTone(it) == StatusTone.ERROR } ||
            state.schedulerState == TimingState.ALARM || state.message.startsWith("LABORALARM:")
        val warning = state.cameras.any { it.heartbeat.state == LabState.WARNING || it.battery?.warning != null } ||
            state.schedulerState == TimingState.WARNING
        summary.setTextColor(when {
            alarm -> 0xFFEF4444.toInt()
            warning || outputWarning != null -> 0xFFF97316.toInt()
            else -> Color.WHITE
        })
        preflight.text = listOfNotNull(AlarmChannels.blockingIssue(this),
            AlarmChannels.dndWarning(this), AlarmChannels.vibrationWarning(this), state.outputIssue).distinct().joinToString("\n").ifBlank {
            "Vorprüfung: Kanäle aktiv."
        }
        preflight.append("\n" + AlarmChannels.modeDescription(this))
        preflight.append("\n" + (state.vibrationStatus ?: "Alarmvibration: noch nicht getestet."))
        val battery = getSystemService(BatteryManager::class.java)
        val capacity = battery.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)
        phoneBattery.text = "Smartphone-Akku: " +
            (if (capacity in 0..100) "$capacity %" else "unbekannt") +
            if (battery.isCharging) " · Laden" else ""
        start.isEnabled = !state.running && !setupLoading && !WebRtcReceiverProbe.running
        startNetwork.isEnabled = !state.running && !setupLoading && !WebRtcReceiverProbe.running
        startChild.isEnabled = startNetwork.isEnabled
        val cameraForMedia = state.cameras.singleOrNull()
        val target = cameraForMedia?.eventTarget
        if (!state.running || !state.childMode || !previewForeground) playback.disable()
        playbackButton.isEnabled = playback.enabled || (state.childMode && cameraForMedia?.childServer != null)
        playbackButton.text = if (playback.enabled) "Ereignisvorschau ausschalten" else "I4.5 / I4.6 · Ereignisvorschau aktivieren"
        if (playback.playing && (!playback.accepts(target) || !WebRtcReceiverProbe.running)) {
            livePreview?.closeGate()
            if (WebRtcReceiverProbe.running) WebRtcReceiverProbe.cancelMedia(WebRtcReceiverProbe.StopReason.CONTROL)
            livePreviewDialog?.dismiss()
        }
        if (lifecycleActive && previewForeground && !WebRtcReceiverProbe.running && livePreview == null &&
            target != null && playback.start(target,android.os.SystemClock.elapsedRealtime())) {
            startLivePreview(target.server,target.address,true,MediaLabProfile.PERFORMANCE,false,target.session)
        }
        connectionSettingsButton.isEnabled = startNetwork.isEnabled
        webRtcButton.isEnabled = !state.running && !setupLoading && !WebRtcReceiverProbe.running
        mediaLabButton.isEnabled = webRtcButton.isEnabled
        liveLabButton.isEnabled = webRtcButton.isEnabled
        realLabButton.isEnabled = webRtcButton.isEnabled
        livePreview?.let { preview ->
            preview.showResult(WebRtcReceiverProbe.result)
            if(preview.completed) {
                livePreviewStop?.text = "Schließen"
                livePreviewStop?.isEnabled = true
                livePreviewCopy?.isEnabled = WebRtcReceiverProbe.lastMediaReport != null
                livePreviewExport?.isEnabled = WebRtcReceiverProbe.lastMediaReport != null
                livePreviewDialog?.window?.clearFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
                if(preview.resultCaptureSafe)
                    livePreviewDialog?.window?.clearFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE)
            }
        }
        iceDiagButton.isEnabled = webRtcButton.isEnabled
        mediaCancelButton.isEnabled = WebRtcReceiverProbe.mediaRunning
        webRtcStatus.text = WebRtcReceiverProbe.result
        val reportAvailable = WebRtcReceiverProbe.lastMediaReport != null && !WebRtcReceiverProbe.mediaRunning
        mediaReportCopyButton.isEnabled = reportAvailable
        mediaReportExportButton.isEnabled = !WebRtcReceiverProbe.mediaRunning
        alarmSettingsButton.isEnabled = !state.running && !setupLoading
        alarmSettingsButton.text = "Alarmierung: ${AlarmSettings(this).category().label}"
        identityButton.isEnabled = !state.running && !setupLoading && !WebRtcReceiverProbe.running
        stop.isEnabled = state.running
        test.isEnabled = state.running
        cameraStatus.forEachIndexed { index, view ->
            val camera = state.cameras.getOrNull(index)
            val visible = if (state.networkMode) camera != null else index < 2
            view.visibility = if (visible) android.view.View.VISIBLE else android.view.View.GONE
            cameraCards[index].visibility = view.visibility
            cameraTitles[index].visibility = view.visibility
            cameraTitles[index].text = if (state.childMode) "Kinderclient ${index+1}" else if (state.networkMode) "WSS-Testserver ${index+1}" else "Simulierte Kamera ${index+1}"
            if (camera == null) {
                cameraDetails[index] = "Gestoppt – keine Kameraüberwachung"
                view.text = "○ Inaktiv – keine Kameraüberwachung"
                view.setTextColor(0xFF94A3B8.toInt())
            } else {
                val hb = camera.heartbeat
                val name = if (state.childMode) "Kinderclient · Status ohne Medien" else when (hb.state) {
                    LabState.SIMULATED_OK -> "SIMULIERT: Testnachrichten OK"
                    LabState.WAITING -> "SIMULIERT: Warte auf Nachrichten"
                    LabState.WARNING -> "SIMULIERTE WARNUNG"
                    LabState.ALARM -> "SIMULIERTER ALARM"
                }
                val scheduled = camera.scheduledLossInMs?.let { "\nAusfall in ${seconds(it)}" } ?: ""
                val source = if (camera.remote) "WSS · ${camera.endpoint}" else camera.mode.label
                val battery = camera.battery
                val batteryText = if (battery == null) "nicht gemessen" else
                    battery.capacityText + "\nExterne Stromversorgung: " + battery.externalPowerText +
                        "\nAkku wird geladen: " + battery.chargingText +
                        (battery.warning?.let { "\nAKKUWARNUNG: $it" } ?: "")
                val eventText = if (state.childMode) camera.status?.let {
                    "\nCore: ${it.supervision} · Bildalter: ${it.health.lastFrameAgeMs ?: "–"} ms" +
                        " · Tonalter: ${it.health.lastAudioAgeMs ?: "–"} ms" +
                        "\nEreignis inkl. Nachlauf: " + it.event.windowLabel(
                            it.supervision == "MONITORING" && hb.state == LabState.SIMULATED_OK
                        )
                } ?: "\nKein bestätigter Core-Status" else camera.status?.event?.let { "\nBewegung: ${if(it.motion) "ja" else "nein"} · Geräusch: ${if(it.sound) "ja" else "nein"}" } ?: ""
                val tone = statusTone(camera)
                cameraDetails[index] = "${tone.symbol} ${tone.label}\n$name\n$source · ${hb.reason}\n" +
                    "HB: ${seconds(hb.heartbeatAgeMs)}${if (hb.heartbeatSeen) "" else " (seit Start)"} · " +
                    "ACK: ${seconds(hb.ackAgeMs)}${if (hb.ackSeen) "" else " (seit Start)"}" +
                    "\nVersuche: ${camera.diagnostics.attempts} · Abbrüche: ${camera.diagnostics.failures}" +
                    (camera.diagnostics.lastFailure?.let { "\nLetzter Abbruch: ${it.label}" } ?: "") +
                    "\nKamera-Akku: $batteryText$eventText$scheduled"
                view.text = "${tone.symbol} ${tone.label}\n${hb.reason}\nAkku: ${battery?.capacityText ?: "nicht gemessen"}" +
                    (battery?.let { "\nNetz: ${it.externalPowerText} · Laden: ${it.chargingText}" } ?: "") +
                    (battery?.warning?.let { "\n$it" } ?: "") + eventText
                view.setTextColor(tone.hex or 0xFF000000.toInt())
            }
        }
        cameraRows.forEachIndexed { i,row -> row.visibility = if(cameraCards.drop(i*2).take(2).any { it.visibility == View.VISIBLE }) View.VISIBLE else View.GONE }
        updateDetail()
        alarmOverviewDialog?.setMessage(alarmOverviewMessage())
        if (page == 1) renderEvents()
        timing.text = if (state.running)
            "Laufzeit ${seconds(state.elapsedMs)} · größte Tick-Lücke ${state.maxTickGapMs} ms · " +
                "Zeitgeber: ${state.schedulerState}"
            else "Kein laufender Test. Zeitmessung beginnt beim Start."
        history.text = state.log.takeLast(12).joinToString("\n").ifBlank { "Noch keine Testereignisse." }
    }

    private fun checkStoredIdentity() {
        val generation = ++identityCheckGeneration
        identityStatus.text = "Laboridentität wird geprüft …"
        Thread({
            val result = runCatching { IdentityStore(applicationContext).load() }
            runOnUiThread {
                if(!lifecycleActive || isFinishing || isDestroyed || generation != identityCheckGeneration) return@runOnUiThread
                result.fold(onSuccess = { identity ->
                    if(identity != null) {
                        identityStatus.text = "Laboridentität gespeichert · ${identity.manifest.peers.size} Server zugelassen (kein TLS-Test)."
                        // Auch bei einem Update von einer Version ohne Einrichtungsdialog.
                        uiPreferences.edit().putBoolean("setup_seen",true).apply()
                    } else {
                        identityStatus.text = "Keine Laboridentität gespeichert."
                        if(!uiPreferences.getBoolean("setup_seen",false) && !LabRuntime.state.running &&
                            !setupLoading && !WebRtcReceiverProbe.running && page == 0) showSetup()
                    }
                },onFailure = { error ->
                    identityStatus.text = identityReadDescription(error) + " Details unter Labor-Zertifikate."
                    // Ein vorhandener, aber nicht nutzbarer Bestand ist kein Erststart.
                })
            }
        },"babycam-identity-status").apply { isDaemon = true; start() }
    }

    override fun onStart() {
        super.onStart()
        MediaJournal.log("activity_start")
        WebRtcReceiverProbe.noteMediaLifecycle("activity_start")
        lifecycleActive = true
        checkStoredIdentity()
        handler.post(refresh)
    }

    override fun onResume() {
        super.onResume()
        MediaJournal.log("activity_resume")
        WebRtcReceiverProbe.noteMediaLifecycle("activity_resume")
        previewForeground = true
    }

    override fun onPause() {
        MediaJournal.log("activity_pause")
        WebRtcReceiverProbe.noteMediaLifecycle("activity_pause")
        previewForeground = false
        playback.disable()
        // A3c ist bewusst nur im sichtbaren Vordergrund zulässig.
        if(livePreview != null) {
            livePreview?.closeGate()
            WebRtcReceiverProbe.cancelMedia(WebRtcReceiverProbe.StopReason.BACKGROUND)
            livePreviewDialog?.dismiss()
        }
        super.onPause()
    }

    override fun onStop() {
        MediaJournal.log("activity_stop")
        WebRtcReceiverProbe.noteMediaLifecycle("activity_stop")
        lifecycleActive = false
        identityCheckGeneration++
        WebRtcReceiverProbe.cancelMedia(WebRtcReceiverProbe.StopReason.BACKGROUND)
        discovery?.cancel()
        networkDialog?.dismiss()
        detailDialog?.dismiss()
        alarmOverviewDialog?.dismiss()
        handler.removeCallbacks(refresh)
        super.onStop()
    }
}
