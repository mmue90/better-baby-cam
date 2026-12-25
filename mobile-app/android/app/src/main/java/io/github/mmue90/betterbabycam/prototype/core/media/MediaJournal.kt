// SPDX-License-Identifier: GPL-3.0-or-later
package io.github.mmue90.betterbabycam.prototype.core.media

import android.content.Context
import android.media.AudioManager
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.net.wifi.WifiInfo
import android.os.Build
import android.os.PowerManager
import android.os.SystemClock
import io.github.mmue90.betterbabycam.prototype.BuildConfig
import io.github.mmue90.betterbabycam.prototype.core.monitoring.LabRuntime
import java.io.File
import java.io.OutputStream
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.Executors
import java.util.concurrent.ScheduledFuture
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicLong

// Ausschließlich strukturierte Labordaten. Kein Logcat, keine Geräte- oder Netzkennungen.
internal object MediaJournal {
    private val worker = Executors.newSingleThreadScheduledExecutor { task ->
        Thread(task,"babycam-journal").apply { isDaemon = true }
    }
    private val pending = ArrayBlockingQueue<String>(512)
    private val lost = AtomicLong()
    @Volatile private var activeRun = false
    private var writer: ScheduledFuture<*>? = null
    private var timer: ScheduledFuture<*>? = null
    @Volatile private var files: JournalFiles? = null

    @Synchronized fun open(context: Context) {
        if(files != null) return
        val root = File(context.noBackupFilesDir,"media-log")
        files = JournalFiles(root)
        worker.execute {
            root.listFiles()?.filter { it.name.startsWith("export-") && it.extension == "tmp" }
                ?.forEach { it.delete() }
        }
    }

    @Synchronized fun log(line: String) {
        if(!activeRun) return
        val stamp = "utc_ms=${System.currentTimeMillis()} mono_ms=${SystemClock.elapsedRealtime()}"
        if(!pending.offer("$stamp $line\n")) lost.incrementAndGet()
    }

    private fun drain() {
        val store = files ?: return
        val batch = mutableListOf<String>()
        pending.drainTo(batch)
        val missing = lost.getAndSet(0)
        if(batch.isEmpty() && missing == 0L) return
        runCatching {
            store.append((if(missing > 0) "journal_lost=$missing\n" else "") + batch.joinToString(""))
        }.onFailure { lost.addAndGet(missing + batch.size) }
    }

    // Auf dem Exportthread aufrufen. Langsame Dokumentanbieter blockieren keine Medien.
    fun export(out: OutputStream) {
        val snapshot = worker.submit<File> {
            drain()
            check(lost.get() == 0L)
            checkNotNull(files).snapshot()
        }.get()
        try {
            if(snapshot.length() == 0L) out.write("Kein gespeicherter Verbindungsverlauf.\n".toByteArray())
            else snapshot.inputStream().use { it.copyTo(out) }
        } finally { snapshot.delete() }
    }

    @Synchronized fun clear() {
        pending.clear()
        worker.execute {
            runCatching { files?.clear() }.onFailure { lost.incrementAndGet() }
        }
    }

    @Synchronized fun monitor(context: Context, active: Boolean) {
        open(context)
        timer?.cancel(false)
        writer?.cancel(false)
        if(!active) {
            log("client_disconnect")
            activeRun = false
            worker.execute { drain() }
            return
        }
        activeRun = true
        writer = worker.scheduleWithFixedDelay({ drain() },250,250,TimeUnit.MILLISECONDS)
        log("client_connect app=${BuildConfig.VERSION_NAME} code=${BuildConfig.VERSION_CODE} " +
            "build=${BuildConfig.LAB_BUILD_REVISION} sdk=${Build.VERSION.SDK_INT}")
        val app = context.applicationContext
        timer = worker.scheduleWithFixedDelay({
            runCatching { sample(app) }.onFailure { log("system_sample=unavailable") }
        },0,1,TimeUnit.SECONDS)
    }

    @Suppress("DEPRECATION")
    private fun sample(context: Context) {
        val state = LabRuntime.state
        val cm = checkNotNull(context.getSystemService(ConnectivityManager::class.java))
        val nets = cm.allNetworks.filter {
            cm.getNetworkCapabilities(it)?.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) == true
        }
        val net = nets.singleOrNull()
        val info = net?.let { cm.getNetworkCapabilities(it)?.transportInfo as? WifiInfo }
        val audio = checkNotNull(context.getSystemService(AudioManager::class.java))
        val power = checkNotNull(context.getSystemService(PowerManager::class.java))
        val stream = AudioManager.STREAM_MUSIC
        log("system wifi_count=${nets.size} default_wifi=${net != null && net == cm.activeNetwork} " +
            "rssi_dbm=${info?.rssi?.takeIf { it in -126..0 } ?: "?"} " +
            "mhz=${info?.frequency ?: "?"} tx_mbps=${info?.txLinkSpeedMbps ?: "?"} " +
            "rx_mbps=${info?.rxLinkSpeedMbps ?: "?"} power_save=${power.isPowerSaveMode} " +
            "thermal=${power.currentThermalStatus} interactive=${power.isInteractive} " +
            "volume=${audio.getStreamVolume(stream)}/${audio.getStreamMaxVolume(stream)} " +
            "running=${state.running} tick_gap_max_ms=${state.maxTickGapMs}")
        state.cameras.forEachIndexed { index,camera ->
            val hb = camera.heartbeat
            val status = camera.status
            log("control slot=$index state=${hb.state} hb_ms=${hb.heartbeatAgeMs} ack_ms=${hb.ackAgeMs} " +
                "attempts=${camera.diagnostics.attempts} failures=${camera.diagnostics.failures} " +
                "core=${status?.supervision} frame_ms=${status?.health?.lastFrameAgeMs} " +
                "audio_ms=${status?.health?.lastAudioAgeMs} motion=${status?.event?.motion} sound=${status?.event?.sound}")
        }
    }
}
