package io.github.mmue90.betterbabycam.prototype.core.media

// Monotone Zeit; pro Sitzung ein neuer Wächter. Kein Wiederfreigeben nach Fehler.
// Die Grenzwerte gelten ausschließlich für das kontinuierliche synthetische
// Laborprofil, nicht für ereignisgesteuerte Produktmedien oder R20-Alarme.
internal class LabMediaFreshness(private val clock: () -> Long) {
    companion object {
        const val FRAME_LIMIT_MS = 1000L
        const val RENDER_LIMIT_MS = 1500L
        const val STATS_LIMIT_MS = 2500L
    }

    private var started = false
    private var closed = false
    private var failure: MediaStatsIssue? = null
    private var previous: MediaProgress? = null
    private var frameAt = 0L
    private var renderAt = 0L
    private var statsAt = 0L
    private var videoAt = 0L
    private var samplesAt = 0L
    private var packetsAt = 0L
    private var renders = 0L

    @Synchronized fun begin(initial: MediaProgress) {
        check(!started && !closed && failure == null)
        check(initial.frames > 0 && initial.samples > 0 && initial.audioPackets > 0)
        val now = clock()
        started = true
        previous = initial
        frameAt = now
        renderAt = now
        statsAt = now
        videoAt = now
        samplesAt = now
        packetsAt = now
    }

    // Immer unter demselben Monitor aufrufen. Ein zu später Frame/Report
    // kann eine bereits abgelaufene Frist nicht nachträglich heilen.
    private fun expire(now: Long): MediaStatsIssue? {
        if(failure != null || !started || closed) return failure
        failure = when {
            now - frameAt >= FRAME_LIMIT_MS -> MediaStatsIssue.VIDEO_FRAME_STALE
            now - renderAt >= RENDER_LIMIT_MS -> MediaStatsIssue.RENDER_STALE
            now - statsAt >= STATS_LIMIT_MS -> MediaStatsIssue.MEDIA_STATS_STALE
            now - videoAt >= STATS_LIMIT_MS -> MediaStatsIssue.VIDEO_STATS_STALE
            now - packetsAt >= STATS_LIMIT_MS -> MediaStatsIssue.AUDIO_PACKETS_STALE
            now - samplesAt >= STATS_LIMIT_MS -> MediaStatsIssue.AUDIO_SAMPLES_STALE
            else -> null
        }
        return failure
    }

    @Synchronized fun issue(): MediaStatsIssue? = expire(clock())

    @Synchronized fun active(): Boolean = started && !closed && expire(clock()) == null

    @Synchronized fun acceptFrame(): Boolean {
        val now = clock()
        if(!started || closed || expire(now) != null) return false
        frameAt = now
        return true
    }

    @Synchronized fun rendered() {
        val now = clock()
        if(!started || closed || expire(now) != null) return
        renderAt = now
        renders++
    }

    @Synchronized fun observe(next: MediaProgress) {
        val now = clock()
        expire(now)?.let { throw MediaStatsException(it) }
        check(started && !closed)
        val old = checkNotNull(previous)
        try { next.checkAfter(old) } catch(e: MediaStatsException) {
            failure = e.issue
            throw e
        }
        if(next.frames > old.frames) videoAt = now
        if(next.samples > old.samples) samplesAt = now
        if(next.audioPackets > old.audioPackets) packetsAt = now
        statsAt = now
        previous = next
    }

    @Synchronized fun isLive(): Boolean =
        started && !closed && expire(clock()) == null && renders > 0

    @Synchronized fun renderCount(): Long = renders

    @Synchronized fun finish(): Long {
        expire(clock())?.let { throw MediaStatsException(it) }
        if(!started || closed || renders == 0L)
            throw MediaStatsException(MediaStatsIssue.RENDER_STALE)
        closed = true
        return renders
    }

    @Synchronized fun invalidate(issue: MediaStatsIssue) {
        if(!closed && failure == null) failure = issue
    }

    @Synchronized fun close() { closed = true }
}
