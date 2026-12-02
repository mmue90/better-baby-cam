package io.github.mmue90.betterbabycam.prototype.core.monitoring

import io.github.mmue90.betterbabycam.prototype.core.testing.SimulatedCamera
import io.github.mmue90.betterbabycam.prototype.core.testing.SimulationMode
import org.junit.Assert.*
import org.junit.Test

class HeartbeatMonitorTest {
    private fun healthy(m: HeartbeatMonitor, seq: Long, now: Long, session: String = "s") {
        assertTrue(m.receiveHeartbeat(session, seq, now, true))
        assertTrue(m.receiveAck(session, m.issueHeartbeat(), now))
    }

    @Test fun warningAndAlarmBoundaries() {
        val m = HeartbeatMonitor("s", 0)
        healthy(m, 1, 0)
        assertEquals(LabState.SIMULATED_OK, m.evaluate(3999).state)
        assertEquals(LabState.WARNING, m.evaluate(4000).state)
        assertEquals(LabState.WARNING, m.evaluate(5999).state)
        assertEquals(LabState.ALARM, m.evaluate(6000).state)
    }

    @Test fun noInitialConnectionStillAlarms() {
        val m = HeartbeatMonitor("s", 100)
        assertEquals(LabState.WAITING, m.evaluate(100).state)
        assertEquals(LabState.WARNING, m.evaluate(4100).state)
        assertEquals(LabState.ALARM, m.evaluate(6100).state)
    }

    @Test fun ackFailureDespiteFreshHeartbeat() {
        val m = HeartbeatMonitor("s", 0)
        healthy(m, 1, 0)
        m.issueHeartbeat()
        m.receiveHeartbeat("s", 2, 4000, true)
        assertFalse(m.receiveAck("s", 1, 5000))
        assertEquals(LabState.ALARM, m.evaluate(6000).state)
        assertEquals("ACK fehlt", m.evaluate(6000).reason)
    }

    @Test fun duplicateAndWrongSessionDoNotRefresh() {
        val m = HeartbeatMonitor("s", 0)
        healthy(m, 1, 0)
        assertFalse(m.receiveHeartbeat("s", 1, 5000, true))
        assertFalse(m.receiveHeartbeat("other", 2, 5000, true))
        assertFalse(m.receiveAck("other", m.issueHeartbeat(), 5000))
        assertEquals(LabState.ALARM, m.evaluate(6000).state)
    }

    @Test fun recoveryNeedsFreshHeartbeatAndAck() {
        val m = HeartbeatMonitor("s", 0)
        healthy(m, 1, 0)
        assertEquals(LabState.ALARM, m.evaluate(6000).state)
        assertTrue(m.receiveHeartbeat("s", 2, 7000, true))
        assertEquals(LabState.ALARM, m.evaluate(7000).state)
        assertTrue(m.receiveAck("s", m.issueHeartbeat(), 7000))
        assertEquals(LabState.SIMULATED_OK, m.evaluate(7000).state)
    }

    @Test fun sensorFaultAlarmsImmediatelyAndRequiresFreshRecovery() {
        val m = HeartbeatMonitor("s", 0)
        m.receiveHeartbeat("s", 1, 0, false)
        m.receiveAck("s", m.issueHeartbeat(), 0)
        assertEquals(LabState.ALARM, m.evaluate(0).state)
        m.receiveHeartbeat("s", 2, 2000, true)
        assertEquals(LabState.ALARM, m.evaluate(2000).state)
        m.receiveAck("s", m.issueHeartbeat(), 2000)
        assertEquals(LabState.SIMULATED_OK, m.evaluate(2000).state)
    }

    @Test fun camerasAreIndependent() {
        val a = SimulatedCamera(1, "a", 0)
        val b = SimulatedCamera(2, "b", 0)
        for (now in 0L..8000L step 2000L) {
            if (now == 4000L) a.setMode(SimulationMode.LINK_LOSS)
            a.tick(now)
            b.tick(now)
        }
        assertEquals(LabState.ALARM, a.tick(8000).heartbeat.state)
        assertEquals(LabState.SIMULATED_OK, b.tick(8000).heartbeat.state)
    }

    @Test fun delayedLossAndRecovery() {
        val camera = SimulatedCamera(1, "a", 0)
        camera.scheduleLoss(0)
        for (now in 0L..14000L step 2000L) camera.tick(now)
        assertEquals(SimulationMode.LINK_LOSS, camera.tick(15000).mode)
        assertEquals(LabState.WARNING, camera.tick(18000).heartbeat.state)
        assertEquals(LabState.ALARM, camera.tick(20000).heartbeat.state)
        camera.setMode(SimulationMode.NORMAL)
        assertEquals(LabState.SIMULATED_OK, camera.tick(22000).heartbeat.state)
    }

    @Test fun schedulerGapIsLatched() {
        val watch = SchedulerWatch(0)
        watch.observe(4000)
        assertEquals(TimingState.WARNING, watch.state)
        watch.observe(10000)
        assertEquals(TimingState.ALARM, watch.state)
        watch.observe(10250)
        assertEquals(TimingState.ALARM, watch.state)
        assertEquals(6000L, watch.maxGapMs)
    }

    @Test fun lateTickDoesNotInventHistoricalHeartbeats() {
        val camera = SimulatedCamera(1, "a", 0)
        val late = camera.tick(10000)
        assertEquals(LabState.ALARM, late.heartbeat.state)
        assertEquals(0L, late.heartbeat.heartbeatAgeMs)
        assertEquals(LabState.SIMULATED_OK, camera.tick(12000).heartbeat.state)
    }
}
