package io.github.mmue90.betterbabycam.prototype.core.network

import io.github.mmue90.betterbabycam.prototype.core.security.PeerManifest

internal const val LAB_SERVICE_TYPE = "_babycam-lab._tcp."

// DNS-SD liefert ausschließlich unvertrauenswürdige Adresshinweise. Keine neue
// Zulassung, keine automatische Verbindung, kein Pin oder Port aus Discovery.
internal data class DiscoveryHint(val serverId: String, val address: String)
internal object DiscoveryHints {
    fun candidate(manifest: PeerManifest, txt: Map<String,String>, port: Int, address: String): DiscoveryHint? {
        if (txt["profile"] != "babycam.lab" || txt["version"] != "1" || txt["model"] != "simulator") return null
        val peer = manifest.peers.singleOrNull { it.id == txt["id"] && it.port == port } ?: return null
        if (runCatching { LocalAddress.parse(address) }.isFailure) return null
        return DiscoveryHint(peer.id,address)
    }
    fun completed(hints: List<DiscoveryHint>, complete: Boolean, sameNetwork: Boolean): Map<String,String> =
        if (complete && sameNetwork) unique(hints) else emptyMap()

    fun unique(hints: List<DiscoveryHint>): Map<String,String> = hints.groupBy { it.serverId }
        .mapNotNull { (id,values) -> values.map { it.address }.distinct().singleOrNull()?.let { id to it } }.toMap()
}
