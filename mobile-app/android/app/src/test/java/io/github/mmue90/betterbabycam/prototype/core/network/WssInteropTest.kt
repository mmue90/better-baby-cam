package io.github.mmue90.betterbabycam.prototype.core.network

import io.github.mmue90.betterbabycam.prototype.core.monitoring.*
import io.github.mmue90.betterbabycam.prototype.core.security.CertificateImporter
import io.github.mmue90.betterbabycam.prototype.core.security.LabIdentity
import org.junit.*
import org.junit.Assert.*
import java.io.File
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.nio.file.Files
import java.util.UUID
import java.util.concurrent.TimeUnit

// Echte Python-Gegenstelle und Python-generierte PKI, keine WLAN-/Android-Geräteabnahme.
class WssInteropTest {
    private lateinit var directory: File
    private lateinit var identity: LabIdentity
    private lateinit var python: String
    private lateinit var simulator: File
    private var server: Process? = null
    private var supervisor: SessionSupervisor? = null
    private var secondServer: Process? = null
    private var secondSupervisor: SessionSupervisor? = null
    private val address = InetAddress.getByAddress(byteArrayOf(127,0,0,1))
    private val boot = UUID.randomUUID().toString()
    private val password = "temporary-fixture-password"
    private val clock = { System.nanoTime()/1_000_000 }
    private fun proc(vararg args: String) = ProcessBuilder(listOf(python)+args).directory(simulator)
        .redirectErrorStream(true)
    private fun run(vararg args: String) {
        val p = proc(*args).redirectOutput(File(directory,"command.log")).start()
        if (!p.waitFor(15,TimeUnit.SECONDS)) { p.destroyForcibly(); fail("Fixture-Kommando Timeout") }
        assertEquals("Fixture-Kommando fehlgeschlagen",0,p.exitValue())
    }
    @Before fun setup() {
        val py = System.getenv("BABYCAM_TEST_PYTHON")
        val dir = System.getenv("BABYCAM_TEST_SIMULATOR")
        Assume.assumeTrue("Python-Interop lokal optional; CI setzt beide Variablen",py != null && dir != null)
        python = requireNotNull(py); simulator = File(requireNotNull(dir))
        directory = Files.createTempDirectory("bc-wss-").toFile()
        val port = (1..20).firstNotNullOfOrNull {
            ServerSocket(0,1,address).use { first ->
                val candidate = first.localPort
                if (candidate == 65535) null else runCatching { ServerSocket(candidate+1,1,address).use { candidate } }.getOrNull()
            }
        } ?: error("Kein freies Portpaar")
        run("-c","from lab.pki import generate; import sys; generate(sys.argv[1], '127.0.0.1', int(sys.argv[2]), 2, [b'temporary-fixture-password'], b'temporary-fixture-password', False)",
            File(directory,"pki").path,port.toString())
        val client = File(directory,"pki/client-1")
        identity = CertificateImporter.import(File(client,"client.p12").readBytes(),password.toCharArray(),
            File(client,"ca.pem").readBytes(),File(client,"peers.json").readBytes())
        val log = File(directory,"server.log")
        server = proc("-m","lab.server","--config",File(directory,"pki/server-1/config.json").path,
            "--control",File(directory,"ctl.sock").path).redirectOutput(log).start()
        val end = clock()+10000
        while (clock()<end && server?.isAlive==true) {
            if (File(directory,"ctl.sock").exists() && log.readText().contains("simulator_listening")) return
            Thread.sleep(50)
        }
        fail("Simulator startet nicht")
    }
    @After fun cleanup() {
        supervisor?.stop(); secondSupervisor?.stop()
        secondServer?.let { it.destroy(); if (!it.waitFor(5,TimeUnit.SECONDS)) it.destroyForcibly().waitFor(5,TimeUnit.SECONDS) }
        server?.let { it.destroy(); if (!it.waitFor(5,TimeUnit.SECONDS)) it.destroyForcibly().waitFor(5,TimeUnit.SECONDS) }
        if (::directory.isInitialized) directory.deleteRecursively()
    }
    private fun command(vararg args: String) = run("-m","lab.ctl","--socket",File(directory,"ctl.sock").path,*args)
    private fun connect(i: LabIdentity = identity, index: Int = 0, routeValid: () -> Boolean = { true }): SessionSupervisor {
        val peer = i.manifest.peers[index]
        val route = object : LocalRoute {
            override fun socket() = Socket()
            override fun stillValid() = routeValid()
        }
        val transport = WebSocketTransport(i,peer,address,{route},clock)
        return SessionSupervisor(transport,i.manifest.clientId,boot,peer.id,clock(),{0L})
            .also { if(index == 0) supervisor = it else secondSupervisor = it }
    }
    private fun awaitState(s: SessionSupervisor, target: LabState, timeout: Long = 12000): HeartbeatReading {
        val end = clock()+timeout
        var reading = s.tick(clock())
        while (clock()<end && reading.state!=target) {
            Thread.sleep(50); reading = s.tick(clock())
        }
        assertEquals(reading.reason,target,reading.state)
        return reading
    }
    @Test fun pythonMutualTlsHeartbeatStatusAndRecovery() {
        val s = connect()
        awaitState(s,LabState.SIMULATED_OK)
        assertEquals(76L,s.status?.battery?.percent)
        command("no-ack")
        awaitState(s,LabState.ALARM)
        command("normal")
        awaitState(s,LabState.SIMULATED_OK,20000)
        assertEquals(76L,s.status?.battery?.percent)
    }
    @Test fun pythonBatteryAndPowerUpdatesDriveIndependentWarnings() {
        val s = connect()
        val monitor = BatteryMonitor(clock())
        awaitState(s,LabState.SIMULATED_OK)
        fun awaitBattery(expected: BatteryLevel, power: Boolean?, charging: Boolean?, percent: Long?): BatteryReading {
            val end = clock()+5000
            var value: BatteryReading
            do {
                s.tick(clock())
                value = monitor.observe(s.confirmedStatus?.battery,clock())
                if (value.level == expected && value.externalPower == power &&
                    value.charging == charging && value.percent == percent) return value
                Thread.sleep(50)
            } while (clock()<end)
            fail("Akkustatus nicht angekommen: $value")
            return value
        }
        awaitBattery(BatteryLevel.NORMAL,false,false,76)
        command("battery","20")
        awaitBattery(BatteryLevel.LOW,false,false,20)
        command("power","charging")
        awaitBattery(BatteryLevel.LOW,true,true,20)
        command("battery","10")
        awaitBattery(BatteryLevel.CRITICAL,true,true,10)
        command("power","external")
        awaitBattery(BatteryLevel.CRITICAL,true,false,10)
        command("battery","unknown")
        awaitBattery(BatteryLevel.UNKNOWN,true,false,null)
        command("power","unknown")
        awaitBattery(BatteryLevel.UNKNOWN,null,null,null)
        command("battery","80")
        awaitBattery(BatteryLevel.NORMAL,null,null,80)
        assertEquals(LabState.SIMULATED_OK,s.tick(clock()).state)
    }
    @Test fun twoIndependentPythonServersWithOnePeerFailure() {
        val log = File(directory,"server2.log")
        secondServer = proc("-m","lab.server","--config",File(directory,"pki/server-2/config.json").path,
            "--control",File(directory,"ctl2.sock").path).redirectOutput(log).start()
        val readyBy = clock()+10000
        while (clock()<readyBy && secondServer?.isAlive==true &&
            !(File(directory,"ctl2.sock").exists() && log.readText().contains("simulator_listening"))) Thread.sleep(50)
        assertTrue(secondServer?.isAlive == true && File(directory,"ctl2.sock").exists())
        val first = connect()
        val second = connect(index=1)
        fun waitBoth(failed: Boolean, timeout: Long = 20000) {
            val end = clock()+timeout
            do {
                val a = first.tick(clock()); val b = second.tick(clock())
                if (a.state == (if(failed) LabState.ALARM else LabState.SIMULATED_OK) &&
                    b.state == LabState.SIMULATED_OK) return
                Thread.sleep(50)
            } while (clock()<end)
            fail("Unabhängige Sitzungen nicht im Sollzustand")
        }
        waitBoth(false)
        command("no-ack")
        waitBoth(true)
        assertEquals(76L,second.confirmedStatus?.battery?.percent)
        command("normal")
        waitBoth(false)
    }
    @Test fun changedRouteClosesSessionAndRecovers() {
        val valid = java.util.concurrent.atomic.AtomicBoolean(true)
        val s = connect(routeValid = { valid.get() })
        awaitState(s,LabState.SIMULATED_OK)
        valid.set(false)
        awaitState(s,LabState.ALARM)
        assertNull(s.confirmedStatus)
        valid.set(true)
        awaitState(s,LabState.SIMULATED_OK,20000)
    }
    @Test fun rejectsWrongServerPinBeforeUpgrade() {
        val client = File(directory,"pki/client-1")
        val wrong = identity.manifestBytes.decodeToString().replace(identity.manifest.peers.first().pin,"0".repeat(64))
        val i = CertificateImporter.import(File(client,"client.p12").readBytes(),password.toCharArray(),
            File(client,"ca.pem").readBytes(),wrong.toByteArray())
        val s = connect(i)
        assertEquals("Authentifizierung fehlgeschlagen",awaitState(s,LabState.ALARM).reason)
        assertNull(s.status)
    }
    @Test fun temporarilyUnavailableServerCanRecover() {
        command("disconnect")
        val s = connect()
        awaitState(s,LabState.ALARM)
        command("normal")
        awaitState(s,LabState.SIMULATED_OK,20000)
        assertEquals(76L,s.status?.battery?.percent)
    }
    @Test fun revokedIdentityCannotReconnect() {
        val s = connect()
        awaitState(s,LabState.SIMULATED_OK)
        command("revoke",identity.manifest.clientId)
        awaitState(s,LabState.ALARM)
        val end = clock()+10000
        var result = s.tick(clock())
        while (clock()<end && result.reason!="Authentifizierung fehlgeschlagen") {
            Thread.sleep(50); result = s.tick(clock())
        }
        assertEquals("Authentifizierung fehlgeschlagen",result.reason)
        assertNull(s.status)
    }
}

class LocalAddressTest {
    @Test fun localAddressesWithoutDns() {
        assertEquals("192.168.1.50",LocalAddress.parse("192.168.1.50").hostAddress)
        for (invalid in listOf("localhost","8.8.8.8","127.0.0.1","0.0.0.0","224.0.0.1","192.168.01.1","192.168.1.256","::1")) {
            try { LocalAddress.parse(invalid); fail("Ungültige Adresse angenommen") } catch (_: IllegalArgumentException) {}
        }
        assertTrue(LocalAddress.isBroadcast(LocalAddress.parse("192.168.1.255"),LocalAddress.parse("192.168.1.2"),24))
    }
}
