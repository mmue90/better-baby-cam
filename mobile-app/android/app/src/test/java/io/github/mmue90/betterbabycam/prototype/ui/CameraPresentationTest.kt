package io.github.mmue90.betterbabycam.prototype.ui

import io.github.mmue90.betterbabycam.prototype.core.monitoring.*
import io.github.mmue90.betterbabycam.prototype.core.protocol.*
import io.github.mmue90.betterbabycam.prototype.core.testing.*
import org.junit.Assert.*
import org.junit.Test

class CameraPresentationTest {
    private val healthy = Health(true,true,true,true,20,10)
    private fun camera(state: LabState = LabState.SIMULATED_OK, event: LabEvent? = LabEvent(true,true), battery: BatteryReading? = null) =
        CameraReading(1,SimulationMode.NORMAL,HeartbeatReading(state,"Test",0,0,true,true,null),null,
            status=event?.let { LabBody.Status(null,healthy,Battery(76,true,false,false),it) },battery=battery)
    @Test fun criticalAndWarningCannotBeHiddenByEvent() {
        assertEquals(StatusTone.ERROR,statusTone(camera(LabState.ALARM)))
        assertEquals(StatusTone.WARNING,statusTone(camera(LabState.WARNING)))
        assertEquals(StatusTone.ERROR,statusTone(camera(battery=BatteryReading(BatteryLevel.CRITICAL,5,false,false))))
        assertEquals(StatusTone.EVENT,statusTone(camera()))
        assertEquals(StatusTone.ACTIVE,statusTone(camera(event=LabEvent(false,false))))
        assertEquals(StatusTone.UNKNOWN,statusTone(null))
    }
    @Test fun repeatedEventsAreNotDuplicatedAndUnknownIsNotRecovery() {
        val history = LabEventHistory()
        assertEquals(listOf(EventKind.MOTION,EventKind.SOUND),history.observe(camera(),1))
        assertTrue(history.observe(camera(),2).isEmpty())
        assertEquals(listOf(EventKind.MOTION,EventKind.SOUND),history.snapshot().map { it.kind })
        history.observe(camera(LabState.ALARM,null),3)
        assertEquals(EventKind.ERROR,history.snapshot().last().kind)
        history.observe(camera(LabState.WAITING,null),4)
        assertFalse(history.snapshot().any { it.kind == EventKind.RECOVERY })
    }
    @Test fun eventsAreIndependentPerCameraAndRestartAfterFalse() {
        val history = LabEventHistory()
        assertEquals(listOf(EventKind.MOTION),history.observe(camera(event=LabEvent(true,false)),1))
        assertEquals(listOf(EventKind.MOTION),history.observe(camera(event=LabEvent(true,false)).copy(id=2),2))
        assertTrue(history.observe(camera(event=LabEvent(false,false)),3).isEmpty())
        assertEquals(listOf(EventKind.MOTION),history.observe(camera(event=LabEvent(true,false)),4))
        assertEquals(listOf(1,2,1),history.snapshot().map { it.cameraId })
    }
    @Test fun historyIsBoundedAndResetBetweenRuns() {
        val history = LabEventHistory(2)
        history.observe(camera(),1)
        history.observe(camera(LabState.ALARM,null),2)
        assertEquals(2,history.snapshot().size)
        assertEquals(EventKind.ERROR,history.snapshot().last().kind)
        history.clear()
        assertTrue(history.snapshot().isEmpty())
    }
}
