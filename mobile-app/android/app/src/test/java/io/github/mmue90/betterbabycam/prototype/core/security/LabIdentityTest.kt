package io.github.mmue90.betterbabycam.prototype.core.security

import org.junit.Assert.*
import org.junit.Test
import org.junit.BeforeClass
import org.junit.AfterClass
import java.io.File
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.nio.file.Files
import java.security.KeyStore
import java.security.cert.X509Certificate
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import javax.crypto.KeyGenerator
import javax.net.ssl.KeyManagerFactory
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLServerSocket
import javax.net.ssl.TrustManagerFactory

class LabIdentityTest {
    companion object {
        private const val CLIENT = "11111111-1111-4111-8111-111111111111"
        private const val SERVER = "22222222-2222-4222-8222-222222222222"
        private const val HOST = "lab-$SERVER.babycam.test"
        private const val PASS = "fixture-only-pass"
        private lateinit var dir: File
        private lateinit var ca: ByteArray
        private lateinit var p12: ByteArray
        private lateinit var manifest: ByteArray
        private lateinit var serverStore: KeyStore
        private fun keytool(vararg args: String) {
            val exe = File(System.getProperty("java.home"),"bin/keytool").absolutePath
            val process = ProcessBuilder(listOf(exe)+args).directory(dir).redirectErrorStream(true).start()
            val output = process.inputStream.bufferedReader().use { it.readText() }
            check(process.waitFor(30,TimeUnit.SECONDS) && process.exitValue()==0) { "Test-keytool: $output" }
        }
        private fun load(name: String) = KeyStore.getInstance("PKCS12").apply {
            File(dir,name).inputStream().use { load(it,PASS.toCharArray()) }
        }
        private fun makeLeaf(name: String, role: String, san: String) {
            val store = "$name.p12"
            keytool("-genkeypair","-alias",name,"-keyalg","EC","-groupname","secp256r1","-sigalg","SHA256withECDSA",
                "-dname","CN=$name","-validity","90","-storetype","PKCS12","-keystore",store,"-storepass",PASS)
            keytool("-certreq","-alias",name,"-keystore",store,"-storepass",PASS,"-file","$name.csr")
            keytool("-gencert","-alias","ca","-keystore","ca.p12","-storepass",PASS,"-infile","$name.csr",
                "-outfile","$name.pem","-rfc","-validity","90","-sigalg","SHA256withECDSA",
                "-ext","BC:critical=ca:false","-ext","KU:critical=digitalSignature","-ext","EKU:critical=$role","-ext","SAN=$san")
            keytool("-importcert","-noprompt","-alias","ca","-file","ca.pem","-keystore",store,"-storepass",PASS)
            keytool("-importcert","-noprompt","-alias",name,"-file","$name.pem","-keystore",store,"-storepass",PASS)
        }
        @BeforeClass @JvmStatic fun prepare() {
            dir = Files.createTempDirectory("babycam-test-pki").toFile()
            keytool("-genkeypair","-alias","ca","-keyalg","EC","-groupname","secp256r1","-sigalg","SHA256withECDSA",
                "-dname","CN=Fixture CA","-validity","365","-storetype","PKCS12","-keystore","ca.p12","-storepass",PASS,
                "-ext","BC:critical=ca:true,pathlen:0","-ext","KU:critical=keyCertSign,cRLSign")
            keytool("-exportcert","-rfc","-alias","ca","-keystore","ca.p12","-storepass",PASS,"-file","ca.pem")
            makeLeaf("client","clientAuth","uri:urn:babycam:lab:parent:$CLIENT")
            makeLeaf("server","serverAuth","dns:$HOST")
            ca = File(dir,"ca.pem").readBytes()
            p12 = File(dir,"client.p12").readBytes()
            serverStore = load("server.p12")
            val cp = CertificateRules.pin(load("client.p12").getCertificate("client") as X509Certificate)
            val sp = CertificateRules.pin(serverStore.getCertificate("server") as X509Certificate)
            val fp = CertificateRules.sha256(CertificateRules.cert(ca).encoded)
            manifest = """{"client_id":"$CLIENT","client_spki_sha256":"$cp","ca_sha256":"$fp","servers":[{"server_id":"$SERVER","dns_name":"$HOST","port":8443,"spki_sha256":"$sp"}]}""".toByteArray()
        }
        @AfterClass @JvmStatic fun cleanup() { if (::dir.isInitialized) dir.deleteRecursively() }
    }
    private fun identity(data: ByteArray = manifest) = CertificateImporter.import(p12,PASS.toCharArray(),ca,data)
    private fun reject(action: () -> Unit) {
        try { action(); fail("Ungültige Identität angenommen") }
        catch (_: Exception) { /* Erwartete Ablehnung */ }
    }
    @Test fun validImportAndPeerLookup() {
        val i = identity()
        assertEquals(CLIENT,i.manifest.clientId)
        assertEquals(HOST,i.manifest.peer(SERVER).dnsName)
        reject { i.manifest.peer(CLIENT) }
    }
    @Test fun rejectsWrongPasswordAndClientRole() {
        reject { CertificateImporter.import(p12,"wrong".toCharArray(),ca,manifest) }
        reject { CertificateImporter.import(File(dir,"server.p12").readBytes(),PASS.toCharArray(),ca,manifest) }
    }
    @Test fun rejectsMismatchedCaAndClientPin() {
        val i = identity()
        reject { identity(manifest.decodeToString().replace(i.manifest.caFingerprint,"0".repeat(64)).toByteArray()) }
        reject { identity(manifest.decodeToString().replace(i.manifest.clientPin,"0".repeat(64)).toByteArray()) }
    }
    @Test fun importFailureReportsExactStageWithoutRawError() {
        fun expect(stage: ImportStage, block: () -> Unit) {
            val failure = runCatching { block() }.exceptionOrNull() as? IdentityImportException
            assertEquals(stage,failure?.stage)
            assertTrue(identityImportDescription(requireNotNull(failure)).contains(stage.name))
        }
        expect(ImportStage.PKCS12_OPEN) {
            CertificateImporter.import(p12,"wrong".toCharArray(),ca,manifest)
        }
        expect(ImportStage.CA_PARSE) {
            CertificateImporter.import(p12,PASS.toCharArray(),byteArrayOf(1),manifest)
        }
        expect(ImportStage.MANIFEST) { identity("{}".toByteArray()) }
        val i = identity()
        expect(ImportStage.CA_PIN) {
            identity(manifest.decodeToString().replace(i.manifest.caFingerprint,"0".repeat(64)).toByteArray())
        }
        expect(ImportStage.CLIENT_PIN) {
            identity(manifest.decodeToString().replace(i.manifest.clientPin,"0".repeat(64)).toByteArray())
        }
        expect(ImportStage.LEAF_VALIDATION) {
            identity(manifest.decodeToString().replace(CLIENT,"33333333-3333-4333-8333-333333333333").toByteArray())
        }
        val redacted = runCatching {
            importStage(ImportStage.READ_P12) { throw java.io.IOException("PRIVATE-PATH") }
        }.exceptionOrNull()
        assertFalse(identityImportDescription(requireNotNull(redacted)).contains("PRIVATE-PATH"))
    }
    @Test fun strictManifest() {
        val m = manifest.decodeToString()
        listOf(m.replace("\"port\":8443","\"port\":8443,\"port\":8443"),
            m.replace("\"port\":8443","\"port\":true"),m.replace("\"port\":8443","\"port\":8443.0"),
            m.replace(HOST,"wrong.test"),m+"{}",m.replace("\"servers\":[","\"extra\":1,\"servers\":["),
            m.replace(SERVER,CLIENT), " ".repeat(MAX_IMPORT_BYTES+1)).forEach { raw ->
            reject { PeerManifestCodec.decode(raw.toByteArray()) }
        }
    }
    @Test fun encryptedEnvelopeRoundTripAndTamper() {
        val i = identity()
        val key = KeyGenerator.getInstance("AES").apply { init(256) }.generateKey()
        val first = IdentityEnvelope.seal(i,key)
        val second = IdentityEnvelope.seal(i,key)
        assertFalse(first.copyOfRange(1,13).contentEquals(second.copyOfRange(1,13)))
        assertEquals(i.manifest,IdentityEnvelope.open(first,key).manifest)
        reject { IdentityEnvelope.open(first.copyOf().apply { this[lastIndex] = (last().toInt() xor 1).toByte() },key) }
        reject { IdentityEnvelope.open(first,KeyGenerator.getInstance("AES").apply { init(256) }.generateKey()) }
        reject { IdentityEnvelope.open(first.copyOf(10),key) }
    }
    @Test fun trustManagerRejectsWrongPinAndRole() {
        val i = identity()
        val cert = serverStore.getCertificate("server") as X509Certificate
        val good = TlsContextFactory.create(i,SERVER)
        good.trustManager.checkServerTrusted(arrayOf(cert),"ECDHE_ECDSA")
        reject { good.trustManager.checkServerTrusted(arrayOf(i.leaf),"ECDHE_ECDSA") }
        val wrong = identity(manifest.decodeToString().replace(i.manifest.peer(SERVER).pin,"0".repeat(64)).toByteArray())
        reject { TlsContextFactory.create(wrong,SERVER).trustManager.checkServerTrusted(arrayOf(cert),"ECDHE_ECDSA") }
    }
    @Test fun matchingPinDoesNotOverrideWrongSan() {
        val i = identity()
        val other = "33333333-3333-4333-8333-333333333333"
        val wrong = identity(manifest.decodeToString().replace(SERVER,other).toByteArray())
        val cert = serverStore.getCertificate("server") as X509Certificate
        assertEquals(i.manifest.peer(SERVER).pin,wrong.manifest.peer(other).pin)
        reject { TlsContextFactory.create(wrong,other).trustManager.checkServerTrusted(arrayOf(cert),"ECDHE_ECDSA") }
    }
    @Test fun matchingPinDoesNotOverrideWrongClientId() {
        reject { identity(manifest.decodeToString().replace(CLIENT,"33333333-3333-4333-8333-333333333333").toByteArray()) }
    }
    private fun serverContext(): SSLContext {
        val km = KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm()).apply { init(serverStore,PASS.toCharArray()) }
        val trust = KeyStore.getInstance(KeyStore.getDefaultType()).apply { load(null,null); setCertificateEntry("ca",CertificateRules.cert(ca)) }
        val tm = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm()).apply { init(trust) }
        return SSLContext.getInstance("TLS").apply { init(km.keyManagers,tm.trustManagers,null) }
    }
    // Echter TLS-Handshake auf Loopback, keine Android-Netzfreigabe und kein WSS.
    private fun handshake(i: LabIdentity, protocol: String, requireClient: Boolean, success: Boolean,
        serverAlpn: String? = null, clientAlpn: String? = null) {
        val server = serverContext().serverSocketFactory.createServerSocket(0,1,InetAddress.getLoopbackAddress()) as SSLServerSocket
        server.enabledProtocols = arrayOf(protocol)
        server.needClientAuth = requireClient
        if(serverAlpn != null) server.sslParameters = server.sslParameters.apply { applicationProtocols = arrayOf(serverAlpn) }
        server.soTimeout = 5000
        val thread = Executors.newSingleThreadExecutor()
        val future = thread.submit<Boolean> {
            try {
                (server.accept() as javax.net.ssl.SSLSocket).use { tls ->
                    tls.soTimeout = 5000; tls.startHandshake()
                    if (requireClient) assertEquals(i.leaf,tls.session.peerCertificates.first())
                    // Erst nach bestätigtem Client-Handshake darf der Client ein Testbyte senden.
                    tls.inputStream.read() == 42
                }
            } catch (_: Exception) { false }
        }
        try {
            var accepted = false
            try {
                Socket(InetAddress.getLoopbackAddress(),server.localPort).use { raw ->
                    TlsContextFactory.create(i,SERVER).authenticate(raw,clientAlpn).use { tls ->
                        assertEquals("TLSv1.3",tls.session.protocol)
                        tls.outputStream.write(42); tls.outputStream.flush(); accepted = true
                    }
                }
            } catch (e: Exception) { if (success) throw e }
            assertEquals(success,accepted)
            assertEquals(success,future.get(10,TimeUnit.SECONDS))
        } finally { server.close(); thread.shutdownNow() }
    }
    @Test fun realMutualTls13() = handshake(identity(),"TLSv1.3",true,true)
    @Test fun mediaAlpnAuthenticatesOnlyMatchingProfile() =
        handshake(identity(),"TLSv1.3",true,true,"babycam-media-lab/1","babycam-media-lab/1")
    @Test fun mediaAlpnRejectsMissingProfileBeforeApplicationData() =
        handshake(identity(),"TLSv1.3",true,false,null,"babycam-media-lab/1")
    @Test fun rejectsTls12() = handshake(identity(),"TLSv1.2",true,false)
    @Test fun rejectsServerWithoutClientAuthentication() = handshake(identity(),"TLSv1.3",false,false)
    @Test fun rejectsWrongPinInHandshake() {
        val i = identity()
        val wrong = identity(manifest.decodeToString().replace(i.manifest.peer(SERVER).pin,"0".repeat(64)).toByteArray())
        handshake(wrong,"TLSv1.3",true,false)
    }
}
