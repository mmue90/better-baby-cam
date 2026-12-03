package io.github.mmue90.betterbabycam.prototype.core.security

import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.DataInputStream
import java.io.DataOutputStream
import javax.crypto.Cipher
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

// Versionierter, begrenzter Container; nur innerhalb authentifizierter Verschlüsselung speichern.
internal object IdentityEnvelope {
    private val aad = "babycam.lab.identity.v1".toByteArray(Charsets.US_ASCII)
    const val LIMIT = 4 * (MAX_IMPORT_BYTES + 4) + 64
    fun seal(identity: LabIdentity, key: SecretKey): ByteArray {
        val privateBytes = identity.privateKey.encoded ?: throw IdentityException("Schlüssel kann nicht importiert werden.")
        var plain: ByteArray? = null
        try {
            val buffer = ByteArrayOutputStream()
            DataOutputStream(buffer).use { out ->
                for (bytes in listOf(identity.ca.encoded,identity.leaf.encoded,privateBytes,identity.manifestBytes)) {
                    requireIdentity(bytes.size in 1..MAX_IMPORT_BYTES)
                    out.writeInt(bytes.size); out.write(bytes)
                }
            }
            val payload = buffer.toByteArray()
            plain = payload
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.ENCRYPT_MODE,key)
            requireIdentity(cipher.iv.size == 12)
            cipher.updateAAD(aad)
            return byteArrayOf(1) + cipher.iv + cipher.doFinal(payload)
        } finally { privateBytes.fill(0); plain?.fill(0) }
    }
    fun open(bytes: ByteArray, key: SecretKey): LabIdentity {
        requireIdentity(bytes.size in 30..LIMIT && bytes[0] == 1.toByte(),"Identitätsspeicher ungültig.")
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE,key,GCMParameterSpec(128,bytes.copyOfRange(1,13)))
        cipher.updateAAD(aad)
        val plain = cipher.doFinal(bytes,13,bytes.size-13)
        val parts = mutableListOf<ByteArray>()
        try {
            DataInputStream(ByteArrayInputStream(plain)).use { input ->
                repeat(4) {
                    val n = input.readInt()
                    requireIdentity(n in 1..MAX_IMPORT_BYTES && n <= input.available())
                    val data = ByteArray(n); parts.add(data); input.readFully(data)
                }
                requireIdentity(input.available() == 0)
                return CertificateImporter.restore(parts[0],parts[1],parts[2],parts[3])
            }
        } finally { plain.fill(0); parts.forEach { it.fill(0) } }
    }
}
