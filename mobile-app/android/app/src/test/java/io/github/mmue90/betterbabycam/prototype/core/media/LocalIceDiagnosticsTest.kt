package io.github.mmue90.betterbabycam.prototype.core.media

import org.junit.Assert.*
import org.junit.Test

class LocalIceDiagnosticsTest {
    @Test fun onlyExactWifiUdpHostIsCounted() {
        val sdp = listOf(
            "v=0",
            "a=candidate:1 1 udp 100 192.168.1.8 5000 typ host",
            "a=candidate:2 1 udp 100 192.168.1.9 5001 typ host",
            "a=candidate:3 1 udp 100 192.168.1.8 5002 typ relay",
            "a=candidate:4 1 tcp 100 192.168.1.8 5003 typ host",
            "a=candidate:5 1 udp 100 private.local 5004 typ host",
            "a=candidate:6 2 udp 100 192.168.1.8 5005 typ host",
        ).joinToString("\r\n")
        assertEquals(IceCandidateCounts(6,1),countLocalIceCandidates(sdp,setOf("192.168.1.8")))
        assertEquals(IceCandidateCounts(0,0),countLocalIceCandidates("v=0",setOf("192.168.1.8")))
    }

    @Test fun traceContainsOnlyFixedCounters() {
        val trace = IceTrace()
        assertTrue(trace.summary().contains("Netze(max)=?"))
        trace.record("Count of networks: 3")
        trace.record("Count of networks: 2")
        trace.record("Filtered out ignored networks: private-host")
        trace.record("Machine has no networks; no ports will be allocated")
        trace.record("192.168.1.8: UDP socket creation failed")
        trace.record("getifaddrs failed to gather interface data")
        trace.record("Bind() failed with error 13")
        trace.record("a=ice-pwd:secret")
        assertEquals("Netze(max)=3, Filter=1, KeineNetze=1, UDPFehler=1, EnumerationFehler=1, BindFehler=1",trace.summary())
    }

    @Test fun separateTraceSessionsDoNotAccumulate() {
        val first = NativeIceDiagnostics.begin()
        try { NativeIceDiagnostics.record("Count of networks: 3") }
        finally { NativeIceDiagnostics.end(first) }
        val next = NativeIceDiagnostics.begin()
        try { assertTrue(next.summary().contains("Netze(max)=?")) }
        finally { NativeIceDiagnostics.end(next) }
    }
}
