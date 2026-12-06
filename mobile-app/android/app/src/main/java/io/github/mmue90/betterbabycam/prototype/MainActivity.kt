package io.github.mmue90.betterbabycam.prototype

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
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
import io.github.mmue90.betterbabycam.prototype.core.network.LocalAddress
import io.github.mmue90.betterbabycam.prototype.core.storage.ServerAddressStore
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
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
    private lateinit var startNetwork: Button
    private lateinit var identityButton: Button
    private var setupLoading = false
    private var discovery: DiscoveryManager? = null
    private var networkDialog: AlertDialog? = null
    private var exportSnapshot: String? = null
    private lateinit var alarmSettingsButton: Button
    private var lifecycleActive = false
    private val cameraTitles = mutableListOf<TextView>()
    private lateinit var stop: Button
    private lateinit var test: Button
    private val cameraStatus = mutableListOf<TextView>()
    private val testControls = mutableListOf<Button>()
    private val refresh = object : Runnable {
        override fun run() {
            render()
            handler.postDelayed(this, 500)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        AlarmChannels.create(this)
        buildUi()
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
        }
    }

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density).roundToInt()

    @Suppress("DEPRECATION")
    private fun buildUi() {
        val scroll = ScrollView(this).apply { isFillViewport = true }
        content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(16), dp(12), dp(16), dp(20))
        }
        scroll.addView(content)
        scroll.setOnApplyWindowInsetsListener { view, insets ->
            if (Build.VERSION.SDK_INT >= 30) {
                val bars = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
                view.setPadding(bars.left, bars.top, bars.right, bars.bottom)
            } else {
                view.setPadding(insets.systemWindowInsetLeft, insets.systemWindowInsetTop,
                    insets.systemWindowInsetRight, insets.systemWindowInsetBottom)
            }
            insets
        }
        setContentView(scroll)
        scroll.requestApplyInsets()
        label("Better Baby Cam", 26f)
        label("Build: ${BuildConfig.LAB_BUILD_REVISION.take(12)}", 13f)
        label("LABOR – NUR SIMULATION", 20f).setTextColor(Color.rgb(255, 202, 105))
        label("Keine echte Kamera verbunden. Nicht zur Überwachung eines Kindes verwenden.", 17f)
        summary = label("", 18f)
        preflight = label("", 15f)
        phoneBattery = label("", 15f)
        start = button("Interne Simulation starten") { startMonitoring() }
        startNetwork = button("WSS-Labortest / Geräte suchen") { networkSetup() }
        stop = button("Testüberwachung stoppen") { confirmStop() }
        test = button("Testalarm (3 s)") { command(MonitoringService.TEST_ALARM) }
        identityButton = button("Labor-Zertifikate verwalten") {
            startActivity(Intent(this, IdentityActivity::class.java))
        }
        alarmSettingsButton = button("Alarmierung einstellen") { chooseAlarmCategory() }
        button("Benachrichtigungseinstellungen") {
            startActivity(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                .putExtra(Settings.EXTRA_APP_PACKAGE, packageName))
        }
        for (id in 1..4) {
            cameraTitles.add(label("Testkamera $id", 21f))
            cameraStatus.add(label("", 16f))
            if (id > 2) continue
            testControls += button("Verbindung $id trennen") { mode(id, SimulationMode.LINK_LOSS) }
            testControls += button("ACK $id unterdrücken") { mode(id, SimulationMode.ACK_LOSS) }
            testControls += button("Sensorfehler $id auslösen") { mode(id, SimulationMode.SENSOR_FAULT) }
            testControls += button("Verzögerten Ausfall $id planen") { chooseDelay(id) }
            testControls += button("Kamera $id wiederverbinden") { mode(id, SimulationMode.NORMAL) }
        }
        label("Zeitmessung und Testprotokoll", 21f)
        timing = label("", 15f)
        history = label("", 14f)
        button("Diagnoseprotokoll exportieren") { exportLog() }
        label("Alarmton und Vibration sind Testsignale. Doze, DND, Audioausgabe und OEM-Verhalten " +
            "müssen am realen Gerät geprüft werden. Keine Aufzeichnung. WSS nur im Labormodus.", 14f)
        render()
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

    private fun startMonitoring(ids: ArrayList<String>? = null, ips: ArrayList<String>? = null) {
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
                intent.putStringArrayListExtra(MonitoringService.PEER_IDS,ids)
                intent.putStringArrayListExtra(MonitoringService.PEER_ADDRESSES,ips)
            }
            startForegroundService(intent)
        } catch (error: Exception) {
            Toast.makeText(this, "Start fehlgeschlagen: ${error.javaClass.simpleName}", Toast.LENGTH_LONG).show()
        }
    }

    private fun networkSetup() {
        if (setupLoading || LabRuntime.state.running) return
        setupLoading = true; render()
        Thread({
            val result = runCatching {
                val manifest = IdentityStore(applicationContext).load()?.manifest
                    ?: error("Keine Laboridentität.")
                manifest to ServerAddressStore(applicationContext).load(manifest)
            }
            runOnUiThread {
                setupLoading = false
                if (isFinishing || isDestroyed || !lifecycleActive || LabRuntime.state.running) return@runOnUiThread
                render()
                val (manifest,savedAddresses) = result.getOrElse {
                    Toast.makeText(this,"Labor-Zertifikate oder gespeicherte Adressen nicht lesbar.",Toast.LENGTH_LONG).show()
                    return@runOnUiThread
                }
                val panel = LinearLayout(this).apply {
                    orientation = LinearLayout.VERTICAL; setPadding(dp(20),dp(8),dp(20),dp(8))
                }
                panel.addView(TextView(this).apply {
                    text = "Verbinde das Smartphone mit dem vorgesehenen WLAN. Nur numerische lokale IPv4-Adressen. Adressen werden beim Starten oder Speichern lokal gemerkt. Leere Felder werden nicht überwacht und beim Speichern entfernt; Ports stammen aus peers.json."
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
                val dialog = AlertDialog.Builder(this).setTitle("WSS-Labortest konfigurieren")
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
                                    startMonitoring(ArrayList(addresses.keys),ArrayList(addresses.values))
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
        if (requestCode != 201) return
        val snapshot = exportSnapshot; exportSnapshot = null
        val uri = data?.data
        if (resultCode != RESULT_OK || uri == null || snapshot == null) return
        Thread({
            val ok = runCatching {
                val stream = contentResolver.openOutputStream(uri,"wt") ?: error("Keine Datei.")
                stream.bufferedWriter(Charsets.UTF_8).use { it.write(snapshot) }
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
        summary.text = state.message
        val alarm = state.cameras.any { it.heartbeat.state == LabState.ALARM } ||
            state.schedulerState == TimingState.ALARM
        val warning = state.cameras.any { it.heartbeat.state == LabState.WARNING || it.battery?.warning != null } ||
            state.schedulerState == TimingState.WARNING
        summary.setTextColor(when {
            alarm -> Color.rgb(255, 120, 120)
            warning || state.outputIssue != null -> Color.rgb(255, 202, 105)
            else -> Color.WHITE
        })
        preflight.text = listOfNotNull(AlarmChannels.blockingIssue(this),
            AlarmChannels.dndWarning(this), AlarmChannels.vibrationWarning(this), state.outputIssue).distinct().joinToString("\n").ifBlank {
            "Vorprüfung: Kanäle aktiv, gewählte Lautstärke > 0. Hörbarkeit mit Testalarm prüfen."
        }
        preflight.append("\n" + (state.vibrationStatus ?: "Alarmvibration: noch nicht getestet."))
        val battery = getSystemService(BatteryManager::class.java)
        val capacity = battery.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)
        phoneBattery.text = "Smartphone-Akku: " +
            (if (capacity in 0..100) "$capacity %" else "unbekannt") +
            if (battery.isCharging) " · Laden" else ""
        start.isEnabled = !state.running && !setupLoading
        startNetwork.isEnabled = !state.running && !setupLoading
        alarmSettingsButton.isEnabled = !state.running && !setupLoading
        alarmSettingsButton.text = "Alarmierung: ${AlarmSettings(this).category().label}"
        identityButton.isEnabled = !state.running && !setupLoading
        stop.isEnabled = state.running
        test.isEnabled = state.running
        testControls.forEach { it.isEnabled = state.running && !state.networkMode; it.visibility = if(state.networkMode) android.view.View.GONE else android.view.View.VISIBLE }
        cameraStatus.forEachIndexed { index, view ->
            val camera = state.cameras.getOrNull(index)
            val visible = if (state.networkMode) camera != null else index < 2
            view.visibility = if (visible) android.view.View.VISIBLE else android.view.View.GONE
            cameraTitles[index].visibility = view.visibility
            cameraTitles[index].text = if (state.networkMode) "WSS-Testserver ${index+1}" else "Simulierte Kamera ${index+1}"
            if (camera == null) {
                view.text = "Gestoppt – keine Kameraüberwachung"
                view.setTextColor(Color.WHITE)
            } else {
                val hb = camera.heartbeat
                val name = when (hb.state) {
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
                val eventText = camera.status?.event?.let { "\nBewegung: ${if(it.motion) "ja" else "nein"} · Geräusch: ${if(it.sound) "ja" else "nein"}" } ?: ""
                view.text = "$name\n$source · ${hb.reason}\n" +
                    "HB: ${seconds(hb.heartbeatAgeMs)}${if (hb.heartbeatSeen) "" else " (seit Start)"} · " +
                    "ACK: ${seconds(hb.ackAgeMs)}${if (hb.ackSeen) "" else " (seit Start)"}" +
                    "\nVersuche: ${camera.diagnostics.attempts} · Abbrüche: ${camera.diagnostics.failures}" +
                    (camera.diagnostics.lastFailure?.let { "\nLetzter Abbruch: ${it.label}" } ?: "") +
                    "\nKamera-Akku: $batteryText$eventText$scheduled"
                view.setTextColor(when (hb.state) {
                    LabState.ALARM -> Color.rgb(255, 120, 120)
                    LabState.WARNING -> Color.rgb(255, 202, 105)
                    else -> if (battery?.warning != null) Color.rgb(255, 202, 105) else Color.WHITE
                })
            }
        }
        timing.text = if (state.running)
            "Laufzeit ${seconds(state.elapsedMs)} · größte Tick-Lücke ${state.maxTickGapMs} ms · " +
                "Zeitgeber: ${state.schedulerState}"
            else "Kein laufender Test. Zeitmessung beginnt beim Start."
        history.text = state.log.takeLast(12).joinToString("\n").ifBlank { "Noch keine Testereignisse." }
    }

    override fun onStart() {
        super.onStart()
        lifecycleActive = true
        handler.post(refresh)
    }

    override fun onStop() {
        lifecycleActive = false
        discovery?.cancel()
        networkDialog?.dismiss()
        handler.removeCallbacks(refresh)
        super.onStop()
    }
}
