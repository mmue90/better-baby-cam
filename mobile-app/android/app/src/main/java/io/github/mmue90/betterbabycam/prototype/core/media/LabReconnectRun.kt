package io.github.mmue90.betterbabycam.prototype.core.media

import io.github.mmue90.betterbabycam.prototype.core.security.LabIdentity
import io.github.mmue90.betterbabycam.prototype.core.security.LabPeer
import java.net.ConnectException
import java.net.NoRouteToHostException
import java.net.SocketException
import java.net.SocketTimeoutException
import java.io.EOFException
import java.security.cert.X509Certificate
import java.security.cert.CertificateException
import javax.net.ssl.SSLException
import io.github.mmue90.betterbabycam.prototype.core.security.IdentityException

// Nur Labor: fester Gesamttest, maximal drei neue Sitzungen, keine Wiederbelebung
// einer abgelaufenen Freigabe. Kein Fallback auf andere Adressen oder Identitäten.
internal class LabReconnectRun(
    private val clock: () -> Long,
    durationMs: Long,
    overallMs: Long,
) {
    private val duration = durationMs
    private val origin = clock()
    private val absoluteEnd = origin+overallMs
    fun elapsedMs(): Long = clock()-origin
    @Volatile private var stopped = false
    private var measurementEnd: Long? = null
    private var outageEnd: Long? = null
    private var retries = 0
    private data class Binding(val leaf: X509Certificate,val ca: X509Certificate,val clientId: String,val peer: LabPeer)
    private var identity: Binding? = null

    @Synchronized fun bindIdentity(value: LabIdentity,peer: LabPeer) {
        val current = Binding(value.leaf,value.ca,value.manifest.clientId,peer)
        val old = identity
        if(old == null) identity = current
        else if(old != current) throw MediaPreparationException(MediaPrepIssue.IDENTITY)
    }

    @Synchronized fun mediaStarted(): Long {
        val now = clock()
        check(!stopped && now < deadline())
        if(measurementEnd == null) measurementEnd = now+duration
        val end = checkNotNull(measurementEnd)
        check(now+2000L <= end)
        outageEnd = null
        return end
    }

    @Synchronized fun deadline(): Long = minOf(absoluteEnd,outageEnd ?: Long.MAX_VALUE)
    @Synchronized fun hasMedia(): Boolean = measurementEnd != null
    @Synchronized fun retryCount(): Int = retries
    fun stop() { stopped = true }
    fun stopped(): Boolean = stopped

    @Synchronized fun schedule(retryable: Boolean): Long? {
        val end = measurementEnd ?: return null
        if(stopped || !retryable || retries >= 3) return null
        val now = clock()
        if(outageEnd == null) outageEnd = minOf(now+60000L,end-2000L,absoluteEnd)
        val delay = listOf(4000L,5000L,10000L)[retries]
        if(now+delay >= deadline()) return null
        retries++
        return delay
    }
}

internal fun reconnectPreparation(issue: MediaPrepIssue?): Boolean = issue in setOf(
    MediaPrepIssue.WIFI_NONE,MediaPrepIssue.WIFI_SELECTION,MediaPrepIssue.WIFI_CAPABILITIES,
    MediaPrepIssue.LOCAL_ROUTE,MediaPrepIssue.ROUTE_CHANGED,MediaPrepIssue.ICE_DEFAULT_ROUTE_LOST,
    MediaPrepIssue.OTHER_DEFAULT_NETWORK,MediaPrepIssue.CELLULAR,MediaPrepIssue.WIFI_SOCKET,
)

internal fun reconnectMedia(issue: MediaStatsIssue?): Boolean = issue in setOf(
    MediaStatsIssue.PEER_NOT_CONNECTED,MediaStatsIssue.PAIR_NOT_SUCCEEDED,
    MediaStatsIssue.STATS_TIMEOUT,MediaStatsIssue.FIRST_MEDIA_TIMEOUT,
    MediaStatsIssue.VIDEO_FRAME_STALE,MediaStatsIssue.VIDEO_STATS_STALE,
    MediaStatsIssue.MEDIA_STATS_STALE,MediaStatsIssue.AUDIO_PACKETS_STALE,
    MediaStatsIssue.AUDIO_SAMPLES_STALE,
)

internal fun reconnectIo(error: Throwable,authenticated: Boolean): Boolean =
    error is ConnectException || error is NoRouteToHostException || error is SocketTimeoutException ||
        (authenticated && (error is EOFException || error is MediaSignalingEof || error is SocketException))

// Sicherheits-/Protokollfehler haben Vorrang vor einem gleichzeitig ausgelösten Wächter.
internal fun reconnectForbidden(error: Throwable): Boolean = when(error) {
    is SSLException, is CertificateException, is IdentityException,
    is MediaSdpException, is NativeSdpFailure, is SecurityException -> true
    is MediaPreparationException -> !reconnectPreparation(error.issue)
    is MediaStatsException -> !reconnectMedia(error.issue)
    else -> false
}
