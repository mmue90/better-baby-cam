package io.github.mmue90.betterbabycam.prototype.core.monitoring

import io.github.mmue90.betterbabycam.prototype.core.protocol.Battery
import org.junit.Assert.*
import org.junit.Test

class BatteryMonitorTest {
    private fun battery(percent: Long?, power: Boolean? = false, charging: Boolean? = false) =
        Battery(percent,percent != null,power,charging)

    @Test fun childEstimateAndDropout() {
        val monitor = BatteryMonitor(0)
        assertNull(monitor.observeChild(battery(null,null,null),0))
        val low = requireNotNull(monitor.observeChild(battery(20,null,null),1))
        assertEquals("≈ 20 %",low.capacityText)
        assertEquals(BatteryLevel.LOW,low.level)
        assertNull(low.charging)
        assertNull(low.externalPower)
        assertEquals(BatteryLevel.UNKNOWN,monitor.observeChild(null,2)?.level)
        assertEquals(BatteryLevel.CRITICAL,monitor.observeChild(battery(10),3)?.level)
        assertEquals(BatteryLevel.NORMAL,monitor.observeChild(battery(85),4)?.level)
    }
    @Test fun warningThresholdsIncludeExactBoundaries() {
        val monitor = BatteryMonitor(0)
        for ((percent,level) in listOf(100L to BatteryLevel.NORMAL,21L to BatteryLevel.NORMAL,
            20L to BatteryLevel.LOW,11L to BatteryLevel.LOW,10L to BatteryLevel.CRITICAL,0L to BatteryLevel.CRITICAL)) {
            assertEquals(level,monitor.observe(battery(percent),0).level)
        }
    }
    @Test fun initialGraceOnlyForMissingStatus() {
        val monitor = BatteryMonitor(100)
        assertEquals(BatteryLevel.WAITING,monitor.observe(null,6099).level)
        assertEquals(BatteryLevel.UNKNOWN,monitor.observe(null,6100).level)
        assertEquals(BatteryLevel.UNKNOWN,BatteryMonitor(100).observe(battery(null),100).level)
    }
    @Test fun missingStatusAfterContactClearsAllOldValuesImmediately() {
        val monitor = BatteryMonitor(0)
        monitor.observe(battery(75,true,true),10)
        val missing = monitor.observe(null,11)
        assertEquals(BatteryLevel.UNKNOWN,missing.level)
        assertNull(missing.percent); assertNull(missing.externalPower); assertNull(missing.charging)
        assertEquals("unbekannt",missing.capacityText)
    }
    @Test fun chargingDoesNotSuppressLowOrUnknownWarning() {
        val monitor = BatteryMonitor(0)
        assertEquals(BatteryLevel.LOW,monitor.observe(battery(15,true,true),0).level)
        val unknown = monitor.observe(battery(null,true,true),1)
        assertEquals(BatteryLevel.UNKNOWN,unknown.level)
        assertEquals("Ja",unknown.chargingText)
        assertEquals("Ja",unknown.externalPowerText)
    }
    @Test fun externalPowerAndChargingAreIndependentTriStateFields() {
        val monitor = BatteryMonitor(0)
        val external = monitor.observe(battery(75,true,false),0)
        assertEquals("Ja",external.externalPowerText); assertEquals("Nein",external.chargingText)
        val unplugged = monitor.observe(battery(75,false,false),1)
        assertEquals("Nein",unplugged.externalPowerText); assertEquals("Nein",unplugged.chargingText)
        val unknown = monitor.observe(battery(75,null,null),2)
        assertEquals("unbekannt",unknown.externalPowerText); assertEquals("unbekannt",unknown.chargingText)
        assertEquals(BatteryLevel.NORMAL,unknown.level)
    }
    @Test fun invalidPercentageNeverBecomesZeroOrNormal() {
        val monitor = BatteryMonitor(0)
        for (invalid in listOf(Battery(60,false,null,null),battery(-1),battery(101),Battery(null,true,null,null))) {
            val result = monitor.observe(invalid,0)
            assertEquals(BatteryLevel.UNKNOWN,result.level); assertNull(result.percent)
        }
    }
    @Test fun recoveryAndCamerasRemainIndependent() {
        val first = BatteryMonitor(0); val second = BatteryMonitor(0)
        assertEquals(BatteryLevel.LOW,first.observe(battery(20),0).level)
        assertEquals(BatteryLevel.NORMAL,second.observe(battery(90),0).level)
        assertEquals(BatteryLevel.NORMAL,first.observe(battery(21),1).level)
        assertEquals(BatteryLevel.UNKNOWN,second.observe(null,1).level)
    }
    @Test fun batteryWarningsDoNotSlowCriticalAlarmCadence() {
        assertEquals(AlarmPriority.ALARM,alarmPriority(true,false,true))
        assertEquals(AlarmPriority.ALARM,alarmPriority(false,true,true))
        assertEquals(AlarmPriority.BATTERY,alarmPriority(false,false,true))
        assertEquals(AlarmPriority.NONE,alarmPriority(false,false,false))
        assertTrue(pulseDue(0,null,AlarmPriority.BATTERY,false))
        assertFalse(pulseDue(29999,0,AlarmPriority.BATTERY,false))
        assertTrue(pulseDue(30000,0,AlarmPriority.BATTERY,false))
        assertTrue(pulseDue(1,0,AlarmPriority.ALARM,true))
        assertTrue(pulseDue(2000,0,AlarmPriority.ALARM,false))
        assertFalse(pulseDue(30000,0,AlarmPriority.NONE,true))
    }
}
