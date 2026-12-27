package io.github.mmue90.betterbabycam.prototype.core.media

import org.junit.Assert.*
import org.junit.Test

class IceRecheckTest {
    private val good = IceObservation(IcePath("t","p","l","r",123,456),"succeeded",true)
    @Test fun quickChecksRemainBounded() {
        val gate = IceRecheck { 0L }
        assertEquals(listOf(15L,30L,60L,100L,100L),(0..4).map(gate::delay))
    }
    @Test fun samePathOnlyAndDeadlineIsAbsolute() {
        var now = 0L
        val gate = IceRecheck { now }
        gate.remember(good)
        assertFalse(gate.begin(good.copy(state="failed")))
        assertFalse(gate.begin(good.copy(state="in-progress",eligible=false)))
        assertFalse(gate.begin(good.copy(state="in-progress",path=good.path.copy(pair="new"))))
        assertTrue(gate.begin(good.copy(state="in-progress")))
        now = 500
        assertFalse(gate.inspect(good.copy(state="in-progress")))
        now = 999
        assertTrue(gate.inspect(good))
        gate.complete(good)
        assertFalse(gate.pending)
        assertTrue(gate.begin(good.copy(state="in-progress")))
        now += 1000
        assertThrows(MediaStatsException::class.java) { gate.inspect(good) }
    }
    @Test fun invalidPathDuringRecheckFailsImmediately() {
        val gate = IceRecheck { 0L }
        gate.remember(good)
        assertTrue(gate.begin(good.copy(state="in-progress")))
        assertThrows(MediaStatsException::class.java) { gate.inspect(good.copy(eligible=false)) }
        assertThrows(MediaStatsException::class.java) { gate.inspect(good.copy(path=good.path.copy(remotePort=789))) }
    }
}
