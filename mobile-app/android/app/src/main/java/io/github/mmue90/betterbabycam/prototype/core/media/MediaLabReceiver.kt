package io.github.mmue90.betterbabycam.prototype.core.media

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioManager
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.os.SystemClock
import io.github.mmue90.betterbabycam.prototype.core.network.LocalAddress
import io.github.mmue90.betterbabycam.prototype.core.network.NetworkSelector
import io.github.mmue90.betterbabycam.prototype.core.security.IdentityStore
import io.github.mmue90.betterbabycam.prototype.core.security.TlsContextFactory
import org.webrtc.AudioTrack
import org.webrtc.DefaultVideoDecoderFactory
import org.webrtc.EglBase
import org.webrtc.IceCandidate
import org.webrtc.MediaConstraints
import org.webrtc.PeerConnection
import org.webrtc.PeerConnectionFactory
import org.webrtc.RTCStatsReport
import org.webrtc.SdpObserver
import org.webrtc.SessionDescription
import org.webrtc.VideoDecoderFactory
import org.webrtc.VideoTrack
import org.webrtc.VideoSink
import org.webrtc.audio.JavaAudioDeviceModule
import java.util.concurrent.atomic.AtomicLong
import java.net.DatagramSocket
import java.net.InetSocketAddress
import java.net.Socket
import javax.net.ssl.SSLSocket
import java.util.concurrent.CountDownLatch
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference

// Nur sichtbarer, beaufsichtigter synthetischer Test. Keine Produktfreigabe,
// kein Medienmitschnitt, keine Kameratracks, keine externe ICE-Infrastruktur.
private class AnswerTimeout : IllegalStateException()
internal class MediaCleanupException : IllegalStateException("Native Bereinigung nicht bestätigt")

