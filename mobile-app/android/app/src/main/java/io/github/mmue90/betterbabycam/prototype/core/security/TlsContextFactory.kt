package io.github.mmue90.betterbabycam.prototype.core.security

import java.net.Socket
import java.security.KeyStore
import java.security.SecureRandom
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import javax.net.ssl.KeyManagerFactory
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLSession
import javax.net.ssl.SSLSocket
import javax.net.ssl.TrustManager
import javax.net.ssl.TrustManagerFactory
import javax.net.ssl.X509TrustManager

// Der Pin und der exakte DNS-SAN werden bereits im TrustManager geprüft, nicht erst nach dem Upgrade.
internal class PinnedTrustManager(
    private val delegate: X509TrustManager, private val ca: X509Certificate, private val peer: LabPeer,
) : X509TrustManager {
    override fun getAcceptedIssuers(): Array<X509Certificate> = delegate.acceptedIssuers
    override fun checkClientTrusted(chain: Array<out X509Certificate>?, authType: String?) {
        throw CertificateException("Client-Rolle hier nicht zulässig.")
    }
    override fun checkServerTrusted(chain: Array<out X509Certificate>?, authType: String?) {
        try {
            if (chain == null || chain.size !in 1..2 || (chain.size == 2 && chain[1] != ca))
                throw CertificateException("Ungültige Labor-Kette.")
            delegate.checkServerTrusted(chain,authType)
            CertificateRules.leaf(chain[0],ca,true,peer.id,peer.pin)
        } catch (_: Exception) { throw CertificateException("Serverauthentifizierung fehlgeschlagen.") }
    }
}
internal class LabTlsContext internal constructor(
    private val context: SSLContext, private val identity: LabIdentity, val peer: LabPeer,
    val trustManager: X509TrustManager,
) {
    // Ausschließlich bereits verbundene, vom zukünftigen WLAN-Adapter ausgewählte Sockets.
    // Kein DNS, kein direkter Socket-Aufbau und keine HTTP-Nachricht in Abschnitt 2.
    private fun wrapConnectedSocket(socket: Socket, alpn: String?): SSLSocket {
        requireIdentity(socket.isConnected && !socket.isClosed)
        val tls = context.socketFactory.createSocket(socket,peer.dnsName,peer.port,true) as SSLSocket
        try {
            tls.useClientMode = true
            tls.enabledProtocols = arrayOf("TLSv1.3")
            tls.sslParameters = tls.sslParameters.apply { endpointIdentificationAlgorithm = "HTTPS"; if (alpn != null) applicationProtocols = arrayOf(alpn) }
            requireIdentity(tls.enabledProtocols.contentEquals(arrayOf("TLSv1.3")))
            return tls
        } catch (e: Exception) { tls.close(); throw e }
    }
    // MUSS nach dem Handshake und vor WebSocket-Upgrade/Anwendungsdaten erfolgen.
    fun verifySession(session: SSLSession) {
        try {
            requireIdentity(session.protocol == "TLSv1.3" && session.peerHost == peer.dnsName)
            val cert = session.peerCertificates.first() as X509Certificate
            CertificateRules.leaf(cert,identity.ca,true,peer.id,peer.pin)
            val local = session.localCertificates?.firstOrNull() as? X509Certificate
            requireIdentity(local != null && local == identity.leaf,"Server hat Client-Zertifikat nicht angefordert.")
        } catch (_: Exception) { throw CertificateException("mTLS-Sitzung nicht bestätigt.") }
    }
    // Für jeden Verbindungsversuch neuen Kontext erzeugen; keine alten TLS-Sitzungen übernehmen.
    // Synchroner Handshake nur auf I/O-Thread; Abschnitt 3 muss zusätzlich die Gesamtfrist
    // per Socket-Abbruch durchsetzen und erst danach Open an SessionSupervisor melden.
    fun authenticate(socket: Socket, alpn: String? = null): SSLSocket {
        val tls = wrapConnectedSocket(socket,alpn)
        try {
            tls.soTimeout = 5000
            tls.startHandshake()
            verifySession(tls.session)
            requireIdentity(alpn == null || tls.applicationProtocol == alpn)
            return tls
        } catch (e: Exception) { tls.close(); throw e }
    }
}
internal object TlsContextFactory {
    fun create(identity: LabIdentity, serverId: String): LabTlsContext {
        val validated = CertificateImporter.validate(identity)
        val peer = validated.manifest.peer(serverId)
        val trustStore = KeyStore.getInstance(KeyStore.getDefaultType()).apply {
            load(null,null); setCertificateEntry("lab-ca",validated.ca)
        }
        val delegate = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm()).run {
            init(trustStore); trustManagers.filterIsInstance<X509TrustManager>().single()
        }
        val trust = PinnedTrustManager(delegate,validated.ca,peer)
        val random = SecureRandom()
        val password = CharArray(32) { ('a'.code + random.nextInt(26)).toChar() } // Nur im RAM.
        try {
            val keys = KeyStore.getInstance("PKCS12").apply {
                load(null,null)
                setKeyEntry("lab-client",validated.privateKey,password,arrayOf(validated.leaf,validated.ca))
            }
            val km = KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm()).run {
                init(keys,password); keyManagers
            }
            val ssl = SSLContext.getInstance("TLSv1.3")
            ssl.init(km,arrayOf<TrustManager>(trust),SecureRandom())
            return LabTlsContext(ssl,validated,peer,trust)
        } finally { password.fill('\u0000') }
    }
}
