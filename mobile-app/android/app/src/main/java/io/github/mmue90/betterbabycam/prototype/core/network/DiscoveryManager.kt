package io.github.mmue90.betterbabycam.prototype.core.network

import android.content.Context
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.os.Build
import android.os.Handler
import android.os.Looper
import io.github.mmue90.betterbabycam.prototype.core.security.PeerManifest
import java.net.Inet4Address
import java.util.concurrent.Executor

// Sichtbarer, zeitlich begrenzter Suchlauf, keine Hintergrundsuche. Auf API 29–32
// bleibt die manuelle Adresse verfügbar, weil die Netzzuordnung nicht sicher ist.
internal class DiscoveryManager(context: Context, private val manifest: PeerManifest) {
    private val app = context.applicationContext
    private val handler = Handler(Looper.getMainLooper())
    private val nsd = app.getSystemService(NsdManager::class.java)
    private val selector = NetworkSelector(app)
    private var cancelAction: (() -> Unit)? = null
    fun cancel() { cancelAction?.invoke(); cancelAction = null }

    @Suppress("DEPRECATION")
    fun scan(done: (Map<String,String>,String) -> Unit) {
        cancel()
        if (Build.VERSION.SDK_INT < 33) { done(emptyMap(),"Automatische Suche ab Android 13; bitte IP manuell eingeben."); return }
        val network = runCatching { selector.wifiNetwork() }.getOrElse {
            done(emptyMap(),"Kein eindeutig zulässiges WLAN."); return
        }
        val queue = ArrayDeque<NsdServiceInfo>()
        val seen = mutableSetOf<String>()
        val found = mutableListOf<DiscoveryHint>()
        var unknown = 0
        var resolving = false
        var active = true
        var registered = false
        lateinit var listener: NsdManager.DiscoveryListener
        var finish: (Boolean,String) -> Unit = { _,_ -> }
        val deadline = Runnable { finish(true,"Suche beendet") }
        fun resolveNext() {
            if (!active || resolving || queue.isEmpty()) return
            val item = queue.removeFirst()
            resolving = true
            val resolver = object : NsdManager.ResolveListener {
                override fun onResolveFailed(serviceInfo: NsdServiceInfo, errorCode: Int) {
                    handler.post { if (active) { resolving = false; resolveNext() } }
                }
                override fun onServiceResolved(serviceInfo: NsdServiceInfo) {
                    handler.post {
                        if (!active) return@post
                        resolving = false
                        val allowedNetwork = runCatching {
                            serviceInfo.network == network && selector.wifiNetwork() == network
                        }.getOrDefault(false)
                        if (!allowedNetwork) { finish(true,"WLAN gewechselt – erneut suchen."); return@post }
                        val txt = serviceInfo.attributes.mapValues { (_,value) -> value?.toString(Charsets.UTF_8).orEmpty() }
                        val addresses = if (Build.VERSION.SDK_INT >= 34) serviceInfo.hostAddresses
                            else listOfNotNull(serviceInfo.host)
                        var accepted = false
                        for (ip in addresses.filterIsInstance<Inet4Address>().take(8)) {
                            val hint = DiscoveryHints.candidate(manifest,txt,serviceInfo.port,ip.hostAddress.orEmpty()) ?: continue
                            if (runCatching { selector.select(ip).stillValid() }.getOrDefault(false)) {
                                found.add(hint); accepted = true
                            }
                        }
                        if (!accepted) unknown++
                        resolveNext()
                    }
                }
            }
            try { nsd.resolveService(item,resolver) }
            catch (_: Exception) { resolving = false; resolveNext() }
        }
        listener = object : NsdManager.DiscoveryListener {
            override fun onStartDiscoveryFailed(serviceType: String,errorCode: Int) { finish(true,"mDNS-Suche fehlgeschlagen ($errorCode).") }
            override fun onStopDiscoveryFailed(serviceType: String,errorCode: Int) { finish(true,"mDNS-Suche beendet mit Fehler ($errorCode).") }
            override fun onDiscoveryStarted(serviceType: String) = Unit
            override fun onDiscoveryStopped(serviceType: String) { if (active) finish(true,"mDNS-Suche beendet.") }
            override fun onServiceFound(serviceInfo: NsdServiceInfo) {
                if (!active || serviceInfo.network != network || seen.size >= 24) return
                if (seen.add(serviceInfo.serviceName)) { queue.addLast(serviceInfo); resolveNext() }
            }
            override fun onServiceLost(serviceInfo: NsdServiceInfo) {
                // Keine verschwundene Anzeige als aktuelle Fundstelle ausgeben.
                if (active && seen.contains(serviceInfo.serviceName)) finish(true,"Dienst geändert – erneut suchen.")
            }
        }
        finish = { report,message ->
            if (active) {
                active = false
                handler.removeCallbacks(deadline)
                if (registered) runCatching { nsd.stopServiceDiscovery(listener) }
                cancelAction = null
                val valid = runCatching { selector.wifiNetwork() == network }.getOrDefault(false)
                val result = if (valid && message == "Suche beendet") DiscoveryHints.unique(found) else emptyMap()
                if (report) done(result,"$message. ${result.size} eindeutige bekannte Server; $unknown unbekannte/unpassende Fundstellen. Keine Authentifizierung durch mDNS.")
            }
        }
        cancelAction = { finish(false,"Abgebrochen") }
        try {
            registered = true
            nsd.discoverServices(LAB_SERVICE_TYPE,NsdManager.PROTOCOL_DNS_SD,network,Executor { handler.post(it) },listener)
            handler.postDelayed(deadline,10000)
        } catch (_: Exception) { finish(true,"mDNS nicht verfügbar – manuelle IP verwenden") }
    }
}