internal class MediaLabReceiver(
    private val context: Context,
    private val preview: LabVideoPreview? = null,
    private val realMedia: Boolean = false,
    private val profile: MediaLabProfile = MediaLabProfile.QUICK,
    private val report: MediaLabReport,
    private val reconnect: LabReconnectRun? = null,
    private val reduced: Boolean = false,
    private val eventSession: String? = null,
    private val standby: Boolean = false,
) {
    init {
        require(!realMedia || preview != null)
        require(realMedia || profile == MediaLabProfile.QUICK)
    }
    private val stageLabel = if(standby) "I4.6" else if(eventSession != null) "I4.5" else if(realMedia) "D10c" else if(preview == null) "A3b" else "A3c"
    private val cancelled = AtomicBoolean(false)
    private val userCancellation = MediaLabCancellation()
    private val stopDeadline = AtomicLong(Long.MAX_VALUE)
    private val recheckDeadline = AtomicLong(Long.MAX_VALUE)
    fun requestUserCancellation() {
        // Vor der geprüften Medienphase ist STOP/DONE nicht garantiert zulässig.
        if(userCancellation.request() == MediaLabCancellation.Request.EARLY)
            runCatching { socket.get()?.close() }
    }
    @Volatile private var finalAudioDiagnostic: String? = null
    fun finalAudioSummary(): String? = finalAudioDiagnostic
    var retryableFailure = false
        private set
    private val socket = AtomicReference<Socket?>(null)
    private val stopReason = AtomicReference<WebRtcReceiverProbe.StopReason?>(null)
    fun cancel(reason: WebRtcReceiverProbe.StopReason = WebRtcReceiverProbe.StopReason.USER) {
        val first = stopReason.compareAndSet(null,reason)
        cancelled.set(true)
        preview?.closeGate()
        runCatching { socket.get()?.close() }
        if(first) report.event("cancel_requested=$reason")
    }

    @Suppress("DEPRECATION")
    fun run(serverId: String, address: String, trace: IceTrace, progress: (String) -> Unit): String {
        userCancellation.checkPreparation()
        val ip = mediaPrepare(MediaPrepIssue.ADDRESS) { LocalAddress.parse(address) }
        val selector = NetworkSelector(context)
        val cm = context.getSystemService(ConnectivityManager::class.java)
        val wifi = mediaPrepare(MediaPrepIssue.WIFI_SELECTION) { selector.wifiNetwork() }
        val route = mediaPrepare(MediaPrepIssue.LOCAL_ROUTE) { selector.select(ip) }
        // Variante B der Geräteprüfung: native Enumeration ohne Adaptermaske,
        // nur solange WLAN als Standardnetz bestätigt ist. Kein fremder Kandidat
        // wird veröffentlicht. Native Socketbindung ist noch nicht nachgewiesen.
        val useUnfilteredIce = cm.activeNetwork == wifi
        // Bei fehlendem Standardnetz bleibt die bisherige restriktive Variante.
        // Direkte Route, SDP-/Paarprüfung und Netzüberwachung bleiben erforderlich.
        fun isolationIssue(): MediaPrepIssue? {
            val active = cm.activeNetwork
            val default = when(active) {
                null -> MediaDefaultNetwork.NONE
                wifi -> MediaDefaultNetwork.WIFI
                else -> MediaDefaultNetwork.OTHER
            }
            // Mobilfunk im Hintergrund ist bei WLAN als Standardnetz zulässig.
            // VPN/Ethernet und weitere Internet-Netze bleiben für dieses Laborprofil gesperrt.
            val competitors = cm.allNetworks.filter { it != wifi }.map { n ->
                val caps = cm.getNetworkCapabilities(n)
                when {
                    caps == null -> MediaPrepIssue.NETWORK_UNKNOWN
                    caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN) -> MediaPrepIssue.VPN
                    caps.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET) -> MediaPrepIssue.ETHERNET
                    caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) &&
                        !caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) -> MediaPrepIssue.CELLULAR
                    caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET) -> MediaPrepIssue.OTHER_INTERNET
                    else -> null
                }
            }.filterNotNull()
            return mediaIsolationIssue(route.stillValid(),default,competitors,useUnfilteredIce)
        }
        val end = if(standby) Long.MAX_VALUE else SystemClock.elapsedRealtime()+profile.overallMs
        fun checkSafety() {
            preview?.checkFreshness()
            check(!cancelled.get()) { "Abgebrochen" }
            val now = SystemClock.elapsedRealtime()
            if(now >= stopDeadline.get()) throw MediaStopTimeout()
            if(now >= recheckDeadline.get()) throw MediaStatsException(MediaStatsIssue.PAIR_NOT_SUCCEEDED)
            if(now >= minOf(end,reconnect?.deadline() ?: Long.MAX_VALUE))
                throw java.util.concurrent.TimeoutException()
            isolationIssue()?.let { throw MediaPreparationException(it) }
        }
        fun checkRun() {
            checkSafety()
            userCancellation.checkPreparation()
        }
        checkRun()
        val identity = mediaPrepare(MediaPrepIssue.IDENTITY) {
            checkNotNull(IdentityStore(context).load())
        }
        val tlsContext = mediaPrepare(MediaPrepIssue.TLS_CONTEXT) { TlsContextFactory.create(identity,serverId) }
        reconnect?.bindIdentity(identity,tlsContext.peer)
        val raw = mediaPrepare(MediaPrepIssue.WIFI_SOCKET) { route.socket() }
        socket.set(raw)
        val finished = AtomicBoolean(false)
        val guardIssue = AtomicReference<MediaPrepIssue?>(null)
        val guardMediaIssue = AtomicReference<MediaStatsIssue?>(null)
        val guardFailure = AtomicReference<Throwable?>(null)
        val guard = Thread({
            while (!finished.get()) {
                if(cancelled.get()) break
                val failure = runCatching { checkSafety() }.exceptionOrNull()
                if (failure != null) {
                    guardFailure.compareAndSet(null,failure)
                    report.event("Wächterabbruch: " + when(failure) {
                        is MediaPreparationException -> failure.issue.name
                        is MediaStatsException -> failure.issue.name
                        else -> failure.javaClass.simpleName
                    })
                    if(failure is MediaPreparationException) guardIssue.compareAndSet(null,failure.issue)
                    if(failure is MediaStatsException) guardMediaIssue.compareAndSet(null,failure.issue)
                    cancel(WebRtcReceiverProbe.StopReason.GUARD)
                    break
                }
                try { Thread.sleep(200) } catch (_: InterruptedException) { break }
            }
        },"babycam-media-guard").apply { isDaemon = true; start() }
        var egl: EglBase? = null
        var factory: PeerConnectionFactory? = null
        var peer: PeerConnection? = null
        var tlsSocket: SSLSocket? = null
        val receiverTracks = AttemptReceiverTracks<VideoTrack,AudioTrack>()
        val decoded = AtomicLong(0)
        val iceCallbacks = AtomicLong(0)
        var udpProbePassed = false
        var candidateCounts: IceCandidateCounts? = null
        var candidateDiagnostic = ""
        val attemptResults = mutableListOf<String>()
        var answerDeadline = Long.MAX_VALUE
        var sdpDiagnostic = ""
        var mediaDiagnostic = "Noch kein RTCStats-Report."
        var performanceDiagnostic = ""
        var readyAt = 0L
        var aliveCount = 0
        var lastAlive = 0L
        var mediaMissing = ""
        var rateDiagnostic = ""
        var mediaPhase = false
        var userFinishing = false
        var playback = LabAudioPlayback()
        val audioManager = context.getSystemService(AudioManager::class.java)
        if(realMedia) report.runtime.pollAudio(audioManager,true)
        // A3b zählt nur. A3c gibt Frames ausschließlich nach frischer Prüfung
        // an den nativen Renderer weiter; keine appseitige Kopie/Aufzeichnung.
        val previewSink = preview?.frameReceiver()
        val sink = VideoSink { frame ->
            decoded.incrementAndGet()
            previewSink?.invoke(frame)
        }
        var phase = "mTLS"
        var cleanupFailed = false
        fun disposeAttempt() {
            val oldTrack = receiverTracks.current?.video
            val oldPeer = peer.also { peer = null }
            val oldFactory = factory.also { factory = null }
            val oldEgl = egl.also { egl = null }
            try { oldTrack?.removeSink(sink) } catch (_: Exception) { cleanupFailed = true }
            try { oldPeer?.dispose() } catch (_: Exception) { cleanupFailed = true }
            try { oldFactory?.dispose() } catch (_: Exception) { cleanupFailed = true }
            try { oldEgl?.release() } catch (_: Exception) { cleanupFailed = true }
            if(cleanupFailed) throw MediaCleanupException()
            receiverTracks.resetAfterCleanup()
        }
        try {
            checkRun()
            progress("$stageLabel: authentifiziere Labor-Sender …")
            val port = tlsContext.peer.port + if (eventSession == null) 0 else 1
            raw.connect(InetSocketAddress(ip,port),5000)
            val tls = tlsContext.authenticate(raw,when {
                standby -> "babycam-event-lab/2"
                eventSession != null -> "babycam-event-lab/1"
                realMedia -> REAL_MEDIA_LAB_ALPN
                else -> MEDIA_LAB_ALPN
            })
            tlsSocket = tls
            eventSession?.let {
                require(realMedia && java.util.UUID.fromString(it).toString() == it)
                tls.outputStream.write(it.toByteArray(Charsets.US_ASCII))
                tls.outputStream.flush()
            }
            report.event("mTLS / ALPN bestätigt")
            if(realMedia) runCatching { report.network.startWifi(cm,wifi) }
            tls.soTimeout = 10000
            val local = checkNotNull(tls.localAddress.hostAddress)
            val localIp = LocalAddress.parse(local)
            checkRun()
            phase = "ICE-UDP-Lokaltest"
            // Prüft nur die lokale Socket-Erzeugung und WLAN-Bindung; sendet keine Daten.
            DatagramSocket(null).use { udp ->
                udp.bind(InetSocketAddress(localIp,0))
                wifi.bindSocket(udp)
            }
            udpProbePassed = true
            checkRun()
            // EGL vorbereiten, während der Pi noch lokale ICE-Kandidaten sammelt.
            val warmContext = if(standby) preview?.initialize() else null
            phase = "Offer"
            val offer = checkNotNull(MediaLabSignaling.read(tls.inputStream,"offer",::checkRun))
            // Pi wartet 30 s auf die Answer. Lokales Budget kürzer halten,
            // damit der einmalige Wiederholungsversuch die Frist nicht verlängert.
            answerDeadline = SystemClock.elapsedRealtime()+A3B_ANSWER_BUDGET_MS
            phase = "SDP-Offer-Prüfung"
            if(standby) report.event("offer_received")
            MediaLabSignaling.validateSdp(offer,address,"sendonly")
            if(realMedia) sdpDiagnostic = "H264-Offer: " + h264ProfileDiagnostic(offer)
            progress("$stageLabel: authentifiziertes Offer, ICE/DTLS …")
            fun waitFor(predicate: () -> Boolean,ms: Long) {
                val deadline = minOf(SystemClock.elapsedRealtime()+ms,answerDeadline)
                while (!predicate()) {
                    checkRun()
                    if(SystemClock.elapsedRealtime() >= deadline) throw AnswerTimeout()
                    Thread.sleep(50)
                }
                checkRun()
                if(SystemClock.elapsedRealtime() >= answerDeadline) throw AnswerTimeout()
            }
            phase = "Renderer-Vorbereitung"
            val previewContext = warmContext ?: preview?.initialize()
            checkRun()
            fun prepareAnswer(): Pair<PeerConnection,String> {
                phase = "Native Empfängerinitialisierung"
                val attemptEgl = if(previewContext == null) EglBase.create() else null
                egl = attemptEgl
                val decoderContext = previewContext ?: checkNotNull(attemptEgl).eglBaseContext
                val decoderFactory: VideoDecoderFactory = if(realMedia) {
                    phase = "H264-Decoder-Level-4-Prüfung"
                    val offered = h264ProfileDiagnostic(offer)
                    sdpDiagnostic = "H264-Offer: $offered"
                    if(!isConstrainedBaselineLevel4(offered))
                        throw NativeSdpFailure("REAL_H264_OFFER_NOT_LEVEL4")
                    val selection = selectRealH264Decoder(decoderContext)
                    sdpDiagnostic += "; " + selection.diagnostic
                    val realFactory = selection.factory
                        ?: throw NativeSdpFailure("REAL_H264_LEVEL4_NO_QUALIFIED_DECODER")
                    sdpDiagnostic += "; Decoder-Angebot: " +
                        realFactory.supportedCodecs.joinToString(",") { it.params["profile-level-id"] ?: "keines" }
                    realFactory
                } else DefaultVideoDecoderFactory(decoderContext)
                val audioState = LabAudioPlayback { message ->
                    if(realMedia) report.runtime.event(message)
                }
                playback = audioState
                // Empfang über den normalen Medien-Lautstärkeregler statt
                // der standardmäßigen WebRTC-Sprachanruf-Audioattribute.
                val adm = JavaAudioDeviceModule.builder(context)
                    .setAudioAttributes(AudioAttributes.Builder()
                        .setUsage(AudioAttributes.USAGE_MEDIA)
                        .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build())
                    .setAudioTrackStateCallback(audioState)
                    .setAudioTrackErrorCallback(audioState)
                    .createAudioDeviceModule()
                val attemptFactory = try {
                    adm.setMicrophoneMute(true)
                    adm.setSpeakerMute(false)
                    PeerConnectionFactory.builder()
                        .setOptions(PeerConnectionFactory.Options().apply {
                            networkIgnoreMask = mediaLabIceIgnoreMask(useUnfilteredIce)
                            disableNetworkMonitor = false
                        })
                        .setAudioDeviceModule(adm)
                        .setVideoDecoderFactory(decoderFactory)
                        .createPeerConnectionFactory().also { factory = it }
                } finally {
                    // Factory besitzt die native Referenz; eigene Referenz freigeben.
                    adm.release()
                }
                factory = attemptFactory
                val config = PeerConnection.RTCConfiguration(emptyList()).apply {
                    sdpSemantics = PeerConnection.SdpSemantics.UNIFIED_PLAN
                    bundlePolicy = PeerConnection.BundlePolicy.MAXBUNDLE
                    iceTransportsType = PeerConnection.IceTransportsType.ALL
                    tcpCandidatePolicy = PeerConnection.TcpCandidatePolicy.DISABLED
                    disableIPv6OnWifi = true
                    maxIPv6Networks = 0
                }
                if (realMedia) {
                    val original = config.audioJitterBufferMaxPackets
                    val limit = av2PacketLimit(original, reduced, profile.seconds.toLong())
                    if (reduced) config.audioJitterBufferMaxPackets = limit
                    report.runtime.event("AV2 mode=${if (reduced) "B" else "A"} " +
                        "default_packets=$original max_packets=$limit fast=${config.audioJitterBufferFastAccelerate}")
                }
                val diagnosticAttempt = if(realMedia) report.ice.beginAttempt() else 0
                val observer = object : PeerConnection.Observer by WebRtcReceiverProbe.EmptyObserver() {
                    override fun onIceConnectionChange(state: PeerConnection.IceConnectionState) {
                        if(realMedia) report.ice.state(diagnosticAttempt,"ice",state.name)
                        if(realMedia) report.trace("ice=${state.name}")
                    }
                    override fun onConnectionChange(state: PeerConnection.PeerConnectionState) {
                        if(realMedia) report.ice.state(diagnosticAttempt,"peer",state.name)
                        if(realMedia) report.trace("peer=${state.name}")
                    }
                    override fun onIceGatheringChange(state: PeerConnection.IceGatheringState) {
                        if(realMedia) report.ice.state(diagnosticAttempt,"gathering",state.name)
                        if(realMedia) report.trace("gathering=${state.name}")
                    }
                    override fun onSignalingChange(state: PeerConnection.SignalingState) {
                        if(realMedia) report.ice.state(diagnosticAttempt,"signaling",state.name)
                        if(realMedia) report.trace("signaling=${state.name}")
                    }
                    override fun onIceConnectionReceivingChange(receiving: Boolean) {
                        if(realMedia) report.ice.state(diagnosticAttempt,"receiving",receiving.toString())
                        if(realMedia) report.trace("receiving=${receiving.toString()}")
                    }
                    override fun onIceCandidate(candidate: IceCandidate) {
                        // Nur Anzahl, niemals Adressen oder ICE-Zugangsdaten speichern/protokollieren.
                        iceCallbacks.incrementAndGet()
                    }
                }
                val connection = checkNotNull(attemptFactory.createPeerConnection(config,observer))
                peer = connection
                fun setDescription(description: SessionDescription,remote: Boolean) {
                    val done = CountDownLatch(1)
                    val success = AtomicBoolean(false)
                    val failure = AtomicReference<String?>(null)
                    val observer = object : SdpObserver {
                        override fun onCreateSuccess(sdp: SessionDescription) = Unit
                        override fun onCreateFailure(error: String) = Unit
                        override fun onSetSuccess() { success.set(true); done.countDown() }
                        override fun onSetFailure(error: String) {
                            failure.set(nativeSdpReason(error)); done.countDown()
                        }
                    }
                    if(remote) connection.setRemoteDescription(observer,description)
                    else connection.setLocalDescription(observer,description)
                    waitFor({ done.count == 0L },8000)
                    if(!success.get()) throw NativeSdpFailure("SET_" + (failure.get() ?: "UNKNOWN"))
                }
                phase = "SDP-Audioaufnahme deaktivieren"
                connection.setAudioRecording(false)
                connection.setAudioPlayout(true)
                phase = "SDP-Remote-Offer setzen"
                setDescription(SessionDescription(SessionDescription.Type.OFFER,offer),true)
                phase = "SDP-Video-Track"
                val tracks = receiverTracks.capture(realMedia,
                    read = { connection.receivers.mapNotNull { it.track() } },
                    video = { it as? VideoTrack },
                    audio = { it as? AudioTrack })
                if(standby) tracks.audio?.setVolume(0.0)
                tracks.video.addSink(sink)
                if(realMedia) report.runtime.event("receiver_tracks_bound video=1 audio=1")
                phase = "SDP-Answer erzeugen"
                val answer = AtomicReference<SessionDescription?>()
                val createFailure = AtomicReference<String?>(null)
                val done = CountDownLatch(1)
                connection.createAnswer(object : SdpObserver {
                    override fun onCreateSuccess(sdp: SessionDescription) { answer.set(sdp); done.countDown() }
                    override fun onCreateFailure(error: String) {
                        createFailure.set(nativeSdpReason(error)); done.countDown()
                    }
                    override fun onSetSuccess() = Unit
                    override fun onSetFailure(error: String) = Unit
                },MediaConstraints())
                waitFor({ done.count == 0L },8000)
                val createdAnswer = answer.getAndSet(null)
                    ?: throw NativeSdpFailure("CREATE_" + (createFailure.get() ?: "NO_ANSWER"))
                if(realMedia) {
                    phase = "SDP-H264-Level-Prüfung"
                    val answered = h264ProfileDiagnostic(createdAnswer.description)
                    sdpDiagnostic += "; H264-Answer: $answered"
                    if(!isConstrainedBaselineLevel4(answered))
                        throw NativeSdpFailure("REAL_H264_ANSWER_NOT_LEVEL4")
                }
                phase = "SDP-Local-Answer setzen"
                setDescription(createdAnswer,false)
                phase = "ICE-Gathering"
                if(standby) report.event("ice_gathering")
                waitFor({ connection.iceGatheringState() == PeerConnection.IceGatheringState.COMPLETE },10000)
                phase = "SDP-Answer-Prüfung"
                val localSdp = checkNotNull(connection.localDescription).description
                val gatheredCounts = countLocalIceCandidates(localSdp,setOf(local))
                candidateCounts = gatheredCounts
                candidateDiagnostic = describeIceCandidates(localSdp,local)
                // Nur die lokale Antwort projizieren und ihr BUNDLE-Default-Ziel
                // aus einem echten WLAN-Kandidaten ableiten. Remote-Offer und
                // abschließende strikte SDP-/RTCStats-Prüfungen bleiben unverändert.
                val published = MediaLabSignaling.localWlanAnswer(localSdp,local)
                if(realMedia && !isConstrainedBaselineLevel4(h264ProfileDiagnostic(published)))
                    throw NativeSdpFailure("REAL_H264_PUBLISHED_ANSWER_NOT_LEVEL4")
                checkRun()
                if(SystemClock.elapsedRealtime() >= answerDeadline) throw AnswerTimeout()
                return connection to published
            }
            var attempt = 1
            var prepared: Pair<PeerConnection,String>
            while(true) {
                try {
                    prepared = prepareAnswer()
                    attemptResults.add("Versuch $attempt: $candidateDiagnostic")
                    break
                } catch(e: MediaSdpException) {
                    attemptResults.add("Versuch $attempt: ${e.issue.name}; $candidateDiagnostic")
                    checkRun()
                    if(!mayRetryLocalIce(attempt,e.issue,answerDeadline-SystemClock.elapsedRealtime())) throw e
                    // Noch keine Answer gesendet. Alten nativen Peer vollständig
                    // freigeben, dann dasselbe authentifizierte Offer neu bearbeiten.
                    disposeAttempt()
                    checkRun()
                    attempt++
                    decoded.set(0)
                    iceCallbacks.set(0)
                    candidateCounts = null
                    candidateDiagnostic = ""
                    progress("$stageLabel: WLAN-ICE-Kandidaten fehlen, einmalige Wiederholung …")
                }
            }
            val (connection,published) = prepared
            val gatheredCounts = checkNotNull(candidateCounts)
            val publishedCounts = countLocalIceCandidates(published,setOf(local))
            checkRun()
            if(SystemClock.elapsedRealtime() >= answerDeadline) throw AnswerTimeout()
            phase = "SDP-Answer senden"
            if(standby) report.event("answer_send")
            MediaLabSignaling.write(tls.outputStream,"answer",published)
            answerDeadline = Long.MAX_VALUE
            phase = "ICE/DTLS"
            waitFor({ connection.connectionState() == PeerConnection.PeerConnectionState.CONNECTED },15000)
            mediaPhase = true
            val recheck = IceRecheck { SystemClock.elapsedRealtime() }
            var readySent = false
            var latestObservation: IceObservation? = null
            var recovering = false
            var audioMutedForRecheck = false
            var recoveryPath: IcePath? = null
            var captured = false
            val remoteAudio = if(realMedia) checkNotNull(receiverTracks.current?.audio) else null
            if(standby) remoteAudio?.setVolume(0.0)
            fun readStats(limitMs: Long = 3000): Map<String,org.webrtc.RTCStats> {
                checkRun()
                val beforeState = connection.connectionState()
                if(realMedia) report.ice.polledPeer(beforeState.name)
                if(beforeState!=PeerConnection.PeerConnectionState.CONNECTED)
                    throw MediaStatsException(MediaStatsIssue.PEER_NOT_CONNECTED)
                val report = AtomicReference<RTCStatsReport?>()
                val statsRequestedAt = SystemClock.elapsedRealtime()
                if(realMedia) this@MediaLabReceiver.report.network.event("rtc_requested")
                val received = CountDownLatch(1)
                connection.getStats {
                    report.set(it)
                    received.countDown()
                }
                val deadline = SystemClock.elapsedRealtime()+limitMs
                while(report.get()==null) {
                    checkRun()
                    if(SystemClock.elapsedRealtime()>=deadline)
                        throw MediaStatsException(MediaStatsIssue.STATS_TIMEOUT)
                    received.await(50,java.util.concurrent.TimeUnit.MILLISECONDS)
                }
                checkRun()
                val values = checkNotNull(report.get()).statsMap
                if(standby) this@MediaLabReceiver.report.videoPackets = values.values
                    .filter { it.type == "inbound-rtp" &&
                        (values[it.members["codecId"] as? String]?.members?.get("mimeType") as? String)
                            .equals("video/H264",true) }
                    .sumOf { (it.members["packetsReceived"] as? Number)?.toLong() ?: 0L }
                mediaDiagnostic = MediaProgress.diagnostic(values)
                captured = false
                if(realMedia) {
                    runCatching {
                        this@MediaLabReceiver.report.network.stats(values,decoded.get(),
                            SystemClock.elapsedRealtime()-statsRequestedAt,
                            (SystemClock.elapsedRealtime()-lastAlive).takeIf { lastAlive > 0 },recovering)
                    }
                    performanceDiagnostic = MediaProgress.performanceDiagnostic(values)
                    this@MediaLabReceiver.report.runtime.pollAudio(audioManager)
                    runCatching {
                        this@MediaLabReceiver.report.runtime.av(
                            values.filterValues {
                                it.type == "inbound-rtp" || it.type == "media-playout"
                            }.mapValues { (_,stat) ->
                                if (stat.type == "media-playout") {
                                    return@mapValues stat.members + ("kind" to "playout")
                                }
                                val fields = stat.members + ("reportMs" to stat.timestampUs / 1000.0)
                                val mime = values[fields["codecId"] as? String]?.members?.get("mimeType") as? String
                                if(fields["kind"] == null && fields["mediaType"] == null && mime != null)
                                    fields + ("kind" to mime.substringBefore('/').lowercase())
                                else fields
                            }, decoded.get(),preview?.renderProgress())
                    }
                    // Vor der strikten Paarprüfung erfassen, auch wenn sie gleich fehlschlägt.
                    captured = runCatching { this@MediaLabReceiver.report.ice.observe(values,local,address) }.isSuccess
                }
                val afterState = connection.connectionState()
                if(realMedia) this@MediaLabReceiver.report.ice.polledPeer(afterState.name)
                if(afterState!=PeerConnection.PeerConnectionState.CONNECTED)
                    throw MediaStatsException(MediaStatsIssue.PEER_NOT_CONNECTED)
                latestObservation = if(realMedia) IceObservation.read(values,local,address) else null
                return values
            }
            fun strict(values: Map<String,org.webrtc.RTCStats>): MediaProgress {
                val checked = MediaProgress.from(values,local,address)
                if(captured) report.ice.markValidated()
                return checked
            }
            fun stats(): MediaProgress {
                var values = readStats()
                val checked = try {
                    strict(values)
                } catch(e: MediaStatsException) {
                    if(!realMedia || !readySent || recovering || e.issue != MediaStatsIssue.PAIR_NOT_SUCCEEDED ||
                        !recheck.begin(latestObservation)) throw e
                    // Nur noch streng geprüfte Medien dürfen die Freigabe verlängern.
                    recheckDeadline.set(SystemClock.elapsedRealtime()+recheck.remaining())
                    recoveryPath = checkNotNull(latestObservation).path
                    preview?.setIceRechecking(true)
                    recovering = true
                    remoteAudio?.setVolume(0.0)
                    audioMutedForRecheck = true
                    report.runtime.event("ice_recheck_started")
                    val recheckStart = SystemClock.elapsedRealtime()
                    var attempts = 0
                    while(true) {
                        checkRun()
                        val remaining = recheck.remaining()
                        if(remaining <= 0) throw MediaStatsException(MediaStatsIssue.PAIR_NOT_SUCCEEDED)
                        val delay = if(standby) recheck.delay(attempts) else IceRecheck.INTERVAL_MS
                        attempts++
                        Thread.sleep(minOf(delay,remaining))
                        if(recheck.remaining() <= 0) throw MediaStatsException(MediaStatsIssue.PAIR_NOT_SUCCEEDED)
                        values = readStats(recheck.remaining())
                        if(!recheck.inspect(latestObservation)) continue
                        val result = strict(values)
                        recheck.complete(checkNotNull(latestObservation))
                        if(standby) report.trace("ice_recheck attempts=$attempts " +
                            "elapsed_ms=${SystemClock.elapsedRealtime()-recheckStart}")
                        report.runtime.event("ice_recheck_validated")
                        // Erst nach dem nächsten vollständigen Mediencheck sichtbar/hörbar.
                        return result
                    }
                    @Suppress("UNREACHABLE_CODE")
                    throw e
                }
                if(recovering && (latestObservation?.eligible != true || latestObservation?.path != recoveryPath))
                    throw MediaStatsException(MediaStatsIssue.PAIR_NOT_SUCCEEDED)
                if(realMedia) recheck.remember(latestObservation)
                return checked
            }
            fun resumeCheckedMedia(progressConfirmed: Boolean) {
                if(!recovering) return
                checkRun()
                if(!progressConfirmed || preview?.videoDelayed() == true) return
                playback.check()
                if(audioMutedForRecheck) remoteAudio?.setVolume(1.0)
                checkRun()
                audioMutedForRecheck = false
                recovering = false
                recoveryPath = null
                recheckDeadline.set(Long.MAX_VALUE)
                preview?.setIceRechecking(false)
                report.runtime.event("ice_recheck_media_resumed")
            }
            if(realMedia) {
                phase = "Geprüfte Direktverbindung / READY"
                // Vor realen Medien die ausgewählte DTLS-/Host-ICE-Verbindung prüfen.
                val readyDeadline = SystemClock.elapsedRealtime()+5000
                while(true) {
                    try {
                        stats()
                        break
                    } catch(e: MediaStatsException) {
                        if(e.issue !in listOf(MediaStatsIssue.NO_SELECTED_PAIR,MediaStatsIssue.PAIR_MISSING,
                            MediaStatsIssue.DTLS_NOT_CONNECTED,MediaStatsIssue.PAIR_NOT_SUCCEEDED) ||
                            SystemClock.elapsedRealtime() >= readyDeadline) throw e
                        Thread.sleep(100)
                    }
                }
                checkRun()
                MediaLabSignaling.write(tls.outputStream,profile.ready)
                lastAlive = SystemClock.elapsedRealtime()
                readySent = true
                report.network.event("ready_sent")
                readyAt = SystemClock.elapsedRealtime()
                if(standby) report.event("READY Bereitschaft · Host-ICE und DTLS geprüft")
                else report.event("READY ${profile.seconds}s; direktes Host-ICE-Paar und DTLS geprüft")
            }
            if(standby) {
                phase = "I4.6 Bereitschaft"
                val audio = checkNotNull(remoteAudio)
                tls.soTimeout = 200
                val monitor = StandbyMonitor(checkNotNull(preview),report)
                return monitor.run(tls,decoded,::checkRun,{
                    val sample = stats()
                    if(recovering) {
                        // Die neue Pfadprüfung öffnet selbst keine Audioausgabe.
                        audioMutedForRecheck = false
                        recovering = false
                        recoveryPath = null
                        recheckDeadline.set(Long.MAX_VALUE)
                        checkNotNull(preview).setIceRechecking(false)
                        monitor.rechecked()
                    }
                    sample
                }) { audio.setVolume(it) }
            }
            fun alive() {
                if(!realMedia || recovering || preview?.videoDelayed() == true) return
                val now = SystemClock.elapsedRealtime()
                if(now-lastAlive >= 1000L) {
                    checkRun()
                    report.network.event("alive_write_started")
                    MediaLabSignaling.write(tls.outputStream,"alive")
                    report.network.event("alive_write_completed")
                    aliveCount++
                    lastAlive = now
                }
            }
            phase = "Medienstart"
            val firstDeadline = SystemClock.elapsedRealtime()+8000
            var initial = stats()
            while(true) {
                alive()
                val missing = initial.missing(decoded.get())
                mediaMissing = missing.joinToString(", ")
                if(eventSession != null) report.event(
                    "startup_ms=${SystemClock.elapsedRealtime()-readyAt} missing=[$mediaMissing] " +
                    "frames=${initial.frames} sink=${decoded.get()} audio_packets=${initial.audioPackets} " +
                    "samples=${initial.samples} alive=$aliveCount $mediaDiagnostic"
                )
                if(missing.isEmpty()) {
                    resumeCheckedMedia(true)
                    break
                }
                if(SystemClock.elapsedRealtime()>=firstDeadline)
                    throw MediaStatsException(MediaStatsIssue.FIRST_MEDIA_TIMEOUT)
                Thread.sleep(250); initial = stats()
            }
            phase = "Medienmessung"
            // Erst der erste vollständige, strikt geprüfte RTCStats-Report
            // mit beiden Medienpfaden darf die A3c-Vorschau freigeben.
            if(preview != null) {
                playback.check()
                preview.begin(initial)
            }
            userCancellation.enterMedia()
            val started = SystemClock.elapsedRealtime()
            val measurementEnd = reconnect?.mediaStarted() ?: (started+profile.durationMs)
            if(realMedia) report.event("Medienfreigabe dieser Sitzung bestätigt")
            val sinkStart = decoded.get()
            var last = initial
            var lastAt = started
            var lastSink = sinkStart
            report.event("Medienmessung gestartet; $sdpDiagnostic")
            report.sample(initial,sinkStart,mediaDiagnostic,performanceDiagnostic,true)
            while (SystemClock.elapsedRealtime() < measurementEnd && !userCancellation.requested()) {
                Thread.sleep(if(preview == null) 1000L else 500L)
                checkRun()
                if(userCancellation.requested()) break
                val next = stats()
                next.checkAfter(last)
                if(preview != null) {
                    playback.check()
                    preview.observeStats(next)
                }
                resumeCheckedMedia(next.frames > last.frames && next.samples > last.samples &&
                    next.audioPackets > last.audioPackets)
                last = next
                lastAt = SystemClock.elapsedRealtime()
                lastSink = decoded.get()
                alive()
                report.sample(last,lastSink,mediaDiagnostic,performanceDiagnostic)
                if(realMedia) preview?.captureFreshness()
                progress("$stageLabel: ${(profile.durationMs-(measurementEnd-lastAt)).coerceAtLeast(0L)/1000}/${profile.seconds} s · " +
                    "${if(realMedia) "realer" else "synthetischer"} Empfang · " +
                    "${last.frames-initial.frames} Bilder · ${last.samples-initial.samples} Audiosamples")
            }
            checkRun()
            if(recovering) throw MediaStatsException(MediaStatsIssue.PAIR_NOT_SUCCEEDED)
            if(realMedia && preview?.videoDelayed() == true)
                throw MediaStatsException(MediaStatsIssue.VIDEO_FRAME_STALE)
            userFinishing = userCancellation.beginFinish()
            if(userFinishing) {
                // Keine 15-s-Erfolgsmeldung für einen verkürzten Test. Echte
                // Medienfehler vor dem Abschluss weiterhin auswerten.
                if(connection.connectionState()!=PeerConnection.PeerConnectionState.CONNECTED)
                    throw MediaStatsException(MediaStatsIssue.PEER_NOT_CONNECTED)
                playback.check()
                preview?.checkFreshness()
                preview?.closeGate()
                report.sample(last,lastSink,mediaDiagnostic,performanceDiagnostic,true)
                report.event("Benutzerabbruch; STOP/DONE")
                phase = "Benutzerabbruch / Sender-Cleanup"
                progress("$stageLabel: Abbruch angefordert · Sender-Cleanup …")
                // Der Wächter schließt auch einen blockierenden Schreib-/Lesepfad.
                stopDeadline.set(SystemClock.elapsedRealtime()+5000L)
                tls.soTimeout = 5000
                MediaLabSignaling.stopAndAwaitDone(tls.inputStream,tls.outputStream,::checkSafety)
                stopDeadline.set(Long.MAX_VALUE)
                if(realMedia) report.ice.terminal("USER_STOP_DONE",
                    (SystemClock.elapsedRealtime()-lastAlive).takeIf { lastAlive > 0 })
                return "$stageLabel abgebrochen: Benutzerabbruch; Sender-Cleanup bestätigt. Keine reale Überwachung." +
                    "\nICE-Versuche: " + attemptResults.joinToString(" | ") +
                    "\n$mediaDiagnostic; Video-Sink=${decoded.get()}."
            }
            val elapsed = (lastAt-started)/1000.0
            val fps = (last.frames-initial.frames)/elapsed
            val audioRate = (last.samples-initial.samples)/elapsed
            val sinkFps = (lastSink-sinkStart)/elapsed
            val packetsPerSecond = (last.audioPackets-initial.audioPackets)/elapsed
            phase = "Medienraten"
            val rates = MediaRates(fps,sinkFps,audioRate,packetsPerSecond)
            rateDiagnostic = rates.summary()
            report.sample(last,lastSink,mediaDiagnostic,performanceDiagnostic,true)
            report.event(rateDiagnostic)
            rates.check()
            phase = "Audioausgabe"
            playback.check()
            val audioDiagnostic = playback.summary(audioManager)
            preview?.checkFreshness()
            val renderDiagnostic = preview?.completeMeasurement()
            // Kein Standbild nach der Messung oder während des Cleanup.
            preview?.closeGate()
            phase = "Sender-Cleanup"
            if(realMedia) report.network.event("stop_write_started")
            MediaLabSignaling.write(tls.outputStream,"stop")
            MediaLabSignaling.read(tls.inputStream,"done",::checkRun)
            report.event("DONE; Sender-Cleanup bestätigt")
            if(realMedia) report.ice.terminal("NORMAL_DONE",
                (SystemClock.elapsedRealtime()-lastAlive).takeIf { lastAlive > 0 })
            val completion = if((reconnect?.retryCount() ?: 0) > 0)
                "$stageLabel: Restmessung erfolgreich" else "$stageLabel: ${profile.seconds}-s-Labortest erfolgreich"
            return "$completion · %.1f Bilder/s · %.0f Audiosamples/s · direktes Host-ICE-Paar bestätigt. Hörbarkeit separat prüfen.".format(java.util.Locale.GERMANY,fps,audioRate) +
                "\nICE: ${publishedCounts.wifiUdp} von ${gatheredCounts.total} WLAN-UDP-Host-Kandidaten veröffentlicht; Versuch $attempt." +
                "\n$audioDiagnostic" + (renderDiagnostic?.let { "\n$it" } ?: "")
        } catch (e: Exception) {
            preview?.closeGate()
            val issue = guardIssue.get() ?: (e as? MediaPreparationException)?.issue
            val mediaIssue = guardMediaIssue.get() ?: (e as? MediaStatsException)?.issue
            val actual = guardFailure.get() ?: e
            retryableFailure = realMedia && reconnect?.hasMedia() == true && !userCancellation.stopping() &&
                !userFinishing && !reconnectForbidden(e) && !reconnectForbidden(actual) &&
                (reconnectPreparation(issue) || reconnectMedia(mediaIssue) ||
                    (issue == null && mediaIssue == null && reconnectIo(actual,tlsSocket != null)))
            val reason = mediaIssue?.name ?: issue?.name ?: when {
                actual is MediaSdpException -> actual.issue.name
                actual is NativeSdpFailure -> actual.code
                actual is AnswerTimeout -> "SDP_ANSWER_TIMEOUT"
                actual is MediaSignalingEof -> "SIGNALING_EOF"
                actual is java.util.concurrent.TimeoutException -> "OVERALL_TIMEOUT"
                stopReason.get() != null -> "CANCEL_${stopReason.get()}"
                actual is java.net.SocketTimeoutException -> "SOCKET_TIMEOUT"
                actual is javax.net.ssl.SSLHandshakeException -> "TLS_HANDSHAKE"
                actual is java.io.EOFException -> "SIGNALING_EOF"
                else -> actual.javaClass.simpleName
            }
            val sinceReady = if(readyAt > 0) SystemClock.elapsedRealtime()-readyAt else -1L
            report.event("Abbruchphase: $phase; $reason cause=${actual.javaClass.simpleName} " +
                "cancel=${stopReason.get()} ready_ms=$sinceReady alive=$aliveCount " +
                "sink=${decoded.get()} missing=[$mediaMissing] retry=$retryableFailure")
            if(realMedia) report.network.event("terminal $reason")
            if(realMedia) report.ice.terminal(reason,
                (SystemClock.elapsedRealtime()-lastAlive).takeIf { lastAlive > 0 })
            return if(issue != null) {
                val label = if(preview == null) "abgebrochen" else "fehlgeschlagen"
                "$stageLabel $label: " + issue.message()
            } else if(mediaIssue == null && !cancelled.get() && guardFailure.get() == null &&
                userCancellation.early() && (e is MediaEarlyAbort || e is java.io.IOException)) {
                "$stageLabel abgebrochen: Benutzerabbruch vor Medienmessung; Sender-Cleanup nicht bestätigt."
            } else if(userFinishing && mediaIssue == null) {
                val detail = if(actual is MediaStopTimeout || e is java.net.SocketTimeoutException)
                    "STOP/DONE-Frist" else actual.javaClass.simpleName
                "$stageLabel fehlgeschlagen: $phase ($detail); Sender-Cleanup nicht bestätigt."
            } else if(cancelled.get() && mediaIssue == null && preview == null) {
                "$stageLabel abgebrochen (Netzwechsel, Frist oder Stop)."
            } else
                    "$stageLabel fehlgeschlagen: $phase ($reason)." + (if(sdpDiagnostic.isNotEmpty()) "\n$sdpDiagnostic" else "") +
                        (if(e is MediaSdpException && phase == "SDP-Answer-Prüfung")
                            " ICE-Callbacks: ${iceCallbacks.get()}; UDP-Lokaltest: " +
                                (if(udpProbePassed) "OK" else "nicht bestätigt") +
                                "; ohne Adaptermaske: " + (if(useUnfilteredIce) "ja." else "nein.") +
                                (candidateCounts?.let { "\nSDP-Kandidaten: ${it.total}; passende WLAN-UDP-Host: ${it.wifiUdp}." } ?: "") +
                                "\nNative ICE-Diagnose (alle Versuche): " + trace.summary()
                            else "") + (if(attemptResults.isNotEmpty())
                            "\nICE-Versuche: " + attemptResults.joinToString(" | ") else "") + (if(mediaPhase)
                            "\n$mediaDiagnostic; Video-Sink=${decoded.get()}." +
                                (if(mediaMissing.isNotEmpty()) "\nNoch fehlend: $mediaMissing." else "") +
                                (if(rateDiagnostic.isNotEmpty()) "\n$rateDiagnostic." else "") +
                                "\n" + playback.summary(audioManager)
                            else "") + " Keine reale Überwachung."
        } finally {
            preview?.closeGate()
            finished.set(true); guard.interrupt()
            if(realMedia) runCatching { report.network.finish() }
            runCatching { socket.getAndSet(null)?.close() }
            runCatching { tlsSocket?.close() }
            try {
                // Der alte Wächter darf keine neue Vorschau-Sitzung schließen.
                guard.join(1000)
                val guardStopped = !guard.isAlive
                disposeAttempt()
                if(!guardStopped) throw MediaCleanupException()
                if(realMedia) report.runtime.event("peer_factory_cleanup=confirmed")
            } catch(e: Exception) {
                if(realMedia) report.runtime.event("peer_factory_cleanup=unverified")
                throw e
            } finally {
                if(realMedia) report.runtime.pollAudio(audioManager,true)
                finalAudioDiagnostic = playback.summary(audioManager)
            }
        }
    }
}
