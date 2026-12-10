package io.github.mmue90.betterbabycam.prototype.core.network

import org.junit.Assert.*
import org.junit.Test

class WifiSelectionTest {
    private val wifi = WifiCandidate("wifi",true,true,false,true)
    private val otherWifi = wifi.copy(network = "other-wifi")
    private val cellular = wifi.copy(network = "cellular",wifi = false)
    private val vpn = wifi.copy(network = "vpn",vpn = true,notVpn = false)
    private fun expect(issue: WifiSelectionIssue, action: () -> String) {
        val error = runCatching { action() }.exceptionOrNull() as? WifiSelectionException
        assertEquals(issue,error?.issue)
    }

    @Test fun wifiDefaultDoesNotDependOnEnumeration() {
        assertEquals("wifi",chooseWifi(wifi) { error("Enumeration nicht erforderlich") })
        assertEquals("wifi",chooseWifi(wifi) { listOf(otherWifi,cellular) })
    }

    @Test fun fallbackRequiresUniqueWifi() {
        assertEquals("wifi",chooseWifi(null) { listOf(wifi,wifi,cellular) })
        assertEquals("wifi",chooseWifi(cellular) { listOf(wifi,cellular) })
        expect(WifiSelectionIssue.MULTIPLE) { chooseWifi(null) { listOf(wifi,otherWifi) } }
        expect(WifiSelectionIssue.NONE) { chooseWifi(cellular) { listOf(cellular) } }
    }

    @Test fun vpnOrUnknownDefaultNeverBypassed() {
        expect(WifiSelectionIssue.VPN) { chooseWifi(vpn) { listOf(wifi) } }
        expect(WifiSelectionIssue.CAPABILITIES) { chooseWifi(wifi.copy(known = false)) { listOf(otherWifi) } }
        expect(WifiSelectionIssue.NONE) { chooseWifi(null) { listOf(vpn,wifi.copy(notVpn = false)) } }
        expect(WifiSelectionIssue.CAPABILITIES) { chooseWifi(null) { listOf(wifi.copy(known = false)) } }
    }
}
