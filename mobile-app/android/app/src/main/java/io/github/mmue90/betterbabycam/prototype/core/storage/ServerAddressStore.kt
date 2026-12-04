package io.github.mmue90.betterbabycam.prototype.core.storage

import android.content.Context
import io.github.mmue90.betterbabycam.prototype.core.network.LocalAddress
import io.github.mmue90.betterbabycam.prototype.core.security.LabPeer
import io.github.mmue90.betterbabycam.prototype.core.security.PeerManifest

// Ausschließlich Adresshinweise, keine Vertrauensentscheidung. Port und Identität
// kommen weiterhin aus dem validierten Manifest. Keine Schlüssel oder Passwörter.
internal object ServerAddressSettings {
    private fun key(manifest: PeerManifest, peer: LabPeer): String =
        listOf(manifest.caFingerprint,manifest.clientId,manifest.clientPin,peer.id,peer.pin).joinToString(":")

    fun restore(manifest: PeerManifest, stored: Map<String, *>): Map<String, String> =
        manifest.peers.mapNotNull { peer ->
            val value = stored[key(manifest,peer)] as? String ?: return@mapNotNull null
            if (runCatching { LocalAddress.parse(value) }.isSuccess) peer.id to value else null
        }.toMap()

    // Vollständiger Ersatz der Auswahl; leere Felder entfernen den bisherigen Eintrag.
    // Auch beim Speichern erneut prüfen, bevor die alte Auswahl verändert wird.
    fun encode(manifest: PeerManifest, addresses: Map<String, String>): Map<String, String> {
        require(addresses.keys.all { id -> manifest.peers.any { it.id == id } })
        return manifest.peers.mapNotNull { peer ->
            val address = addresses[peer.id]?.trim().orEmpty()
            if (address.isEmpty()) null else {
                LocalAddress.parse(address)
                key(manifest,peer) to address
            }
        }.toMap()
    }
}

internal class ServerAddressStore(context: Context) {
    private val preferences = context.applicationContext.getSharedPreferences(
        "lab-server-addresses-v1",Context.MODE_PRIVATE)

    fun load(manifest: PeerManifest): Map<String, String> =
        ServerAddressSettings.restore(manifest,preferences.all)

    // Auf einem Worker ausführen: commit() bestätigt die persistente Speicherung.
    fun save(manifest: PeerManifest, addresses: Map<String, String>) {
        val values = ServerAddressSettings.encode(manifest,addresses)
        val editor = preferences.edit().clear()
        values.forEach { (key,address) -> editor.putString(key,address) }
        check(editor.commit()) { "Serveradressen konnten nicht gespeichert werden." }
    }

    fun clear() {
        check(preferences.edit().clear().commit()) { "Serveradressen konnten nicht gelöscht werden." }
    }
}
