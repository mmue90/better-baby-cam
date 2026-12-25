package io.github.mmue90.betterbabycam.prototype.core.media

import android.content.Context
import org.webrtc.DataChannel
import org.webrtc.DefaultVideoDecoderFactory
import org.webrtc.EglBase
import org.webrtc.IceCandidate
import org.webrtc.Logging
import org.webrtc.MediaConstraints
import org.webrtc.MediaStream
import org.webrtc.MediaStreamTrack
import org.webrtc.PeerConnection
import org.webrtc.PeerConnectionFactory
import org.webrtc.RtpReceiver
import org.webrtc.RtpTransceiver
import org.webrtc.SdpObserver
import org.webrtc.SessionDescription
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference

// Native Empfängerbasis; nur explizit und bei gestoppter Überwachung.
// A3a bleibt lokal; A3b nutzt ausschließlich das getrennte synthetische Medienprofil.
internal object WebRtcReceiverProbe {
    enum class StopReason { USER, DIALOG, PAGE, BACKGROUND, CONTROL, GUARD }
    private val busy = AtomicBoolean(false)
    private var initialized = false
    @Volatile private var media: MediaLabReceiver? = null
    @Volatile private var iceProbe: LocalIceProbe? = null
    private val mediaLock = Any()
    private var reconnectRun: LabReconnectRun? = null
    val mediaRunning: Boolean get() = media != null || iceProbe != null
    fun cancelMedia(reason: StopReason = StopReason.USER) {
        synchronized(mediaLock) {
            reconnectRun?.stop()
            media?.cancel(reason)
            iceProbe?.cancel()
        }
    }
    fun requestUserMediaCancellation() {
        synchronized(mediaLock) {
            reconnectRun?.stop()
            media?.requestUserCancellation()
        }
    }
    fun startIceDiagnostics(context: Context): Boolean {
        if(!busy.compareAndSet(false,true)) return false
        val probe = LocalIceProbe(context.applicationContext)
        iceProbe = probe
        result = "Lokale ICE-Netzwerkdiagnose läuft …"
        Thread({
            var reusable = false
            try {
                initialize(context.applicationContext)
                result = probe.run { result = it }
                reusable = true
            } catch(_: MediaCleanupException) {
                result = "ICE-Diagnose: native Bereinigung nicht bestätigt. App neu starten."
            } catch(e: Exception) {
                result = if(probe.isCancelled) "ICE-Diagnose abgebrochen." else
                    "ICE-Diagnose fehlgeschlagen (${e.javaClass.simpleName}). WLAN und Netzwerkberechtigung prüfen."
                reusable = initialized
            } catch(_: LinkageError) {
                result = "Native Bibliothek nicht verfügbar. App neu starten."
            } finally { iceProbe = null; if(reusable) busy.set(false) }
        },"babycam-ice-diagnostics").apply { isDaemon = true; start() }
        return true
    }
    @Volatile private var activeRuntimeDiagnostics: MediaRuntimeDiagnostics? = null

    fun noteMediaLifecycle(event: String) {
        if(event in setOf("activity_start","activity_resume","activity_pause","activity_stop",
                "dialog_dismiss","dialog_focus_gained","dialog_focus_lost"))
            activeRuntimeDiagnostics?.event(event)
    }

