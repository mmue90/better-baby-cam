package io.github.mmue90.betterbabycam.prototype.core.media

import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.net.wifi.WifiInfo
import org.webrtc.RTCStats
import java.util.concurrent.atomic.AtomicBoolean

// Begrenzte, rein diagnostische Zeitreihe. Keine Adressen, SSIDs, IDs oder Medien.
internal class MediaNetworkDiagnostics(private val clock: () -> Long, private val origin: Long) {
    private data class Row(val at: Long, val value: String)
    private val rows = ArrayDeque<Row>()
    var record: ((String) -> Unit)? = null
    private var lastRtc: Long? = null
    private var frozen = false
    private var end: Long? = null
    private var lastAp: String? = null
    private var changes = 0
    private var wifiStatus: String? = null
    private var transitions = 0
    private val stopped = AtomicBoolean(false)
    private var worker: Thread? = null
    private var callback: ConnectivityManager.NetworkCallback? = null
    private var manager: ConnectivityManager? = null

    @Synchronized fun event(value: String) {
        if(frozen) return
        val now = clock()
        if(value.startsWith("rtc ")) {
            if(lastRtc == null || now-checkNotNull(lastRtc) >= 500) {
                record?.invoke(value)
                lastRtc = now
            }
        } else if(value != "rtc_requested") record?.invoke(value)
        while(rows.isNotEmpty() && (now-rows.first().at > 30000L || rows.size >= 384))
            rows.removeFirst()
        rows.addLast(Row(now,value))
    }

    private fun number(value: Any?): String = (value as? Number)?.let {
        val n = it.toDouble()
        if(n.isFinite()) n.toString() else null
    } ?: "?"

    fun stats(stats: Map<String,RTCStats>,sink: Long,requestMs: Long,lastAliveAge: Long?,recovering: Boolean) {
        val videoFields = listOf("packetsReceived","bytesReceived","packetsLost","framesReceived",
            "framesDecoded","framesDropped","keyFramesDecoded","framesAssembledFromMultiplePackets",
            "totalDecodeTime","totalAssemblyTime","jitterBufferDelay","jitterBufferEmittedCount",
            "nackCount","pliCount","firCount","freezeCount","totalFreezesDuration","jitter","packetsDiscarded","pauseCount")
        val audioFields = listOf("packetsReceived","bytesReceived","packetsLost","totalSamplesReceived",
            "concealedSamples","jitterBufferDelay","jitterBufferEmittedCount","jitter")
        fun stream(mime: String,fields: List<String>): String {
            val matching = stats.values.filter { it.type == "inbound-rtp" &&
                (stats[it.members["codecId"] as? String]?.members?.get("mimeType") as? String)
                    .equals(mime,true) }
            val item = matching.singleOrNull()
            return "count=${matching.size} " + fields.joinToString(" ") { "$it=${number(item?.members?.get(it))}" }
        }
        val pairs = stats.values.filter { it.type == "transport" }
            .mapNotNull { stats[it.members["selectedCandidatePairId"] as? String] }
            .distinctBy { it.id }
        val pair = pairs.singleOrNull()?.takeIf { it.type == "candidate-pair" }
        val fields = listOf("packetsReceived","bytesReceived","packetsSent","bytesSent",
            "requestsSent","responsesReceived","consentRequestsSent","currentRoundTripTime",
            "totalRoundTripTime","availableIncomingBitrate","packetsDiscardedOnSend")
        val state = (pair?.members?.get("state") as? String)?.takeIf {
            it in setOf("frozen","waiting","in-progress","failed","succeeded")
        } ?: "?"
        event("rtc request_ms=$requestMs alive_age_ms=${lastAliveAge ?: "?"} rechecking=$recovering sink=$sink video[${stream("video/H264",videoFields)}] " +
            "audio[${stream("audio/opus",audioFields)}] pair[count=${pairs.size} state=$state " +
            fields.joinToString(" ") { "$it=${number(pair?.members?.get(it))}" } + "]")
    }

    @Synchronized internal fun wifiSample(status: String,ap: String?,rssi: Int?,frequency: Int?,
                                         tx: Int?,rx: Int?,defaultWifi: Boolean) {
        if(frozen) return
        val safeAp = ap?.takeIf { it.matches(Regex("(?i)[0-9a-f]{2}(:[0-9a-f]{2}){5}")) &&
            it != "02:00:00:00:00:00" && it != "00:00:00:00:00:00" }
        if(safeAp != null) {
            if(lastAp != null && lastAp != safeAp) changes++
            lastAp = safeAp
        }
        if(wifiStatus != null && wifiStatus != status) transitions++
        wifiStatus = status
        event("wifi status=$status default=$defaultWifi rssi_dbm=${rssi ?: "?"} " +
            "frequency_mhz=${frequency ?: "?"} tx_mbit_s=${tx ?: "?"} rx_mbit_s=${rx ?: "?"} " +
            "ap_visible=${safeAp != null} ap_changes=$changes transitions=$transitions")
    }

    @Suppress("DEPRECATION")
    fun startWifi(cm: ConnectivityManager,wifi: Network) {
        val observer = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: Network) {
                if(network == wifi) event("wifi_callback available")
            }
            override fun onLost(network: Network) {
                if(network == wifi) event("wifi_callback lost")
            }
        }
        runCatching {
            cm.registerNetworkCallback(NetworkRequest.Builder()
                .addTransportType(NetworkCapabilities.TRANSPORT_WIFI).build(),observer)
            manager = cm
            callback = observer
        }.onFailure { event("wifi_callback unavailable") }
        worker = Thread({
            while(!stopped.get()) {
                runCatching {
                    val caps = cm.getNetworkCapabilities(wifi)
                    val info = caps?.transportInfo as? WifiInfo
                    val status = when {
                        caps == null -> "unavailable"
                        !caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) -> "not_wifi"
                        else -> "connected"
                    }
                    wifiSample(status,info?.bssid,info?.rssi?.takeIf { it in -126..0 },
                        info?.frequency?.takeIf { it > 0 },
                        info?.txLinkSpeedMbps?.takeIf { it >= 0 },
                        info?.rxLinkSpeedMbps?.takeIf { it >= 0 },cm.activeNetwork == wifi)
                }.onFailure { event("wifi unavailable") }
                try { Thread.sleep(1000) } catch (_: InterruptedException) { break }
            }
        },"babycam-wifi-diagnostics").apply { isDaemon = true; start() }
    }

    fun finish() {
        synchronized(this) {
            if(frozen) return
            end = clock()
            frozen = true
            lastAp = null
            stopped.set(true)
            worker?.interrupt()
            worker = null
        }
        callback?.let { observer -> runCatching { manager?.unregisterNetworkCallback(observer) } }
        callback = null
        manager = null
    }

    @Synchronized fun text(): String = if(rows.isEmpty()) "" else buildString {
        val now = end ?: clock()
        appendLine("Netzwerk-/RTP-Zeitreihe (letzte 30 s; ? = nicht verfügbar)")
        rows.filter { now-it.at <= 30000L }.forEach {
            appendLine("t=${it.at-origin}ms ${it.value}")
        }
    }
}
