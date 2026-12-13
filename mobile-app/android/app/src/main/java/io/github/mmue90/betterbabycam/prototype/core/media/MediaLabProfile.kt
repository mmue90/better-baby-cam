package io.github.mmue90.betterbabycam.prototype.core.media

internal enum class MediaLabProfile(val seconds: Int,val label: String) {
    QUICK(15,"15 Sekunden – Kurztest"),
    PERFORMANCE(60,"60 Sekunden – Performance"),
    STABILITY(600,"10 Minuten – Stabilität"),
    ENDURANCE(3600,"60 Minuten – Dauertest");

    val ready: String get() = "ready$seconds"
    val durationMs: Long get() = seconds * 1000L
    val overallMs: Long get() = durationMs + 75000L
}
