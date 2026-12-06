package io.github.mmue90.betterbabycam.prototype.core.network

import io.github.mmue90.betterbabycam.prototype.core.security.LabPeer
import io.github.mmue90.betterbabycam.prototype.core.security.PeerManifest
import org.junit.Assert.*
import org.junit.Test

class DiscoveryHintsTest {
    private val peer = LabPeer("11111111-1111-4111-8111-111111111111","lab-first.babycam.test",8443,"1".repeat(64))
    private val manifest = PeerManifest("22222222-2222-4222-8222-222222222222","2".repeat(64),"3".repeat(64),listOf(peer))
    private val txt = mapOf("id" to peer.id,"profile" to "babycam.lab","version" to "1","model" to "simulator")
    @Test fun knownPeerOnlyWithMatchingPort() {
        assertEquals(DiscoveryHint(peer.id,"192.168.1.50"),DiscoveryHints.candidate(manifest,txt,8443,"192.168.1.50"))
        assertNull(DiscoveryHints.candidate(manifest,txt,8444,"192.168.1.50"))
        assertNull(DiscoveryHints.candidate(manifest,txt+("id" to "other"),8443,"192.168.1.50"))
    }
    @Test fun rejectsWrongProfileVersionAndPublicAddress() {
        for (pair in listOf("version" to "2","profile" to "other","model" to "other"))
            assertNull(DiscoveryHints.candidate(manifest,txt+pair,8443,"192.168.1.50"))
        assertNull(DiscoveryHints.candidate(manifest,txt,8443,"8.8.8.8"))
    }
    @Test fun incompleteSearchOrChangedNetworkCannotSupplyHints() {
        val hint = DiscoveryHint(peer.id,"192.168.1.50")
        assertTrue(DiscoveryHints.completed(listOf(hint),false,true).isEmpty())
        assertTrue(DiscoveryHints.completed(listOf(hint),true,false).isEmpty())
        assertEquals(mapOf(peer.id to hint.address),DiscoveryHints.completed(listOf(hint),true,true))
    }
    @Test fun duplicateAdvertisementsNotAmbiguousButDifferentAddressesAre() {
        val a = DiscoveryHint(peer.id,"192.168.1.50")
        assertEquals(mapOf(peer.id to a.address),DiscoveryHints.unique(listOf(a,a)))
        assertTrue(DiscoveryHints.unique(listOf(a,a.copy(address="192.168.1.51"))).isEmpty())
    }
}