    @Volatile var lastMediaReport: String? = null
        private set
    fun startMedia(context: Context,serverId: String,address: String,preview: LabVideoPreview? = null,
                   realMedia: Boolean = false,profile: MediaLabProfile = MediaLabProfile.QUICK,
                   reduced: Boolean = false,eventSession: String? = null): Boolean {
        require(!reduced || (realMedia && profile.seconds.toLong() == 60L))
        require(!realMedia || preview != null)
        require(realMedia || profile == MediaLabProfile.QUICK)
        if(!busy.compareAndSet(false,true)) return false
        val standby = eventSession != null && EventPlayback.standbyServer == serverId
        val stage = if(standby) "I4.6" else if(eventSession != null) "I4.5" else if(realMedia) "D10c" else if(preview == null) "A3b" else "A3c"
        val plan = if(realMedia && !standby) LabReconnectRun(
            { android.os.SystemClock.elapsedRealtime() },profile.durationMs,profile.overallMs
        ) else null
        var report = MediaLabReport(stage,profile)
        var receiver = MediaLabReceiver(context.applicationContext,preview,realMedia,profile,report,plan,reduced,eventSession,standby)
        fun attachReport() {
            if(realMedia) {
                activeRuntimeDiagnostics = report.runtime
                preview?.attachDiagnostics(report.runtime)
                report.runtime.event("lab_session_started")
            }
        }
        attachReport()
        val previous = if(eventSession != null) lastMediaReport else null
        lastMediaReport = previous
        synchronized(mediaLock) {
            reconnectRun = plan
            media = receiver
        }
        result = "$stage startet …"
        Thread({
            var reusable = false
            val attempts = ArrayList<String>()
            try {
                initialize(context.applicationContext)
                while(true) {
                    val attemptStart = plan?.elapsedMs()
                    var nativeCleanupConfirmed = true
                    var transientPreparation = false
                    try {
                        val trace = NativeIceDiagnostics.begin()
                        try { result = receiver.run(serverId,address,trace) { result = it } }
                        finally { NativeIceDiagnostics.end(trace) }
                        reusable = true
                    } catch(_: MediaCleanupException) {
                        nativeCleanupConfirmed = false
                        reusable = false
                        result = "$stage: native Bereinigung nicht bestätigt. App neu starten."
                    } catch(_: MediaEarlyAbort) {
                        result = "$stage abgebrochen: Benutzerabbruch vor Medienmessung; Sender-Cleanup nicht bestätigt."
                        reusable = initialized
                    } catch(e: MediaPreparationException) {
                        result = "$stage: Vorbereitung fehlgeschlagen " + e.issue.message()
                        transientPreparation = reconnectPreparation(e.issue)
                        reusable = initialized
                    } catch(e: Exception) {
                        nativeCleanupConfirmed = false
                        reusable = false
                        result = "$stage: Vorbereitung fehlgeschlagen [UNKNOWN] (${e.javaClass.simpleName}). App neu starten."
                    } catch(_: LinkageError) {
                        nativeCleanupConfirmed = false
                        reusable = false
                        result = "Native Bibliothek nicht verfügbar. App neu starten."
                    } finally {
                        try { preview?.release(nativeCleanupConfirmed) } catch(_: Exception) {
                            if(realMedia) report.runtime.event("renderer_egl_cleanup=unverified")
                            reusable = false
                            result = "$stage: Renderer-Bereinigung nicht bestätigt. App neu starten."
                        }
                        receiver.finalAudioSummary()?.let { audio ->
                            result = result.lines().filterNot { it.startsWith("Audioausgabe:") }.joinToString("\n") + "\n" + audio
                        }
                        report.finish(result)
                        if(realMedia) report.runtime.event("lab_session_finished")
                        val timing = if(attemptStart != null && plan != null)
                            "$stage RUN attempt_start_ms=$attemptStart attempt_end_ms=${plan.elapsedMs()}\n" else ""
                        val summary = timing + report.text()
                        attempts.add(summary)
                        report.trace("attempt_end\n$summary")
                    }
                    val delay = if(reusable && nativeCleanupConfirmed)
                        plan?.schedule(receiver.retryableFailure || transientPreparation) else null
                    if(delay == null) break
                    val count = checkNotNull(plan).retryCount()
                    val prior = result
                    result = "$stage: Verbindung verloren – keine Überwachung. Wiederverbindung $count/3."
                    checkNotNull(preview).reconnectWarning(count)
                    val wake = android.os.SystemClock.elapsedRealtime()+delay
                    while(!plan.stopped() && android.os.SystemClock.elapsedRealtime() < wake &&
                        android.os.SystemClock.elapsedRealtime() < plan.deadline()) Thread.sleep(100)
                    if(plan.stopped() || android.os.SystemClock.elapsedRealtime() >= plan.deadline()) {
                        result = if(plan.stopped()) "$stage abgebrochen: Wiederverbindung beendet." else prior
                        break
                    }
                    preview.prepareReconnect()
                    // UI-Abbruch und Veröffentlichung des neuen Empfängers sind serialisiert.
                    val next = synchronized(mediaLock) {
                        if(plan.stopped()) false else {
                            report = MediaLabReport(stage,profile)
                            attachReport()
                            report.event("Neue authentifizierte Sitzung; Wiederverbindung $count/3")
                            receiver = MediaLabReceiver(context.applicationContext,preview,realMedia,profile,report,plan,reduced,eventSession)
                            media = receiver
                            true
                        }
                    }
                    if(!next) {
                        preview.release()
                        result = "$stage abgebrochen: Wiederverbindung beendet."
                        break
                    }
                }
            } catch(_: MediaCleanupException) {
                reusable = false
                result = "$stage: native Bereinigung nicht bestätigt. App neu starten."
            } catch(_: Exception) {
                // Kein neuer Versuch bei ungeklärtem Zustand der Vorschau.
                reusable = false
                preview?.closeGate()
                result = "$stage: Wiederverbindungssteuerung fehlgeschlagen. App neu starten."
            } catch(_: LinkageError) {
                reusable = false
                preview?.closeGate()
                result = "Native Bibliothek nicht verfügbar. App neu starten."
            } finally {
                report.trace("session_end")
                val count = plan?.retryCount() ?: 0
                if(count > 0 && result.startsWith("$stage: Restmessung erfolgreich"))
                    result = "$stage: Test mit Unterbrechung beendet; Wiederverbindung erfolgreich. Kein unterbrechungsfreier Dauertest.\n$result"
                val currentReport = if(attempts.size <= 1 && count == 0) attempts.firstOrNull() ?: result else buildString {
                    appendLine("$stage Wiederverbindung · Versuche=${attempts.size} · Wiederholungen=$count · uninterrupted=false")
                    appendLine(result)
                    attempts.forEachIndexed { index,text ->
                        appendLine("\n$stage SESSION attempt=${index+1}")
                        appendLine(text)
                    }
                }
                lastMediaReport = if(previous == null) currentReport else {
                    val separator = "\n--- Ereignisbericht ---\n"
                    (listOf(currentReport) + previous.split(separator).take(9))
                        .joinToString(separator).take(2_000_000)
                }
                activeRuntimeDiagnostics = null
                preview?.finishResult(result)
                if(standby) android.os.Handler(android.os.Looper.getMainLooper()).post {
                    if(EventPlayback.standbyServer == serverId)
                        android.widget.Toast.makeText(context.applicationContext,
                            "I4.6 · Medientransport unterbrochen. Bereitschaft verloren.",
                            android.widget.Toast.LENGTH_LONG).show()
                }
                synchronized(mediaLock) {
                    media = null
                    reconnectRun = null
                    if(reusable) busy.set(false)
                }
            }
        },"babycam-media-receiver").apply { isDaemon = true; start() }
        return true
    }

