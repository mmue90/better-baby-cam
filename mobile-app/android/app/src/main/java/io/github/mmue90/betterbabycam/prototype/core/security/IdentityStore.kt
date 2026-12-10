package io.github.mmue90.betterbabycam.prototype.core.security

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.AtomicFile
import java.io.File
import java.security.KeyStore
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey

internal class IdentityStore(context: Context) {
    private val context = context.applicationContext
    companion object {
        private const val ALIAS = "babycam.lab.identity.aes.v1"
        private val lock = Any()
    }
    // Persistenter Vertrag seit Alpha 2: App-ID, Alias, Dateiname und AAD
    // niemals an App-Version, Build-Revision oder Installationszeit koppeln.
    private val file = AtomicFile(File(this.context.noBackupFilesDir,"lab-identity.v1"))
    private val metadata = this.context.getSharedPreferences("lab-identity-metadata-v1",Context.MODE_PRIVATE)
    private fun committedFileExists() = file.baseFile.exists() || File(file.baseFile.path+".bak").exists()
    private fun pendingFileExists() = File(file.baseFile.path+".new").exists()
    private fun rememberStored() {
        // Nur nicht geheime Diagnosemarkierung, kein Vertrauensnachweis.
        if (!metadata.getBoolean("stored",false)) metadata.edit().putBoolean("stored",true).commit()
    }
    private fun readKey(): SecretKey? = try { existing() }
        catch (_: Exception) { throw IdentityReadException(IdentityLoadIssue.KEY_UNAVAILABLE) }
    private fun keystore() = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
    private fun existing(): SecretKey? = keystore().getKey(ALIAS,null) as? SecretKey
    private fun newKey(): SecretKey = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore").run {
        init(KeyGenParameterSpec.Builder(ALIAS,KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
            .setKeySize(256).setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setRandomizedEncryptionRequired(true).setUserAuthenticationRequired(false).build())
        generateKey()
    }
    fun load(): LabIdentity? = synchronized(lock) {
        if (!committedFileExists()) {
            if (pendingFileExists()) throw IdentityReadException(IdentityLoadIssue.INCOMPLETE)
            if (metadata.getBoolean("stored",false) || readKey() != null)
                throw IdentityReadException(IdentityLoadIssue.FILE_MISSING)
            return@synchronized null
        }
        val key = readKey() ?: throw IdentityReadException(IdentityLoadIssue.KEY_MISSING)
        try {
            val bytes = file.openRead().use { readBounded(it,IdentityEnvelope.LIMIT) }
            IdentityEnvelope.open(bytes,key).also { rememberStored() }
        } catch(e: Exception) { throw IdentityReadException(classifyIdentityRead(e)) }
    }
    fun requireStored(): LabIdentity = load() ?: throw IdentityReadException(IdentityLoadIssue.MISSING)
    fun save(identity: LabIdentity) = synchronized(lock) {
        val validated = CertificateImporter.validate(identity)
        val key = existing() ?: run {
            requireIdentity(!committedFileExists() && !pendingFileExists(),
                "Vorhandene Identität kann nicht entschlüsselt werden. Ausdrücklich löschen.")
            newKey()
        }
        val bytes = IdentityEnvelope.seal(validated,key)
        val out = file.startWrite()
        try { out.write(bytes); file.finishWrite(out) }
        catch (e: Exception) { file.failWrite(out); throw e }
        // AtomicFile kann Fehler beim Rename intern protokollieren: Ergebnis erneut verifizieren.
        val saved = load() ?: throw IdentityException("Speichern fehlgeschlagen.")
        requireIdentity(saved.manifest == validated.manifest && saved.leaf == validated.leaf &&
            saved.ca == validated.ca,"Speichern konnte nicht bestätigt werden.")
    }
    fun clear() = synchronized(lock) {
        io.github.mmue90.betterbabycam.prototype.core.storage.ServerAddressStore(context).clear()
        keystore().deleteEntry(ALIAS)
        file.delete()
        requireIdentity(!committedFileExists() && !pendingFileExists(),
            "Identität konnte nicht vollständig gelöscht werden.")
        requireIdentity(metadata.edit().clear().commit(),"Identitätsmarkierung konnte nicht gelöscht werden.")
    }
}
internal fun readBounded(input: java.io.InputStream, max: Int = MAX_IMPORT_BYTES): ByteArray {
    val result = java.io.ByteArrayOutputStream()
    val buffer = ByteArray(4096)
    try {
        while (true) {
            val n = input.read(buffer)
            if (n < 0) break
            if (n == 0) throw IdentityException("Datei konnte nicht gelesen werden.")
            requireIdentity(result.size()+n <= max,"Datei zu groß.")
            result.write(buffer,0,n)
        }
        return result.toByteArray()
    } finally { buffer.fill(0) }
}
