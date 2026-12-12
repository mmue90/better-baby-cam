package io.github.mmue90.betterbabycam.prototype.core.media

import org.junit.Assert.*
import org.junit.Test

class MediaIcePolicyTest {
    @Test fun defaultRouteFallbackOnlyWhenExplicitlyAllowed() {
        val strict = mediaIceIgnoreMask(false)
        val fallback = mediaIceIgnoreMask(true)
        assertEquals(0,strict and ICE_ADAPTER_WIFI)
        assertEquals(0,fallback and ICE_ADAPTER_WIFI)
        assertEquals(ICE_ADAPTER_ANY,strict and ICE_ADAPTER_ANY)
        assertEquals(0,fallback and ICE_ADAPTER_ANY)
        assertEquals(ICE_ADAPTER_ANY,strict xor fallback)
    }

    @Test fun a3bUsesDeviceVerifiedUnfilteredModeOnlyWithWifiDefault() {
        assertEquals(0,mediaLabIceIgnoreMask(true))
        assertEquals(mediaIceIgnoreMask(false),mediaLabIceIgnoreMask(false))
    }

    @Test fun retryIsBoundedToMissingCandidatesAndTimeBudget() {
        for(issue in SdpIssue.entries) {
            val eligible = issue in setOf(SdpIssue.NO_CANDIDATES,SdpIssue.NO_WLAN_CANDIDATES,SdpIssue.BUNDLE_NO_WLAN_CANDIDATE)
            assertEquals(eligible,mayRetryLocalIce(1,issue,8000))
            assertFalse(mayRetryLocalIce(2,issue,25000))
            assertFalse(mayRetryLocalIce(1,issue,7999))
        }
    }

    @Test fun candidateDiagnosisDoesNotRevealAddressesOrCredentials() {
        val sdp = listOf(
            "a=candidate:1 1 udp 100 192.168.1.5 5000 typ host",
            "a=candidate:2 1 udp 100 hidden.local 5001 typ host",
            "a=candidate:3 1 udp 100 fe80::1 5002 typ host",
            "a=candidate:4 1 udp 100 10.1.2.3 5003 typ host",
            "a=candidate:5 1 tcp 100 192.168.1.5 5004 typ host",
            "a=candidate:6 1 udp 100 192.168.1.5 5005 typ host raddr 10.1.2.3",
            "a=ice-pwd:secret"
        ).joinToString("\r\n")
        assertEquals("WLAN=1, mDNS=1, IPv6=1, andere Adresse=1, anderes Profil=2",
            describeIceCandidates(sdp,"192.168.1.5"))
        assertEquals("WLAN=0, mDNS=0, IPv6=0, andere Adresse=0, anderes Profil=0",
            describeIceCandidates("v=0","192.168.1.5"))
    }

    @Test fun allOtherKnownBitsStayBlocked() {
        for(bit in 0..30) {
            val flag = 1 shl bit
            if(flag != ICE_ADAPTER_WIFI && flag != ICE_ADAPTER_ANY) {
                assertEquals(flag,mediaIceIgnoreMask(false) and flag)
                assertEquals(flag,mediaIceIgnoreMask(true) and flag)
            }
        }
    }
}
