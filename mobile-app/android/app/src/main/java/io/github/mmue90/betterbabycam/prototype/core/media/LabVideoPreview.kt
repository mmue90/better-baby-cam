package io.github.mmue90.betterbabycam.prototype.core.media

import android.content.Context
import android.graphics.Color
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.Gravity
import android.view.SurfaceHolder
import android.view.View
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import org.webrtc.EglBase
import org.webrtc.EglRenderer
import org.webrtc.RendererCommon
import org.webrtc.SurfaceViewRenderer
import org.webrtc.VideoFrame
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference

// Je explizitem A3c-Test genau eine Vorschau. UI/EGL-Initialisierung und
// Freigabe auf Main; Peer/Decoder werden auf dem bestehenden Worker verwaltet.
internal class LabVideoPreview(private val context: Context,private val realMedia: Boolean = false,
                               private val profile: MediaLabProfile = MediaLabProfile.QUICK) {
    private val stageLabel = if(realMedia) "D10c" else "A3c"
    private val main = Handler(Looper.getMainLooper())
    @Volatile private var gate = LabMediaFreshness { SystemClock.elapsedRealtime() }
    private val closed = AtomicBoolean(false)
    private val callbackPending = AtomicBoolean(false)
    private val rechecking = AtomicBoolean(false)
    private var wasDelayed = false
    private var reconnectPending = false

    fun setIceRechecking(value: Boolean) {
        rechecking.set(value)
        val owner = gate
        main.post {
            if(gate !== owner || closed.get() || rechecking.get() != value) return@post
            if(value) hide("Kein freigegebenes Livebild\nICE-Nachprüfung")
            else {
                // Keine zweite UI-Schleife und kein Warten auf den nächsten 100-ms-Takt.
                main.removeCallbacks(refresh)
                refresh.run()
            }
        }
    }

    fun videoDelayed(): Boolean = gate.videoDelayed()
    private val surfaceReady = AtomicBoolean(false)
    @Volatile private var diagnostics: MediaRuntimeDiagnostics? = null
    fun attachDiagnostics(value: MediaRuntimeDiagnostics) {
        if(realMedia) diagnostics = value
    }

    fun noteRuntime(message: String) { diagnostics?.event(message) }

    fun captureFreshness() {
        val target = diagnostics ?: return
        val (current,first) = gate.diagnosticSnapshot()
        target.snapshot("$current surface_ready=${surfaceReady.get()} listener_pending=${callbackPending.get()}",first)
    }

    private val audioManager = checkNotNull(context.getSystemService(AudioManager::class.java))
    private var focus: AudioFocusRequest? = null
    private var rootEgl: EglBase? = null
    @Volatile private var renderer: SurfaceViewRenderer? = null
    private var initialized = false
    private var released = false
    private var releaseConfirmed = false
    private val frame = FrameLayout(context).apply { setBackgroundColor(Color.BLACK) }
    private val cover = TextView(context).apply {
        setBackgroundColor(Color.BLACK)
        setTextColor(Color.WHITE)
        gravity = Gravity.CENTER
        text = "Kein Livebild\nAuthentifizierung / Medienprüfung"
    }
    private val status = TextView(context).apply {
        setTextColor(0xFF94A3B8.toInt())
        text = "Warte auf geprüfte Medien."
    }
    private val result = TextView(context).apply { setTextIsSelectable(true) }
    private val resultScroll = ScrollView(context).apply {
        isFillViewport = true
        isVerticalScrollBarEnabled = true
        isScrollbarFadingEnabled = false
        addView(result)
    }
    val view = LinearLayout(context).apply {
        orientation = LinearLayout.VERTICAL
        val pad = (12 * resources.displayMetrics.density).toInt()
        setPadding(pad,pad,pad,pad)
        addView(TextView(context).apply {
            text = if(realMedia) "Reale Kamera und Mikrofon – beaufsichtigter Labortest ohne Kind. Keine Überwachung." else "Nur synthetischer Testball und Testton – keine echte Überwachung."
        })
        addView(frame,LinearLayout.LayoutParams(-1,0,3f))
        frame.addView(cover,FrameLayout.LayoutParams(-1,-1))
        addView(status)
        addView(resultScroll,LinearLayout.LayoutParams(-1,0,2f))
    }

    // Ein einmaliger Callback pro UI-Takt; scale=0 verlangt kein Bitmap.
    // Es wird nur der Fortschritt des Renderer-Threads gezählt, nicht der
    // physische Bildschirm oder die Ende-zu-Ende-Latenz gemessen.
    private fun rendered(owner: LabMediaFreshness) = EglRenderer.FrameListener {
        owner.rendered()
        if(gate === owner) callbackPending.set(false)
    }

    private var coveredAt: Long? = null

    // Abdeckung im UI messen, keine Pixel oder Bitmaps lesen.
    private fun coverState(visible: Boolean, reason: String) {
        val now = SystemClock.elapsedRealtime()
        if(visible && cover.visibility != View.VISIBLE && coveredAt == null) {
            coveredAt = now
            MediaJournal.log("preview_hidden reason=$reason")
        }
        if(!visible || closed.get()) {
            coveredAt?.let { MediaJournal.log("preview_gap_end duration_ms=${now-it} restored=${!visible}") }
            coveredAt = null
        }
        cover.visibility = if(visible) View.VISIBLE else View.GONE
    }

    private val refresh = object : Runnable {
        override fun run() {
            if(released || closed.get()) return
            val issue = gate.issue()
            if(issue != null) {
                hide("Kein Livebild\n${issue.name}")
                return
            }
            if(gate.active() && surfaceReady.get()) {
                if(callbackPending.compareAndSet(false,true)) {
                    try { renderer?.addFrameListener(rendered(gate),0f) }
                    catch(_: Exception) { gate.invalidate(MediaStatsIssue.RENDERER_INIT) }
                }
            }
            val delayed = realMedia && gate.videoDelayed()
            if(delayed != wasDelayed) {
                noteRuntime(if(delayed) "video_progress_degraded" else "video_progress_recovered")
                wasDelayed = delayed
            }
            if(rechecking.get() || delayed) {
                cover.text = if(rechecking.get()) "ICE-Nachprüfung" else "Videofortschritt gestört"
                coverState(true,if(rechecking.get()) "ice" else "progress")
                status.text = cover.text
                status.setTextColor(0xFF94A3B8.toInt())
            } else if(gate.isLive() && surfaceReady.get()) {
                if(reconnectPending) noteRuntime("reconnect_live_confirmed")
                reconnectPending = false
                coverState(false,"live")
                status.text = if(realMedia) "LIVE · reale Labormedien · Medienfortschritt bestätigt" else "LIVE · synthetisch · Medienfortschritt bestätigt"
                status.setTextColor(0xFF3B82F6.toInt())
            } else {
                coverState(true,"waiting")
                status.text = if(reconnectPending) "Verbindung verloren – prüfe neue Sitzung." else "Kein freigegebenes Livebild."
                status.setTextColor(if(reconnectPending) 0xFFFF7070.toInt() else 0xFF94A3B8.toInt())
            }
            readiness?.takeUnless { rechecking.get() }?.let {
                status.text = it
                if(it.startsWith("Störung") || it.startsWith("Eingeschränkt"))
                    status.setTextColor(0xFFFF7070.toInt())
                if(!gate.isLive()) cover.text = it
            }
            main.postDelayed(this,100)
        }
    }

    private fun hide(message: String) {
        cover.text = message
        coverState(true,if(rechecking.get()) "ice" else "gate")
        status.text = message.replace('\n',' ')
        status.setTextColor(0xFF94A3B8.toInt())
        // Abdeckung zuerst, Clear asynchron im nativen Renderer.
        if(initialized) runCatching { renderer?.clearImage() }
    }

    private fun <T> onMain(action: () -> T): T {
        check(Looper.myLooper() != Looper.getMainLooper())
        val done = CountDownLatch(1)
        val outcome = AtomicReference<Result<T>?>(null)
        check(main.post {
            try { outcome.set(runCatching(action)) }
            finally { done.countDown() }
        })
        if(!done.await(5,TimeUnit.SECONDS)) throw MediaStatsException(MediaStatsIssue.RENDERER_TIMEOUT)
        return checkNotNull(outcome.get()).getOrThrow()
    }

    fun initialize(): EglBase.Context = onMain {
        check(!closed.get())
        val owner = gate
        val attributes = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
            .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build()
        val request = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
            .setAudioAttributes(attributes)
            .setWillPauseWhenDucked(true)
            .setOnAudioFocusChangeListener({ change ->
                val event = when(change) {
                    AudioManager.AUDIOFOCUS_GAIN -> "GAIN"
                    AudioManager.AUDIOFOCUS_LOSS -> "LOSS"
                    AudioManager.AUDIOFOCUS_LOSS_TRANSIENT -> "LOSS_TRANSIENT"
                    AudioManager.AUDIOFOCUS_LOSS_TRANSIENT_CAN_DUCK -> "LOSS_TRANSIENT_CAN_DUCK"
                    else -> "OTHER"
                }
                noteRuntime("audio_focus=$event")
                if(gate === owner && !closed.get() && change != AudioManager.AUDIOFOCUS_GAIN) {
                    owner.invalidate(MediaStatsIssue.AUDIO_FOCUS_LOST)
                    hide("Kein Livebild\nAudiofokus verloren")
                }
            },main).build()
        val focusResult = audioManager.requestAudioFocus(request)
        noteRuntime("audio_focus_request=" + if(focusResult == AudioManager.AUDIOFOCUS_REQUEST_GRANTED) "GRANTED" else "DENIED")
        if(focusResult != AudioManager.AUDIOFOCUS_REQUEST_GRANTED)
            throw MediaStatsException(MediaStatsIssue.AUDIO_FOCUS_DENIED)
        focus = request
        val egl = EglBase.create()
        rootEgl = egl
        val target = SurfaceViewRenderer(context)
        renderer = target
        target.setScalingType(RendererCommon.ScalingType.SCALE_ASPECT_FIT)
        target.setMirror(false)
        target.init(egl.eglBaseContext,null)
        initialized = true
        target.holder.addCallback(object : SurfaceHolder.Callback {
            override fun surfaceCreated(holder: SurfaceHolder) {
                if(gate !== owner) return
                surfaceReady.set(holder.surface.isValid)
                noteRuntime("surface_created valid=${surfaceReady.get()}")
            }
            override fun surfaceChanged(holder: SurfaceHolder,format: Int,width: Int,height: Int) {
                if(gate !== owner) return
                surfaceReady.set(holder.surface.isValid && width > 0 && height > 0)
                noteRuntime("surface_changed valid=${surfaceReady.get()} width=$width height=$height")
            }
            override fun surfaceDestroyed(holder: SurfaceHolder) {
                if(gate !== owner) return
                surfaceReady.set(false)
                noteRuntime("surface_destroyed")
                if(gate.active()) {
                    if(readiness == null) gate.invalidate(MediaStatsIssue.RENDER_SURFACE_LOST)
                    else if(gate.issue() == null) gate.pauseVideo()
                    hide("Kein Livebild\nRenderfläche verloren")
                }
            }
        })
        // AT_MOST statt zwei exakter Maße: der Renderer kann sein natives
        // Seitenverhältnis innerhalb der Vorschau tatsächlich einhalten.
        frame.addView(target,0,FrameLayout.LayoutParams(-2,-2,Gravity.CENTER))
        main.post(refresh)
        egl.eglBaseContext
    }

    @Volatile var completed = false
        private set
    // Nur nach bestätigter nativer Renderer-/EGL-Freigabe Screenshots zulassen.
    var resultCaptureSafe = false
        private set

    fun showResult(text: String) { if(!completed) result.text = text }

    fun finishResult(text: String) {
        main.post {
            result.text = text
            val message = when {
                text.startsWith("$stageLabel: ${profile.seconds}-s-Labortest erfolgreich") -> "Test erfolgreich beendet"
                text.startsWith("$stageLabel abgebrochen") -> "Test abgebrochen"
                text.startsWith("D10c: Test mit Unterbrechung") -> "Test mit Unterbrechung beendet"
                else -> "Test fehlgeschlagen"
            }
            hide("Kein Livebild\n$message")
            resultCaptureSafe = releaseConfirmed && released && renderer == null && rootEgl == null
            if(resultCaptureSafe) {
                frame.visibility = View.GONE
                resultScroll.layoutParams = LinearLayout.LayoutParams(-1,0,1f)
            }
            completed = true
        }
    }

    @Volatile private var readiness: String? = null
    fun videoActive(): Boolean = gate.active()
    fun surfaceAvailable(): Boolean = surfaceReady.get()
    fun standbyStatus(message: String) {
        readiness = message
    }

    fun pauseVideo(windowChange: Boolean = false) = onMain {
        if(windowChange) {
            coveredAt?.let {
                MediaJournal.log("preview_gap_end duration_ms=${SystemClock.elapsedRealtime()-it} restored=false")
            }
            coveredAt = null
            cover.visibility = View.VISIBLE
        }
        gate.pauseVideo()
        hide("Medien gesperrt")
    }

    fun beginVideo(initial: MediaProgress) = gate.beginVideo(initial)

    fun begin(initial: MediaProgress) {
        checkFreshness()
        gate.begin(initial)
    }

    fun observeStats(progress: MediaProgress) = gate.observe(progress)

    fun checkFreshness() { gate.issue()?.let { throw MediaStatsException(it) } }

    fun frameReceiver(): (VideoFrame) -> Unit {
        val owner = gate
        return { videoFrame ->
            if(gate === owner && !closed.get() && owner.acceptFrame() && surfaceReady.get()) {
                val target = renderer
                if(gate === owner && !closed.get()) {
                    try { target?.onFrame(videoFrame) }
                    catch(_: Exception) { owner.invalidate(MediaStatsIssue.RENDERER_INIT) }
                }
            }
        }
    }

    fun renderProgress() = gate.renderProgress()

    fun completeMeasurement(): String {
        checkFreshness()
        if(!surfaceReady.get()) throw MediaStatsException(MediaStatsIssue.RENDER_SURFACE_LOST)
        val count = gate.finish()
        closeGate()
        return "Renderer: $count Fortschrittsbestätigungen ohne Bitmap; Sichtbarkeit separat prüfen."
    }

    fun closeGate() {
        if(!closed.compareAndSet(false,true)) return
        gate.close()
        captureFreshness()
        if(Looper.myLooper() == Looper.getMainLooper()) {
            hide("Kein Livebild\nTest wird beendet …")
        } else {
            val owner = gate
            main.post { if(gate === owner) hide("Kein Livebild\nTest wird beendet …") }
        }
    }

    fun reconnectWarning(attempt: Int) = onMain {
        check(realMedia && released && releaseConfirmed && closed.get())
        hide("Verbindung verloren\nWiederverbindung $attempt/3 – keine Überwachung")
        status.setTextColor(0xFFFF7070.toInt())
    }

    fun prepareReconnect() = onMain {
        check(realMedia && released && releaseConfirmed && closed.get() &&
            renderer == null && rootEgl == null && focus == null)
        // Neuer Wächter erst nach bestätigter Freigabe aller alten nativen Objekte.
        gate = LabMediaFreshness { SystemClock.elapsedRealtime() }
        surfaceReady.set(false)
        callbackPending.set(false)
        rechecking.set(false)
        wasDelayed = false
        reconnectPending = true
        released = false
        releaseConfirmed = false
        closed.set(false)
        hide("Verbindung verloren\nAuthentifiziere neue Sitzung …")
        status.setTextColor(0xFFFF7070.toInt())
    }

    fun release(nativeCleanupConfirmed: Boolean = true) {
        closeGate()
        // Auch nach fehlgeschlagener Initialisierung ausführen. Kein EGL-Release
        // bevor der Renderer beendet ist. Ein Timeout sperrt weitere Tests.
        try {
            onMain {
                main.removeCallbacks(refresh)
                var failed = false
                val target = renderer
                // Bei ungeklärtem Peer-/Decoder-Cleanup nicht dessen geteilten
                // EGL-Kontext zerstören. Gate bleibt geschlossen; Neustart nötig.
                if(nativeCleanupConfirmed) {
                    try { target?.release() } catch(_: Exception) { failed = true }
                    if(!failed) {
                        renderer = null
                        initialized = false
                        if(target != null) frame.removeView(target)
                        try { rootEgl?.release(); rootEgl = null } catch(_: Exception) { failed = true }
                    }
                } else failed = true
                try { focus?.let { audioManager.abandonAudioFocusRequest(it) }; focus = null }
                catch(_: Exception) { failed = true }
                released = true
                if(failed) throw MediaCleanupException()
                releaseConfirmed = true
                noteRuntime("renderer_egl_cleanup=confirmed")
            }
        } catch(_: Exception) { throw MediaCleanupException() }
    }
}
