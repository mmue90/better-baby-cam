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
