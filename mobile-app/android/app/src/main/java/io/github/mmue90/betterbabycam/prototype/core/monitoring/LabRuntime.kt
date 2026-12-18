package io.github.mmue90.betterbabycam.prototype.core.monitoring

import io.github.mmue90.betterbabycam.prototype.core.testing.CameraReading

internal data class LabRunState(
    val running: Boolean = false,
    val childMode: Boolean = false,
    val networkMode: Boolean = false,
    val initializing: Boolean = false,
    val elapsedMs: Long = 0,
    val cameras: List<CameraReading> = emptyList(),
    val schedulerState: TimingState = TimingState.OK,
    val maxTickGapMs: Long = 0,
    val testAlarmActive: Boolean = false,
    val outputIssue: String? = null,
    val vibrationStatus: String? = null,
    val log: List<String> = emptyList(),
    val droppedEvents: Long = 0,
    val eventHistory: List<LabHistoryEntry> = emptyList(),
    val message: String = "Simulation gestoppt. Keine Kameraüberwachung.",
)

// Flüchtiger Snapshot für die UI. Nach Prozessneustart immer gestoppt.
internal object LabRuntime {
    @Volatile
    var state = LabRunState()
        private set

    fun publish(value: LabRunState) {
        state = value
    }
}
