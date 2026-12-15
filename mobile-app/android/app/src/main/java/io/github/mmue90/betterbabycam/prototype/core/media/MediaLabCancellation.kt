package io.github.mmue90.betterbabycam.prototype.core.media

// Nur der Worker wechselt die Protokollphase. Der UI-Thread fordert
// einen Abbruch an; STOP/DONE bleibt ausschließlich Aufgabe des Workers.
internal class MediaEarlyAbort : IllegalStateException("Benutzerabbruch vor Medienmessung")
internal class MediaStopTimeout : IllegalStateException("STOP/DONE-Frist")

internal class MediaLabCancellation {
    enum class Request { EARLY, GRACEFUL, IGNORED }
    private enum class Phase { PREPARING, MEDIA, EARLY, REQUESTED, FINISHING }
    private var phase = Phase.PREPARING

    @Synchronized fun request(): Request = when(phase) {
        Phase.PREPARING -> { phase = Phase.EARLY; Request.EARLY }
        Phase.MEDIA -> { phase = Phase.REQUESTED; Request.GRACEFUL }
        else -> Request.IGNORED
    }
    @Synchronized fun early(): Boolean = phase == Phase.EARLY
    @Synchronized fun requested(): Boolean = phase == Phase.REQUESTED
    @Synchronized fun stopping(): Boolean = phase in setOf(Phase.EARLY,Phase.REQUESTED,Phase.FINISHING)

    @Synchronized fun checkPreparation() {
        if(phase == Phase.EARLY) throw MediaEarlyAbort()
    }
    @Synchronized fun enterMedia() {
        checkPreparation()
        check(phase == Phase.PREPARING)
        phase = Phase.MEDIA
    }
    // Ein einziger Abschluss gewinnt auch bei gleichzeitigem Messende.
    @Synchronized fun beginFinish(): Boolean {
        check(phase == Phase.MEDIA || phase == Phase.REQUESTED)
        val user = phase == Phase.REQUESTED
        phase = Phase.FINISHING
        return user
    }
}
