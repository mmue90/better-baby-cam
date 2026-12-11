package io.github.mmue90.betterbabycam.prototype.core.media

import org.junit.Assert.*
import org.junit.Test

class MediaPreparationIssueTest {
    @Test fun confirmedWifiRouteAllowsWifiOrNoDefaultNetwork() {
        assertNull(mediaIsolationIssue(true,MediaDefaultNetwork.WIFI,emptyList()))
        assertEquals(MediaPrepIssue.ROUTE_CHANGED,mediaIsolationIssue(false,MediaDefaultNetwork.WIFI,emptyList()))
        assertNull(mediaIsolationIssue(true,MediaDefaultNetwork.NONE,emptyList()))
        assertEquals(MediaPrepIssue.OTHER_DEFAULT_NETWORK,mediaIsolationIssue(true,MediaDefaultNetwork.OTHER,emptyList()))
    }

    @Test fun defaultRouteFallbackStopsOnDefaultNetworkLoss() {
        assertNull(mediaIsolationIssue(true,MediaDefaultNetwork.WIFI,emptyList(),true))
        assertEquals(MediaPrepIssue.ICE_DEFAULT_ROUTE_LOST,
            mediaIsolationIssue(true,MediaDefaultNetwork.NONE,emptyList(),true))
        assertEquals(MediaPrepIssue.OTHER_DEFAULT_NETWORK,
            mediaIsolationIssue(true,MediaDefaultNetwork.OTHER,emptyList(),true))
        assertEquals(MediaPrepIssue.VPN,
            mediaIsolationIssue(true,MediaDefaultNetwork.WIFI,listOf(MediaPrepIssue.VPN),true))
        assertEquals(MediaPrepIssue.ROUTE_CHANGED,
            mediaIsolationIssue(false,MediaDefaultNetwork.WIFI,emptyList(),true))
    }

    @Test fun standbyCellularIsAllowedWithWifiDefaultOnly() {
        assertNull(mediaIsolationIssue(true,MediaDefaultNetwork.WIFI,listOf(MediaPrepIssue.CELLULAR)))
        assertEquals(MediaPrepIssue.CELLULAR,mediaIsolationIssue(true,MediaDefaultNetwork.NONE,listOf(MediaPrepIssue.CELLULAR)))
        assertEquals(MediaPrepIssue.OTHER_DEFAULT_NETWORK,mediaIsolationIssue(true,MediaDefaultNetwork.OTHER,listOf(MediaPrepIssue.CELLULAR)))
        assertEquals(MediaPrepIssue.VPN,mediaIsolationIssue(true,MediaDefaultNetwork.WIFI,listOf(MediaPrepIssue.CELLULAR,MediaPrepIssue.VPN)))
    }

    @Test fun competingNetworksRemainBlocked() {
        for(issue in listOf(MediaPrepIssue.VPN,MediaPrepIssue.ETHERNET,
            MediaPrepIssue.OTHER_INTERNET,MediaPrepIssue.NETWORK_UNKNOWN)) {
            assertEquals(issue,mediaIsolationIssue(true,MediaDefaultNetwork.WIFI,listOf(issue)))
        }
    }

    @Test fun errorTextIsRedacted() {
        val error = runCatching { mediaPrepare(MediaPrepIssue.IDENTITY) {
            throw IllegalStateException("PRIVATE-CONTENT")
        } }.exceptionOrNull() as MediaPreparationException
        assertEquals(MediaPrepIssue.IDENTITY,error.issue)
        assertTrue(error.message!!.contains("[IDENTITY]"))
        assertFalse(error.message!!.contains("PRIVATE-CONTENT"))
    }
}