    private fun initialize(context: Context) {
        if(!initialized) {
            PeerConnectionFactory.initialize(PeerConnectionFactory.InitializationOptions.builder(context)
                .setEnableInternalTracer(false)
                // Bibliotheksmeldungen unmittelbar auf feste Zähler reduzieren, nie Rohtext speichern.
                .setInjectableLogger({ message, _, _ -> NativeIceDiagnostics.record(message) },Logging.Severity.LS_INFO)
                .createInitializationOptions())
            initialized = true
        }
    }
    val running: Boolean get() = busy.get()
    @Volatile var result: String = "Noch nicht ausgeführt. Kein Medienempfang."
        private set
    fun start(context: Context): Boolean {
        if (!busy.compareAndSet(false,true)) return false
        result = "Native Empfängerprüfung läuft …"
        val app = context.applicationContext
        Thread({
            var egl: EglBase? = null
            var factory: PeerConnectionFactory? = null
            var peer: PeerConnection? = null
            var outcome = "Empfängerprüfung fehlgeschlagen."
            var cleaned = true
            try {
                initialize(app)
                egl = EglBase.create()
                factory = PeerConnectionFactory.builder()
                    .setVideoDecoderFactory(DefaultVideoDecoderFactory(egl.eglBaseContext))
                    .createPeerConnectionFactory()
                val configuration = PeerConnection.RTCConfiguration(emptyList()).apply {
                    sdpSemantics = PeerConnection.SdpSemantics.UNIFIED_PLAN
                }
                val connection = factory.createPeerConnection(configuration, EmptyObserver())
                    ?: error("PeerConnection fehlt")
                peer = connection
                val direction = RtpTransceiver.RtpTransceiverInit(RtpTransceiver.RtpTransceiverDirection.RECV_ONLY)
                checkNotNull(connection.addTransceiver(MediaStreamTrack.MediaType.MEDIA_TYPE_VIDEO,direction))
                checkNotNull(connection.addTransceiver(MediaStreamTrack.MediaType.MEDIA_TYPE_AUDIO,direction))
                val completed = CountDownLatch(1)
                val offer = AtomicReference<String?>(null)
                connection.createOffer(object : SdpObserver {
                    override fun onCreateSuccess(description: SessionDescription) {
                        if (description.type == SessionDescription.Type.OFFER) offer.set(description.description)
                        completed.countDown()
                    }
                    override fun onCreateFailure(error: String) { completed.countDown() }
                    override fun onSetSuccess() = Unit
                    override fun onSetFailure(error: String) = Unit
                },MediaConstraints())
                check(completed.await(10,TimeUnit.SECONDS)) { "SDP-Frist" }
                val caps = ReceiverSdp.inspect(checkNotNull(offer.getAndSet(null)))
                outcome = if (caps.h264 && caps.opus)
                    "Empfänger-Offer erstellt: H.264 und Opus, nur Empfang. Kein Netzwerk-/Dekodiertest."
                else "Empfänger-Offer unvollständig: H.264 ${caps.h264}, Opus ${caps.opus}. Kein Medienempfang."
            } catch (error: Exception) {
                outcome = "Empfängerprüfung fehlgeschlagen (${error.javaClass.simpleName}). Kein Medienempfang."
            } catch (error: LinkageError) {
                outcome = "Native Bibliothek nicht verfügbar (${error.javaClass.simpleName})."
            } finally {
                // Keine native Freigabe aus einem WebRTC-Callback heraus.
                try { peer?.dispose() } catch (_: Exception) { cleaned = false }
                try { factory?.dispose() } catch (_: Exception) { cleaned = false }
                try { egl?.release() } catch (_: Exception) { cleaned = false }
                result = if (cleaned) outcome else "Native Bereinigung fehlgeschlagen. App vor weiteren Tests neu starten."
                if (cleaned) busy.set(false)
            }
        },"babycam-webrtc-probe").apply { isDaemon = true; start() }
        return true
    }

    internal class EmptyObserver : PeerConnection.Observer {
        override fun onSignalingChange(state: PeerConnection.SignalingState) = Unit
        override fun onIceConnectionChange(state: PeerConnection.IceConnectionState) = Unit
        override fun onIceConnectionReceivingChange(receiving: Boolean) = Unit
        override fun onIceGatheringChange(state: PeerConnection.IceGatheringState) = Unit
        override fun onIceCandidate(candidate: IceCandidate) = Unit
        override fun onIceCandidatesRemoved(candidates: Array<out IceCandidate>) = Unit
        override fun onAddStream(stream: MediaStream) = Unit
        override fun onRemoveStream(stream: MediaStream) = Unit
        override fun onDataChannel(channel: DataChannel) = Unit
        override fun onRenegotiationNeeded() = Unit
        override fun onAddTrack(receiver: RtpReceiver, streams: Array<out MediaStream>) = Unit
    }
}
