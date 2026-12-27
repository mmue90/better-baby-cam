package io.github.mmue90.betterbabycam.prototype.core.media

import android.os.SystemClock
import java.io.DataInputStream
import java.io.DataOutputStream
import java.util.concurrent.atomic.AtomicLong
import javax.net.ssl.SSLSocket

// Jede Bestätigung gehört zu genau einem Fenster dieser mTLS-Verbindung.
internal class StandbyMonitor(private val preview: LabVideoPreview, private val report: MediaLabReport) {
    private var resetAudio = false
    fun rechecked() { resetAudio = true }

    fun run(tls: SSLSocket, decoded: AtomicLong, checkRun: () -> Unit,
            stats: () -> MediaProgress, volume: (Double) -> Unit): String {
        val input = DataInputStream(tls.inputStream)
        val output = DataOutputStream(tls.outputStream)
        var sequence = 0L
        var run = 0
        var window = 0
        val history = TrackHistory { report.trace("run=$run window=$window $it") }
        var packetCount = 0L
        var videoAt = 0L
        var lastSample = 0L
        var audioAt = 0L
        var decodedAt = 0L
        var highest = 0
        var baseline = stats()
        var sink = decoded.get()
        var video = false
        var sound = false
        var lastAudio = 0L
        var lastVideo = 0L
        var started = 0L
        var lastLog = 0L
        var rendered = false
        var previous = baseline
        var state = ""
        try {
            while(true) {
                checkRun()
                val beforeStats = SystemClock.elapsedRealtime()
                val current = stats()
                val revalidated = resetAudio
                if(resetAudio) {
                    resetAudio = false
                    sound = false
                    baseline = baseline.copy(audioPackets=current.audioPackets,samples=current.samples)
                }
                val sent = SystemClock.elapsedRealtime()
                val seq = ++sequence
                val frame = ByteArray(9)
                var received = 0
                var timeouts = 0
                try {
                    output.writeInt(window)
                    output.flush()
                    while(received < frame.size) {
                        checkRun()
                        val remaining = 1000L - (SystemClock.elapsedRealtime()-sent)
                        if(remaining <= 0) throw java.net.SocketTimeoutException()
                        tls.soTimeout = minOf(remaining,200L).toInt()
                        val count = try {
                            input.read(frame,received,frame.size-received)
                        } catch(_: java.net.SocketTimeoutException) {
                            timeouts++
                            continue
                        }
                        if(count < 0) throw java.io.EOFException()
                        received += count
                    }
                    if(SystemClock.elapsedRealtime()-sent >= 1000) throw java.net.SocketTimeoutException()
                } catch(e: Exception) {
                    report.trace("ack_error seq=$seq run=$run window=$window bytes=$received " +
                        "elapsed_ms=${SystemClock.elapsedRealtime()-sent} cause=${e.javaClass.simpleName}")
                    throw e
                }
                val reply = java.nio.ByteBuffer.wrap(frame)
                val number = reply.int
                val next = reply.int
                val paths = reply.get().toInt() and 255
                report.trace("ack seq=$seq run=$number requested=$window window=$next paths=$paths " +
                    "stats_ms=${sent-beforeStats} rtt_ms=${SystemClock.elapsedRealtime()-sent} waits=$timeouts")
                check(number > 0 && (run == 0 || run == number) && paths in 0..3)
                check(next >= 0 && (next == 0 || next == window || next > highest))
                checkRun()
                run = number
                val now = SystemClock.elapsedRealtime()
                val changed = next != window
                if(changed) {
                    history.finish(now)
                    lastVideo = now
                    lastAudio = now
                    videoAt = 0L
                    audioAt = 0L
                    decodedAt = 0L
                    packetCount = report.videoPackets
                    rendered = false
                    volume(0.0)
                    preview.pauseVideo(windowChange=true)
                    video = false
                    sound = false
                    highest = maxOf(highest,next)
                    window = next
                    baseline = current
                    sink = decoded.get()
                    started = now
                    report.event("run=$run window=$window grant_ms=$now")
                } else if(window > 0) {
                    if(report.videoPackets > packetCount) videoAt = sent
                    packetCount = report.videoPackets
                    if(current.audioPackets > previous.audioPackets) {
                        audioAt = sent
                        lastAudio = now
                    }
                    if(current.frames > previous.frames) {
                        decodedAt = sent
                        lastVideo = now
                    }
                    val audible = paths and 2 != 0 && current.audioPackets > baseline.audioPackets &&
                        current.samples > baseline.samples && now-lastAudio < 1000
                    if(sound != audible) {
                        sound = audible
                        volume(if(sound) 1.0 else 0.0)
                        report.event("run=$run window=$window audio=$sound after_ms=${now-started}")
                    }
                    val visible = preview.surfaceAvailable() && paths and 1 != 0 && current.frames > baseline.frames &&
                        decoded.get() > sink && now-lastVideo < 750
                    if(visible && !video) {
                        preview.beginVideo(current)
                        video = true
                        report.event("run=$run window=$window decoded_ms=${now-started}")
                    } else if(video && !visible) {
                        preview.pauseVideo()
                        video = false
                        rendered = false
                        baseline = baseline.copy(frames=current.frames)
                        sink = decoded.get()
                    } else if(video) {
                        if(preview.videoActive()) preview.observeStats(current)
                        else video = false
                    }
                    val progress = preview.renderProgress()
                    if(video && !rendered && progress.first > 0) {
                        rendered = true
                        report.event("run=$run window=$window render_ms=${now-started-(progress.second ?: 0L)}")
                    }
                    val renderAge = progress.second
                    val issue = when {
                        paths and 1 == 0 -> "sender"
                        now-sent >= 500 -> "stats_delay"
                        videoAt == 0L || now-videoAt >= 500 -> "rtp"
                        now-lastVideo >= 500 -> "decoder"
                        !preview.surfaceAvailable() -> "surface"
                        !video || !rendered || renderAge == null || renderAge >= 500 -> "renderer"
                        else -> "ok"
                    }
                    history.observe("video",issue == "ok",now,issue)
                    history.observe("audio",sound && now-lastAudio < 250,now,
                        if(paths and 2 == 0) "sender" else if(now-lastAudio >= 250) "rtp" else "playout")
                    if(now-lastSample >= 500) {
                        lastSample = now
                        fun age(at: Long) = if(at == 0L) "?" else (now-at).toString()
                        report.trace("run=$run window=$window video_rtp_age_ms=${age(videoAt)} " +
                            "audio_rtp_age_ms=${age(audioAt)} decode_age_ms=${age(decodedAt)} " +
                            "render_age_ms=${renderAge ?: "?"} video_state=$issue")
                    }
                }
                // Erst nach gültiger Fensterantwort und aktualisiertem Medienzustand.
                if(revalidated) preview.setIceRechecking(false)
                previous = current
                val nextState = when {
                    window == 0 -> "Bereit · ICE/DTLS verbunden · Medien gesperrt"
                    video && rendered && sound -> "Ereignis · Bild und Ton"
                    now-started < 1000 -> "Ereignis · Medienstart"
                    video && rendered -> "Eingeschränkt · Ton fehlt"
                    sound -> "Eingeschränkt · Bild fehlt"
                    else -> "Störung · keine frischen Medien"
                }
                if(nextState != state || now-lastLog > 30000) {
                    state = nextState
                    lastLog = now
                    preview.standbyStatus(state)
                    report.event("run=$run window=$window $state sink=${decoded.get()} " +
                        "frames=${current.frames} audio=${current.audioPackets}")
                }
                // Ein neues Fenster nach erneuter Pfadprüfung unmittelbar bestätigen.
                if(!changed && !revalidated) Thread.sleep(when {
                    window == 0 -> 40L
                    !rendered && now-started < 1000 -> 15L
                    else -> 60L
                })
            }
        } finally {
            history.finish(SystemClock.elapsedRealtime())
            volume(0.0)
            preview.closeGate()
        }
    }
}
