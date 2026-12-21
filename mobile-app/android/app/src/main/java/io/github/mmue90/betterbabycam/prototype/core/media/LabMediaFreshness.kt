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
    private var rawFrameAt: Long? = null
    private var rawFrames = 0L
    private var acceptedFrames = 0L
    private var firstFailure: String? = null

    // Keine Zustandsänderung durch Diagnose. Zeiten beim ersten Fehler einfrieren.
    private fun snapshotAt(now: Long): String {
        fun age(at: Long) = if(started) (now-at).toString() else "?"
        return "started=$started closed=$closed issue=${failure?.name ?: "none"} " +
            "raw_frames=$rawFrames accepted_frames=$acceptedFrames renders=$renders " +
            "raw_frame_age_ms=${rawFrameAt?.let { now-it } ?: "?"} " +
            "accepted_frame_age_ms=${age(frameAt)} render_age_ms=${age(renderAt)} " +
            "stats_age_ms=${age(statsAt)} video_stats_age_ms=${age(videoAt)} " +
            "audio_samples_age_ms=${age(samplesAt)} audio_packets_age_ms=${age(packetsAt)} " +
            "frames=${previous?.frames ?: "?"} samples=${previous?.samples ?: "?"} " +
            "audio_packets=${previous?.audioPackets ?: "?"}"
    }

    @Synchronized fun diagnosticSnapshot(): Pair<String,String?> = snapshotAt(clock()) to firstFailure

    private fun freezeFailure(now: Long) {
        if(failure != null && firstFailure == null) firstFailure = snapshotAt(now)
    }

    private var videoOnly = false

    @Synchronized fun pauseVideo() {
        if(closed || failure != null) return
        started = false
        renders = 0
        acceptedFrames = 0
        previous = null
    }

    @Synchronized fun beginVideo(initial: MediaProgress) {
        videoOnly = true
        begin(initial)
    }

    @Synchronized fun begin(initial: MediaProgress) {
        check(!started && !closed && failure == null)
        check(initial.frames > 0 && (videoOnly || (initial.samples > 0 && initial.audioPackets > 0)))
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
            !videoOnly && now - packetsAt >= STATS_LIMIT_MS -> MediaStatsIssue.AUDIO_PACKETS_STALE
            !videoOnly && now - samplesAt >= STATS_LIMIT_MS -> MediaStatsIssue.AUDIO_SAMPLES_STALE
            else -> null
        }
        freezeFailure(now)
        return failure
    }

    @Synchronized fun issue(): MediaStatsIssue? = expire(clock())

    // Frühwarnung ohne Verlängerung der harten Fristen; keine Wiederbelebung.
    @Synchronized fun videoDelayed(): Boolean {
        val now = clock()
        return started && !closed && (now-frameAt >= 500L || now-renderAt >= 1000L)
    }

    @Synchronized fun active(): Boolean = started && !closed && expire(clock()) == null

    @Synchronized fun acceptFrame(): Boolean {
        val now = clock()
        // Roh-Sink-Callback auch vor Gate-Freigabe/bei verspätetem Frame zählen.
        // expire bleibt vor Aktualisierung der akzeptierten Frame-Zeit.
        rawFrames++
        rawFrameAt = now
        if(!started || closed || expire(now) != null) return false
        frameAt = now
        acceptedFrames++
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
            freezeFailure(now)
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
    @Synchronized fun renderProgress(): Pair<Long,Long?> =
        renders to if(renders > 0) clock()-renderAt else null

    @Synchronized fun finish(): Long {
        expire(clock())?.let { throw MediaStatsException(it) }
        if(!started || closed || renders == 0L)
            throw MediaStatsException(MediaStatsIssue.RENDER_STALE)
        closed = true
        return renders
    }

    @Synchronized fun invalidate(issue: MediaStatsIssue) {
        if(!closed && failure == null) {
            failure = issue
            freezeFailure(clock())
        }
    }

    @Synchronized fun close() { closed = true }
}
