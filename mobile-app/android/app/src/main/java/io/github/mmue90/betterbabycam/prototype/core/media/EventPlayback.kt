package io.github.mmue90.betterbabycam.prototype.core.media

// Keine Ausgabe von Sitzungskennungen in UI oder Diagnoseberichten.
internal class EventTarget(val server: String, val address: String, val session: String)

internal class EventPlayback {
    companion object {
        @Volatile var standbyServer: String? = null
            private set
    }
    val standby get() = server != null && server == standbyServer

    private var server: String? = null
    private var active: String? = null
    private var nextStart = 0L
    val enabled get() = server != null
    val playing get() = active != null

    fun arm(id: String, warm: Boolean = false) {
        standbyServer = if(warm) id else null
        server = id
        nextStart = 0
    }

    fun disable() { server = null; standbyServer = null }

    fun accepts(target: EventTarget?) =
        target != null && target.server == server && target.session == active

    fun start(target: EventTarget?, now: Long): Boolean {
        if (target == null || target.server != server || playing || now < nextStart) return false
        active = target.session
        return true
    }

    fun finish(now: Long) {
        active = null
        nextStart = now + 2500
    }
}
