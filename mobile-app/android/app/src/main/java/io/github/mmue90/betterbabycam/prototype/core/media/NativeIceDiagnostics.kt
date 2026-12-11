package io.github.mmue90.betterbabycam.prototype.core.media

import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicReference

// Native Logtexte bleiben nur im Callback. Kein Logcat-Export, keine Rohdaten
// in Ergebnis oder Verlauf. Erkennung ist von den SDK-Logsignaturen abhängig.
internal class IceTrace {
    private val networkCount = AtomicInteger(-1)
    private val filtered = AtomicInteger(0)
    private val noNetwork = AtomicInteger(0)
    private val udpFailed = AtomicInteger(0)
    private val enumerationFailed = AtomicInteger(0)
    private val bindFailed = AtomicInteger(0)
    private val countPattern = Regex("Count of networks: ([0-9]{1,5})\\b")
    private fun increment(counter: AtomicInteger) { counter.updateAndGet { (it+1).coerceAtMost(10000) } }

    fun record(message: String) {
        countPattern.find(message)?.groupValues?.get(1)?.toIntOrNull()?.let { n ->
            networkCount.updateAndGet { maxOf(it,n) }
        }
        if(message.contains("Filtered out ignored networks:")) increment(filtered)
        if(message.contains("Machine has no networks")) increment(noNetwork)
        if(message.contains("UDP socket creation failed")) increment(udpFailed)
        if(message.contains("getifaddrs failed",true)) increment(enumerationFailed)
        if(message.contains("Bind() failed",true) || message.contains("Failed to bind socket",true))
            increment(bindFailed)
    }

    fun summary(): String = "Netze(max)=" + networkCount.get().let { if(it < 0) "?" else it.toString() } +
        ", Filter=${filtered.get()}, KeineNetze=${noNetwork.get()}, UDPFehler=${udpFailed.get()}, " +
        "EnumerationFehler=${enumerationFailed.get()}, BindFehler=${bindFailed.get()}"
}

internal object NativeIceDiagnostics {
    private val current = AtomicReference<IceTrace?>(null)
    fun begin(): IceTrace = IceTrace().also { check(current.compareAndSet(null,it)) }
    fun end(trace: IceTrace) { current.compareAndSet(trace,null) }
    fun record(message: String) { current.get()?.record(message) }
}
