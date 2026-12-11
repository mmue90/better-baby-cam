package io.github.mmue90.betterbabycam.prototype.core.security

import java.io.ByteArrayInputStream
import java.security.AlgorithmParameters
import java.security.KeyFactory
import java.security.KeyStore
import java.security.MessageDigest
import java.security.PrivateKey
import java.security.SecureRandom
import java.security.Signature
import java.security.cert.CertPathValidator
import java.security.cert.CertificateFactory
import java.security.cert.PKIXParameters
import java.security.cert.TrustAnchor
import java.security.cert.X509Certificate
import java.security.interfaces.ECPublicKey
import java.security.spec.ECGenParameterSpec
import java.security.spec.ECParameterSpec
import java.security.spec.PKCS8EncodedKeySpec

internal class LabIdentity(
    val ca: X509Certificate, val leaf: X509Certificate, val privateKey: PrivateKey,
    val manifest: PeerManifest, val manifestBytes: ByteArray,
) {
    override fun toString() = "LabIdentity(redacted)"
}
internal object CertificateRules {
    private val factory get() = CertificateFactory.getInstance("X.509")
    private val curve: ECParameterSpec get() = AlgorithmParameters.getInstance("EC").run {
        init(ECGenParameterSpec("secp256r1")); getParameterSpec(ECParameterSpec::class.java)
    }
    fun sha256(bytes: ByteArray): String = MessageDigest.getInstance("SHA-256").digest(bytes)
        .joinToString("") { "%02x".format(it.toInt() and 255) }
    fun pin(cert: X509Certificate) = sha256(cert.publicKey.encoded)
    fun samePin(a: String,b: String) = MessageDigest.isEqual(a.toByteArray(Charsets.US_ASCII),b.toByteArray(Charsets.US_ASCII))
    fun cert(bytes: ByteArray): X509Certificate {
        requireIdentity(bytes.size in 1..MAX_IMPORT_BYTES)
        val parsed = factory.generateCertificates(ByteArrayInputStream(bytes))
        requireIdentity(parsed.size == 1,"Genau ein Zertifikat erwartet.")
        return parsed.single() as? X509Certificate ?: throw IdentityException("Ungültiges X.509-Zertifikat.")
    }
    private fun p256(cert: X509Certificate) {
        val key = cert.publicKey as? ECPublicKey ?: throw IdentityException("EC-Schlüssel erwartet.")
        val p = key.params
        val expected = curve
        requireIdentity(p.curve == expected.curve && p.generator == expected.generator &&
            p.order == expected.order && p.cofactor == expected.cofactor,"P-256-Schlüssel erwartet.")
    }
    fun ca(cert: X509Certificate) {
        cert.checkValidity(); p256(cert)
        val usage = cert.keyUsage
        requireIdentity(cert.basicConstraints == 0 && usage != null && usage.getOrElse(5){false} &&
            cert.subjectX500Principal == cert.issuerX500Principal,"Ungültige Labor-CA.")
        requireIdentity(cert.sigAlgOID == "1.2.840.10045.4.3.2")
        cert.verify(cert.publicKey)
    }
    fun leaf(cert: X509Certificate, root: X509Certificate, server: Boolean, id: String, expectedPin: String) {
        cert.checkValidity(); ca(root); p256(cert)
        val usage = cert.keyUsage
        requireIdentity(cert.basicConstraints < 0 && cert.getExtensionValue("2.5.29.19") != null &&
            usage != null && usage.getOrElse(0){false} && !usage.getOrElse(5){false} &&
            !usage.getOrElse(6){false},"Ungültige Leaf-Rolle.")
        val eku = if (server) "1.3.6.1.5.5.7.3.1" else "1.3.6.1.5.5.7.3.2"
        requireIdentity(cert.extendedKeyUsage == listOf(eku),"Falsche Zertifikatsrolle.")
        val expectedName = if (server) "lab-$id.babycam.test" else "urn:babycam:lab:parent:$id"
        val sans = cert.subjectAlternativeNames
        requireIdentity(sans != null && sans.size == 1 && sans.single() == listOf(if(server) 2 else 6,expectedName),
            "Zertifikatsidentität stimmt nicht.")
        requireIdentity(samePin(pin(cert),expectedPin),"SPKI-Pin stimmt nicht.")
        requireIdentity(cert.sigAlgOID == "1.2.840.10045.4.3.2")
        // Direkte Labor-CA ohne Zwischenstellen, wie vom Simulator erzeugt.
        val path = factory.generateCertPath(listOf(cert))
        val params = PKIXParameters(setOf(TrustAnchor(root,null))).apply { isRevocationEnabled = false }
        CertPathValidator.getInstance("PKIX").validate(path,params)
    }
    fun keyMatches(key: PrivateKey, cert: X509Certificate) {
        val challenge = ByteArray(32).also { SecureRandom().nextBytes(it) }
        val signature = Signature.getInstance("SHA256withECDSA").run {
            initSign(key); update(challenge); sign()
        }
        requireIdentity(Signature.getInstance("SHA256withECDSA").run {
            initVerify(cert.publicKey); update(challenge); verify(signature)
        },"Privater Schlüssel passt nicht zum Zertifikat.")
    }
}
internal object CertificateImporter {
    fun import(p12: ByteArray, password: CharArray, caBytes: ByteArray, manifestBytes: ByteArray): LabIdentity {
        importStage(ImportStage.INPUT) {
            requireIdentity(p12.size in 1..MAX_IMPORT_BYTES && password.size in 1..256)
        }
        val root = importStage(ImportStage.CA_PARSE) { CertificateRules.cert(caBytes) }
        val manifest = importStage(ImportStage.MANIFEST) { PeerManifestCodec.decode(manifestBytes) }
        val store = importStage(ImportStage.PKCS12_OPEN) {
            KeyStore.getInstance("PKCS12").apply { load(ByteArrayInputStream(p12),password) }
        }
        val keyAlias = importStage(ImportStage.KEY_ENTRY) {
            store.aliases().toList().filter { store.isKeyEntry(it) }.singleOrNull()
                ?: throw IdentityException("Genau ein privater Client-Schlüssel erforderlich.")
        }
        val key = importStage(ImportStage.KEY_READ) {
            store.getKey(keyAlias,password) as? PrivateKey ?: throw IdentityException("Kein privater Schlüssel.")
        }
        val leaf = importStage(ImportStage.CHAIN) {
            val chain = store.getCertificateChain(keyAlias)?.map { it as X509Certificate }
                ?: throw IdentityException("Zertifikatskette fehlt.")
            requireIdentity(chain.size in 1..2 && (chain.size == 1 || chain[1] == root))
            requireIdentity(store.aliases().toList().filter { it != keyAlias }.all {
                store.isCertificateEntry(it) && store.getCertificate(it) == root
            })
            chain[0]
        }
        importStage(ImportStage.CA_PIN) {
            requireIdentity(CertificateRules.samePin(CertificateRules.sha256(root.encoded),manifest.caFingerprint))
        }
        importStage(ImportStage.CA_VALIDATION) { CertificateRules.ca(root) }
        importStage(ImportStage.CLIENT_PIN) {
            requireIdentity(CertificateRules.samePin(CertificateRules.pin(leaf),manifest.clientPin))
        }
        importStage(ImportStage.LEAF_VALIDATION) {
            CertificateRules.leaf(leaf,root,false,manifest.clientId,manifest.clientPin)
        }
        importStage(ImportStage.KEY_MATCH) { CertificateRules.keyMatches(key,leaf) }
        return LabIdentity(root,leaf,key,manifest,manifestBytes.copyOf())
    }
    fun restore(ca: ByteArray, leaf: ByteArray, key: ByteArray, manifest: ByteArray): LabIdentity {
        val privateKey = KeyFactory.getInstance("EC").generatePrivate(PKCS8EncodedKeySpec(key))
        return validate(CertificateRules.cert(ca),CertificateRules.cert(leaf),privateKey,
            PeerManifestCodec.decode(manifest),manifest)
    }
    fun validate(identity: LabIdentity): LabIdentity {
        val manifest = PeerManifestCodec.decode(identity.manifestBytes)
        requireIdentity(manifest == identity.manifest)
        return validate(identity.ca,identity.leaf,identity.privateKey,manifest,identity.manifestBytes)
    }
    private fun validate(root: X509Certificate, leaf: X509Certificate, key: PrivateKey,
        manifest: PeerManifest, manifestBytes: ByteArray): LabIdentity {
        requireIdentity(CertificateRules.samePin(CertificateRules.sha256(root.encoded),manifest.caFingerprint),
            "CA-Fingerprint stimmt nicht.")
        CertificateRules.leaf(leaf,root,false,manifest.clientId,manifest.clientPin)
        CertificateRules.keyMatches(key,leaf)
        return LabIdentity(root,leaf,key,manifest,manifestBytes.copyOf())
    }
}
