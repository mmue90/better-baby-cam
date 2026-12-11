package io.github.mmue90.betterbabycam.prototype.core.media

import io.github.mmue90.betterbabycam.prototype.core.network.WifiSelectionException
import io.github.mmue90.betterbabycam.prototype.core.network.WifiSelectionIssue
import org.junit.Assert.*
import org.junit.Test

class WifiPreparationMappingTest {
    @Test fun allSelectionIssuesKeepSpecificCode() {
        val mapping = mapOf(
            WifiSelectionIssue.PERMISSION to MediaPrepIssue.WIFI_PERMISSION,
            WifiSelectionIssue.NONE to MediaPrepIssue.WIFI_NONE,
            WifiSelectionIssue.MULTIPLE to MediaPrepIssue.WIFI_MULTIPLE,
            WifiSelectionIssue.CAPABILITIES to MediaPrepIssue.WIFI_CAPABILITIES,
            WifiSelectionIssue.VPN to MediaPrepIssue.VPN,
        )
        for ((source,target) in mapping) {
            val failure = runCatching { mediaPrepare(MediaPrepIssue.WIFI_SELECTION) {
                throw WifiSelectionException(source)
            } }.exceptionOrNull() as MediaPreparationException
            assertEquals(target,failure.issue)
        }
    }
}
