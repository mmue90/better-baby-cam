package io.github.mmue90.betterbabycam.prototype.core.media

import android.content.Context
import android.net.ConnectivityManager
import android.os.SystemClock
import io.github.mmue90.betterbabycam.prototype.core.network.LocalAddress
import io.github.mmue90.betterbabycam.prototype.core.network.NetworkSelector
import org.webrtc.DefaultVideoDecoderFactory
import org.webrtc.EglBase
import org.webrtc.IceCandidate
import org.webrtc.MediaConstraints
import org.webrtc.MediaStreamTrack
import org.webrtc.PeerConnection
import org.webrtc.PeerConnectionFactory
import org.webrtc.RtpTransceiver
import org.webrtc.SdpObserver
import org.webrtc.SessionDescription
import java.util.concurrent.CountDownLatch
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicLong
import java.util.concurrent.atomic.AtomicReference

internal data class IceCandidateCounts(val total: Int,val wifiUdp: Int)

internal fun countLocalIceCandidates(sdp: String,wifiAddresses: Set<String>): IceCandidateCounts {
    require(sdp.length <= 65536)
    val candidates = sdp.lineSequence().filter { it.startsWith("a=candidate:") }.toList()
    val wifiUdp = candidates.count { line ->
        val f = line.trimEnd('\r').split(Regex("\\s+"))
        f.size >= 8 && f[1] == "1" && f[2].equals("udp",true) && f[4] in wifiAddresses &&
            (f[5].toIntOrNull() ?: 0) in 1..65535 && f[6] == "typ" && f[7] == "host"
    }
    return IceCandidateCounts(candidates.size,wifiUdp)
}

// Diagnose ohne Remote-Peer, STUN/TURN oder SDP-Übermittlung.
// Die weniger restriktiven Varianten sind ausschließlich hier zulässig.
internal class LocalIceProbe(private val context: Context) {
    private val cancelled = AtomicBoolean(false)
    val isCancelled: Boolean get() = cancelled.get()
    fun cancel() { cancelled.set(true) }

    fun run(progress: (String) -> Unit): String {
        val selector = NetworkSelector(context)
        val cm = context.getSystemService(ConnectivityManager::class.java)
        val wifi = selector.wifiNetwork()
        fun addresses(): Set<String> = cm.getLinkProperties(wifi)?.linkAddresses.orEmpty()
            .mapNotNull { it.address.hostAddress }
            .filter { runCatching { LocalAddress.parse(it) }.isSuccess }.toSet()
        val local = addresses()
        val end = SystemClock.elapsedRealtime()+60000
        fun checkRun() {
            check(!cancelled.get() && SystemClock.elapsedRealtime() < end)
            check(cm.activeNetwork == wifi && selector.wifiNetwork() == wifi && local.isNotEmpty() && addresses() == local)
        }
        checkRun()
        val variants = listOf(
            Triple("A – A3b-Maske + Monitor",mediaIceIgnoreMask(true),false),
            Triple("B – ohne Maske + Monitor",0,false),
            Triple("C – ohne Maske, ohne Monitor",0,true),
        )
        val results = mutableListOf<String>()
        for((label,mask,noMonitor) in variants) {
            checkRun()
            progress("Lokale ICE-Diagnose: $label …")
            val trace = NativeIceDiagnostics.begin()
            val callbacks = AtomicLong(0)
            var egl: EglBase? = null
            var factory: PeerConnectionFactory? = null
            var peer: PeerConnection? = null
            var cleaned = true
            var outcome: String
            var phase = "Factory"
            try {
                egl = EglBase.create()
                factory = PeerConnectionFactory.builder().setOptions(PeerConnectionFactory.Options().apply {
                    networkIgnoreMask = mask
                    disableNetworkMonitor = noMonitor
                }).setVideoDecoderFactory(DefaultVideoDecoderFactory(egl.eglBaseContext))
                    .createPeerConnectionFactory()
                val config = PeerConnection.RTCConfiguration(emptyList()).apply {
                    sdpSemantics = PeerConnection.SdpSemantics.UNIFIED_PLAN
                    bundlePolicy = PeerConnection.BundlePolicy.MAXBUNDLE
                    iceTransportsType = PeerConnection.IceTransportsType.ALL
                    tcpCandidatePolicy = PeerConnection.TcpCandidatePolicy.DISABLED
                    disableIPv6OnWifi = true
                    maxIPv6Networks = 0
                }
                val observer = object : PeerConnection.Observer by WebRtcReceiverProbe.EmptyObserver() {
                    override fun onIceCandidate(candidate: IceCandidate) { callbacks.incrementAndGet() }
                }
                val connection = checkNotNull(factory.createPeerConnection(config,observer))
                peer = connection
                connection.setAudioRecording(false)
                val direction = RtpTransceiver.RtpTransceiverInit(RtpTransceiver.RtpTransceiverDirection.RECV_ONLY)
                checkNotNull(connection.addTransceiver(MediaStreamTrack.MediaType.MEDIA_TYPE_VIDEO,direction))
                checkNotNull(connection.addTransceiver(MediaStreamTrack.MediaType.MEDIA_TYPE_AUDIO,direction))
                fun waitFor(predicate: () -> Boolean,ms: Long) {
                    val deadline = SystemClock.elapsedRealtime()+ms
                    while(!predicate()) {
                        checkRun()
                        check(SystemClock.elapsedRealtime()<deadline)
                        Thread.sleep(50)
                    }
                    checkRun()
                }
                phase = "Offer"
                val offer = AtomicReference<SessionDescription?>()
                val created = CountDownLatch(1)
                connection.createOffer(object : SdpObserver {
                    override fun onCreateSuccess(sdp: SessionDescription) { offer.set(sdp); created.countDown() }
                    override fun onCreateFailure(error: String) { created.countDown() }
                    override fun onSetSuccess() = Unit
                    override fun onSetFailure(error: String) = Unit
                },MediaConstraints())
                waitFor({ created.count == 0L },5000)
                val description = checkNotNull(offer.getAndSet(null))
                phase = "Local-Offer"
                val set = CountDownLatch(1)
                val success = AtomicBoolean(false)
                connection.setLocalDescription(object : SdpObserver {
                    override fun onCreateSuccess(sdp: SessionDescription) = Unit
                    override fun onCreateFailure(error: String) = Unit
                    override fun onSetSuccess() { success.set(true); set.countDown() }
                    override fun onSetFailure(error: String) { set.countDown() }
                },description)
                waitFor({ set.count == 0L },5000)
                check(success.get())
                phase = "Gathering"
                waitFor({ connection.iceGatheringState() == PeerConnection.IceGatheringState.COMPLETE },8000)
                val counts = countLocalIceCandidates(checkNotNull(connection.localDescription).description,local)
                outcome = "Callbacks=${callbacks.get()}, SDP=${counts.total}, WLAN-UDP-Host=${counts.wifiUdp}"
            } catch(e: Exception) {
                // Keine SDP, Kandidaten oder nativen Rohfehler ausgeben.
                outcome = "$phase (${e.javaClass.simpleName}), Callbacks=${callbacks.get()}"
            } finally {
                try { peer?.dispose() } catch(_: Exception) { cleaned = false }
                try { factory?.dispose() } catch(_: Exception) { cleaned = false }
                try { egl?.release() } catch(_: Exception) { cleaned = false }
                NativeIceDiagnostics.end(trace)
                if(!cleaned) throw MediaCleanupException()
            }
            checkRun()
            results.add("$label: $outcome\n${trace.summary()}")
        }
        return "Lokale ICE-Diagnose (kein Medienempfang):\n"+results.joinToString("\n\n")
    }
}
