package io.github.mmue90.betterbabycam.prototype

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.text.InputType
import android.view.WindowManager
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import io.github.mmue90.betterbabycam.prototype.core.security.*
import java.util.concurrent.Executors

// Keine persistierten URI-Rechte, keine Passwörter oder Identitäten im Activity-State.
class IdentityActivity : Activity() {
    private val worker = Executors.newSingleThreadExecutor()
    private lateinit var store: IdentityStore
    private lateinit var content: LinearLayout
    private lateinit var status: TextView
    private lateinit var password: EditText
    private val controls = mutableListOf<Button>()
    private val selected = arrayOfNulls<Uri>(3)
    private val names = listOf("client.p12","ca.pem","peers.json")
    private val labels = mutableListOf<TextView>()
    private var busy = false
    private var pending: LabIdentity? = null
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (io.github.mmue90.betterbabycam.prototype.core.monitoring.LabRuntime.state.running) { finish(); return }
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        store = IdentityStore(applicationContext)
        content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            val p = (16 * resources.displayMetrics.density).toInt()
            setPadding(p,p,p,p)
        }
        val scroll = ScrollView(this).apply { addView(content); isFillViewport = true }
        scroll.setOnApplyWindowInsetsListener { view, insets ->
            if (android.os.Build.VERSION.SDK_INT >= 30) {
                val bars = insets.getInsets(android.view.WindowInsets.Type.systemBars() or android.view.WindowInsets.Type.displayCutout())
                view.setPadding(bars.left,bars.top,bars.right,bars.bottom)
            }
            insets
        }
        setContentView(scroll)
        scroll.requestApplyInsets()
        label("Labor-Zertifikate",24f)
        label("Nur für Testserver. Keine System-CA, kein APK-Signierschlüssel. " +
            "Dateien vom vertrauenswürdigen PKI-Rechner beziehen; Fingerprints unabhängig vergleichen.",16f)
        status = label("Prüfe gespeicherte Identität …",16f)
        for (i in names.indices) {
            labels.add(label("${names[i]}: nicht ausgewählt",15f))
            button("${names[i]} auswählen") { choose(i) }
        }
        password = EditText(this).apply {
            hint = "PKCS12-Passwort"
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            isSaveEnabled = false
            importantForAutofill = android.view.View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS
            filters = arrayOf(android.text.InputFilter.LengthFilter(256))
        }
        content.addView(password)
        button("Dateien prüfen und Fingerprints anzeigen") { inspect() }
        button("Gespeicherte Laboridentität löschen") {
            AlertDialog.Builder(this).setTitle("Laboridentität löschen?")
                .setMessage("Der lokale Schlüssel und alle Server-Zulassungen werden entfernt. Der Testserver muss separat widerrufen werden.")
                .setNegativeButton("Abbrechen",null)
                .setPositiveButton("Löschen") { _,_ -> operation("Identität gelöscht.") { store.clear() } }
                .show()
        }
        button("Zurück") { finish() }
        refresh()
    }
    private fun label(value: String,size: Float) = TextView(this).apply {
        text = value; textSize = size; content.addView(this)
    }
    private fun button(value: String, action: () -> Unit) {
        controls.add(Button(this).apply {
            text = value; isAllCaps = false
            setOnClickListener { if (!busy) action() }
            content.addView(this)
        })
    }
    private fun busy(value: Boolean) {
        busy = value; controls.forEach { it.isEnabled = !value }; password.isEnabled = !value
    }
    private fun showOnUi(action: () -> Unit) = runOnUiThread {
        if (!isFinishing && !isDestroyed) action()
    }
    @Suppress("DEPRECATION")
    private fun choose(index: Int) {
        pending = null
        // Dokumentanbieter nur für explizit gewählte Dateien. Kein allgemeiner Speicherzugriff.
        startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE); type = "*/*"
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        },100+index)
    }
    @Deprecated("Dokumentauswahl im Labor-Views-Prototyp")
    override fun onActivityResult(requestCode: Int,resultCode: Int,data: Intent?) {
        super.onActivityResult(requestCode,resultCode,data)
        val index = requestCode-100
        if (index in names.indices && resultCode == RESULT_OK) {
            selected[index] = data?.data
            labels[index].text = "${names[index]}: ${if (selected[index] != null) "ausgewählt" else "nicht ausgewählt"}"
        }
    }
    private fun summary(i: LabIdentity) = buildString {
        append("Client-ID: ${i.manifest.clientId}\n")
        append("Client-SPKI SHA-256:\n${i.manifest.clientPin}\n")
        append("CA-Zertifikat SHA-256:\n${i.manifest.caFingerprint}\n")
        append("Client gültig bis: ${i.leaf.notAfter}\n")
        append("CA gültig bis: ${i.ca.notAfter}\n")
        for (p in i.manifest.peers) append("\n${p.dnsName}:${p.port}\nServer-SPKI SHA-256:\n${p.pin}\n")
    }
    private fun refresh(prefix: String = "") {
        busy(true)
        worker.execute {
            val text = try {
                store.load()?.let { "Laboridentität lokal gespeichert (kein TLS-Test).\n"+summary(it) }
                    ?: "Keine Laboridentität gespeichert."
            } catch (e: Exception) {
                identityReadDescription(e) + "\nKeine automatische Löschung. Originaldateien sichern; bei Bedarf geprüften Neuimport oder ausdrücklich Löschen wählen."
            }
            showOnUi { status.text = prefix+text; busy(false) }
        }
    }
    private fun inspect() {
        val uris = selected.map { it }
        if (uris.any { it == null } || password.length() == 0) {
            status.text = "Bitte drei Dateien und das PKCS12-Passwort angeben."; return
        }
        val chars = CharArray(password.length())
        password.text.getChars(0,chars.size,chars,0)
        password.text.clear()
        pending = null
        busy(true)
        worker.execute {
            var p12: ByteArray? = null
            try {
                fun read(index: Int, stage: ImportStage) = importStage(stage) {
                    contentResolver.openInputStream(requireNotNull(uris[index]))?.use { readBounded(it) }
                        ?: throw IdentityException("Datei nicht lesbar.")
                }
                val bytes = read(0,ImportStage.READ_P12); p12 = bytes
                val result = CertificateImporter.import(bytes,chars,
                    read(1,ImportStage.READ_CA),read(2,ImportStage.READ_MANIFEST))
                showOnUi {
                    pending = result
                    busy(false)
                    AlertDialog.Builder(this)
                        .setTitle("Fingerprints unabhängig geprüft?")
                        .setMessage(summary(result)+"\nVergleiche CA-, Client- und jeden Server-Fingerprint mit dem vertrauenswürdigen PKI-Rechner. Nur bei vollständiger Übereinstimmung speichern.")
                        .setNegativeButton("Abbrechen") { _,_ -> pending = null }
                        .setOnCancelListener { pending = null }
                        .setPositiveButton("Geprüft – speichern") { _,_ ->
                            val confirmed = pending; pending = null
                            if (confirmed != null) operation("Import gespeichert.") { store.save(confirmed) }
                        }.show()
                }
            } catch (e: Exception) {
                showOnUi {
                    status.text = identityImportDescription(e) + "\nGespeicherte Identität unverändert."
                    busy(false)
                }
            } finally { chars.fill('\u0000'); p12?.fill(0) }
        }
    }
    private fun operation(message: String, action: () -> Unit) {
        pending = null; busy(true)
        worker.execute {
            val result = try {
                check(!io.github.mmue90.betterbabycam.prototype.core.monitoring.LabRuntime.state.running)
                action(); message
            } catch (e: Exception) { "Aktion nicht bestätigt. " + identityReadDescription(e) }
            showOnUi { refresh("$result\n") }
        }
    }
    override fun onDestroy() {
        pending = null
        if (::password.isInitialized) password.text.clear()
        worker.shutdown()
        super.onDestroy()
    }
}
