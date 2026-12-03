package io.github.mmue90.betterbabycam.prototype.core.storage

import io.github.mmue90.betterbabycam.prototype.core.security.LabPeer
import io.github.mmue90.betterbabycam.prototype.core.security.PeerManifest
import org.junit.Assert.*
import org.junit.Test

class ServerAddressSettingsTest {
    private val first = LabPeer("11111111-1111-4111-8111-111111111111","lab-first.babycam.test",8443,"1".repeat(64))
    private val second = LabPeer("22222222-2222-4222-8222-222222222222","lab-second.babycam.test",8444,"2".repeat(64))
    private val manifest = PeerManifest("33333333-3333-4333-8333-333333333333","3".repeat(64),"4".repeat(64),listOf(first,second))
    private val addresses = mapOf(first.id to "192.168.1.50",second.id to "192.168.1.50")
    private val stored = ServerAddressSettings.encode(manifest,addresses)

    @Test fun roundTripAndChangedPeerOrder() {
        assertEquals(addresses,ServerAddressSettings.restore(manifest,stored))
        assertEquals(addresses,ServerAddressSettings.restore(manifest.copy(peers=listOf(second,first)),stored))
    }

    @Test fun changedAndClearedAddressesReplacePreviousSelection() {
        val changed = mapOf(first.id to " 192.168.1.51 ",second.id to "")
        assertEquals(mapOf(first.id to "192.168.1.51"),
            ServerAddressSettings.restore(manifest,ServerAddressSettings.encode(manifest,changed)))
        assertTrue(ServerAddressSettings.encode(manifest,emptyMap()).isEmpty())
    }

    @Test fun onlyCurrentTrustedPeersAreRestored() {
        assertEquals(mapOf(first.id to addresses.getValue(first.id)),
            ServerAddressSettings.restore(manifest.copy(peers=listOf(first)),stored))
        assertEquals(mapOf(second.id to addresses.getValue(second.id)),
            ServerAddressSettings.restore(manifest.copy(peers=listOf(first.copy(pin="a".repeat(64)),second)),stored))
        assertTrue(ServerAddressSettings.restore(manifest.copy(clientPin="b".repeat(64)),stored).isEmpty())
        assertTrue(ServerAddressSettings.restore(manifest.copy(caFingerprint="c".repeat(64)),stored).isEmpty())
        assertTrue(ServerAddressSettings.restore(manifest.copy(clientId=first.id),stored).isEmpty())
    }

    @Test fun invalidStoredAddressesAreNotRestored() {
        for (invalid in listOf("8.8.8.8","localhost","192.168.01.2","",123,null)) {
            val values = stored.keys.associateWith { invalid }
            assertTrue(ServerAddressSettings.restore(manifest,values).isEmpty())
        }
    }

    @Test fun rejectsUnknownPeerOrInvalidAddressOnSave() {
        for (invalid in listOf(mapOf("unknown" to "192.168.1.50"),mapOf(first.id to "8.8.8.8"))) {
            try { ServerAddressSettings.encode(manifest,invalid); fail("Ungültige Adresse gespeichert") }
            catch (_: IllegalArgumentException) {}
        }
    }
}
