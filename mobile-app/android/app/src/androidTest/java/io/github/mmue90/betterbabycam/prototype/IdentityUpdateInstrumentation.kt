package io.github.mmue90.betterbabycam.prototype

import android.app.Activity
import android.app.Instrumentation
import android.content.Context
import android.os.Bundle
import io.github.mmue90.betterbabycam.prototype.core.security.CertificateImporter
import io.github.mmue90.betterbabycam.prototype.core.security.CertificateRules
import io.github.mmue90.betterbabycam.prototype.core.security.IdentityStore
import io.github.mmue90.betterbabycam.prototype.core.security.IdentityLoadIssue
import io.github.mmue90.betterbabycam.prototype.core.security.IdentityReadException
import io.github.mmue90.betterbabycam.prototype.core.storage.ServerAddressStore
import java.io.File

// Nur Test-APK, ausschließlich kurzlebige CI-Test-PKI. Kein Importpfad im Release.
// Seed nutzt den tatsächlich installierten Alpha-4-Code im Zielprozess;
// verify den aktualisierten Code, ohne App-Daten zu löschen.
class IdentityUpdateInstrumentation : Instrumentation() {
    private var phase = ""
    override fun onCreate(arguments: Bundle?) {
        super.onCreate(arguments)
        phase = arguments?.getString("phase").orEmpty()
        start()
    }
    @Suppress("DEPRECATION")
    override fun onStart() {
        val result = Bundle()
        try {
            val target = targetContext
            check(target.packageName == "io.github.mmue90.betterbabycam.prototype.debug")
            val version = target.packageManager.getPackageInfo(target.packageName,0).versionCode
            val store = IdentityStore(target)
            val addresses = ServerAddressStore(target)
            val evidence = target.getSharedPreferences("identity-update-ci-fixture",Context.MODE_PRIVATE)
            fun asset(name: String, folder: String = "identity-update") =
                context.assets.open("$folder/$name").use { it.readBytes() }
            val pass = "temporary-identity-update-fixture".toCharArray()
            val expected = try {
                CertificateImporter.import(asset("client.p12"),pass,asset("ca.pem"),asset("peers.json"))
            } finally { pass.fill('\u0000') }
            val expectedAddresses = expected.manifest.peers.associate { it.id to "192.168.10.50" }
            val file = File(target.noBackupFilesDir,"lab-identity.v1")
            fun hash() = CertificateRules.sha256(file.readBytes())
            fun verify() {
                val restored = checkNotNull(store.load())
                check(restored.manifest == expected.manifest && restored.ca == expected.ca && restored.leaf == expected.leaf)
                CertificateRules.keyMatches(restored.privateKey,restored.leaf)
                check(addresses.load(restored.manifest) == expectedAddresses)
                check(evidence.getString("ciphertext",null) == hash())
                check(target.getSharedPreferences("app-ui-v1",Context.MODE_PRIVATE).getBoolean("grid",false))
            }
            when(phase) {
                "seed" -> {
                    check(version == 4 && store.load() == null)
                    store.save(expected)
                    addresses.save(expected.manifest,expectedAddresses)
                    check(target.getSharedPreferences("app-ui-v1",Context.MODE_PRIVATE).edit().putBoolean("grid",true).commit())
                    check(evidence.edit().putString("ciphertext",hash()).commit())
                    verify()
                }
                "verify" -> {
                    check(version > 4)
                    verify()
                }
                "import43" -> {
                    verify()
                    val chars = "temporary-identity-update-fixture".toCharArray()
                    val folder = "identity-pi43"
                    try {
                        fun importFile(name: String) = CertificateImporter.import(
                            asset(name,folder),chars,asset("ca.pem",folder),asset("peers.json",folder))
                        // Das Original ist nachweislich in API 35 mit KEY_ENTRY abgelehnt worden.
                        // Andere Provider dürfen es akzeptieren, aber nie falsch validieren.
                        val original = runCatching { importFile("client.p12") }
                        val failure = original.exceptionOrNull()
                        if(failure != null) {
                            check(failure is io.github.mmue90.betterbabycam.prototype.core.security.IdentityImportException &&
                                failure.stage == io.github.mmue90.betterbabycam.prototype.core.security.ImportStage.KEY_ENTRY)
                            result.putString("original43","rejected_KEY_ENTRY")
                        } else {
                            result.putString("original43","accepted")
                        }
                        val repaired = importFile("client-repacked.p12")
                        CertificateRules.keyMatches(repaired.privateKey,repaired.leaf)
                        check(repaired.manifest != expected.manifest)
                        original.getOrNull()?.let { check(it.manifest == repaired.manifest &&
                            it.leaf == repaired.leaf && it.ca == repaired.ca) }
                        result.putString("repacked43","accepted")
                    } finally { chars.fill('\u0000') }
                    // Nur prüfen, nicht speichern: der alte Bestand muss unverändert bleiben.
                    verify()
                }
                "faults" -> {
                    check(version > 4)
                    verify()
                    val original = file.readBytes()
                    fun expect(issue: IdentityLoadIssue) {
                        val failure = runCatching { store.load() }.exceptionOrNull() as? IdentityReadException
                        check(failure?.issue == issue)
                    }
                    val moved = File(file.parentFile,"identity-update-ci-temporary")
                    check(file.renameTo(moved))
                    try { expect(IdentityLoadIssue.FILE_MISSING) }
                    finally { check(moved.renameTo(file)) }
                    try {
                        val damaged = original.copyOf()
                        damaged[damaged.lastIndex] = (damaged.last().toInt() xor 1).toByte()
                        file.writeBytes(damaged)
                        expect(IdentityLoadIssue.INTEGRITY)
                        check(file.readBytes().contentEquals(damaged))
                    } finally { file.writeBytes(original) }
                    verify()
                    store.clear()
                    check(store.load() == null && addresses.load(expected.manifest).isEmpty())
                }
                else -> error("Unbekannte Testphase")
            }
            result.putString("identity_update",phase+"_ok")
            finish(Activity.RESULT_OK,result)
        } catch(e: Exception) {
            // Keine Schlüssel, Identitäten oder rohen Fehlertexte in CI-Ausgabe.
            result.putString("identity_update",phase+"_failed")
            result.putString("failure_class",e.javaClass.simpleName)
            if(e is io.github.mmue90.betterbabycam.prototype.core.security.IdentityImportException)
                result.putString("import_stage",e.stage.name)
            finish(Activity.RESULT_CANCELED,result)
        }
    }
}
