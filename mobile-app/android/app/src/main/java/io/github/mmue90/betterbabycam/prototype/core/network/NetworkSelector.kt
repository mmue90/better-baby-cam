package io.github.mmue90.betterbabycam.prototype.core.network

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import java.net.InetAddress
import java.net.Socket

// Numerische IPv4-Eingabe ohne Namensauflösung. Der Python-Simulator bindet derzeit IPv4.
internal object LocalAddress {
    fun parse(text: String): InetAddress {
        val fields = text.split('.')
        require(fields.size == 4 && fields.all { Regex("0|[1-9][0-9]{0,2}").matches(it) })
        val nums = fields.map { it.toInt().also { n -> require(n in 0..255) } }
        require(nums[0] == 10 || nums[0] == 172 && nums[1] in 16..31 ||
            nums[0] == 192 && nums[1] == 168 || nums[0] == 169 && nums[1] == 254)
        return InetAddress.getByAddress(nums.map { it.toByte() }.toByteArray())
    }
    fun isBroadcast(address: InetAddress, local: InetAddress, prefix: Int): Boolean {
        if (address.address.size != 4 || local.address.size != 4 || prefix !in 0..30) return false
        fun num(ip: InetAddress) = ip.address.fold(0L) { acc,b -> (acc shl 8) or (b.toLong() and 255) }
        val hostMask = (1L shl (32-prefix))-1
        val target = num(address)
        return (target and hostMask.inv()) == (num(local) and hostMask.inv()) &&
            ((target and hostMask) == hostMask || (target and hostMask) == 0L)
    }
}
internal interface LocalRoute {
    fun socket(): Socket
    fun stillValid(): Boolean
}
internal class NetworkSelector(context: Context) {
    private val app = context.applicationContext
    private val cm = app.getSystemService(ConnectivityManager::class.java)
    private data class Path(val network: Network, val fingerprint: String)
    @Suppress("DEPRECATION")
    fun wifiNetwork(): Network {
        // Keine Umgehung einer verweigerten Berechtigung oder eines aktiven VPN.
        if (app.checkSelfPermission(Manifest.permission.INTERNET) != PackageManager.PERMISSION_GRANTED ||
            app.checkSelfPermission(Manifest.permission.ACCESS_NETWORK_STATE) != PackageManager.PERMISSION_GRANTED) {
            throw WifiSelectionException(WifiSelectionIssue.PERMISSION)
        }
        try {
            val active = cm.activeNetwork
            fun describe(network: Network): WifiCandidate<Network> {
                val caps = cm.getNetworkCapabilities(network)
                return WifiCandidate(network,caps != null,
                    caps?.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) == true,
                    caps?.hasTransport(NetworkCapabilities.TRANSPORT_VPN) == true,
                    caps?.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN) == true)
            }
            val default = active?.let(::describe)
            // Standard-WLAN bevorzugen. Es muss nicht in einer zweiten,
            // zeitlich unabhängigen Netzwerkabfrage erneut vorhanden sein.
            return chooseWifi(default) { cm.allNetworks.distinct().map(::describe) }
        } catch (_: SecurityException) {
            throw WifiSelectionException(WifiSelectionIssue.PERMISSION)
        }
    }
    private fun path(address: InetAddress): Path {
        val wifi = wifiNetwork()
        val links = cm.getLinkProperties(wifi) ?: error("WLAN nicht verfügbar.")
        require(!links.interfaceName.isNullOrBlank())
        val matches = links.routes.filter { it.matches(address) }
        val longest = matches.maxOfOrNull { it.destination.prefixLength } ?: error("Keine lokale Route.")
        require(longest > 0 && matches.filter { it.destination.prefixLength == longest }.all {
            !it.hasGateway() && it.`interface` == links.interfaceName
        })
        require(links.linkAddresses.any { it.address.address.size == 4 })
        require(links.linkAddresses.none { it.address == address || LocalAddress.isBroadcast(address,it.address,it.prefixLength) })
        val fingerprint = links.interfaceName + "|" + links.linkAddresses.map { it.toString() }.sorted() +
            "|" + links.routes.map { it.toString() }.sorted()
        return Path(wifi,fingerprint)
    }
    fun select(address: InetAddress): LocalRoute {
        val selected = path(address)
        return object : LocalRoute {
            override fun socket(): Socket {
                check(stillValid())
                return selected.network.socketFactory.createSocket()
            }
            override fun stillValid(): Boolean = runCatching { path(address) == selected }.getOrDefault(false)
        }
    }
}
