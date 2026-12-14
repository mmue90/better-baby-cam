package io.github.mmue90.betterbabycam.prototype.core.media

// PeerConnection.getReceivers() verwirft die zuvor gelieferten nativen
// Receiver-Wrapper einschließlich ihrer Tracks. Pro Verbindungsversuch
// deshalb genau einmal abfragen und beide Tracks bis zum Cleanup halten.
// Der Peer besitzt die nativen Receiver; hier niemals dispose() aufrufen.
internal class AttemptReceiverTracks<V : Any,A : Any> {
    internal data class Tracks<V : Any,A : Any>(val video: V,val audio: A?)

    private var queried = false
    var current: Tracks<V,A>? = null
        private set

    fun <T> capture(requireAudio: Boolean,read: () -> List<T>,
                    video: (T) -> V?,audio: (T) -> A?): Tracks<V,A> {
        check(!queried) { "Receiver bereits für diesen Versuch abgefragt" }
        // Auch bei fehlenden Tracks nicht erneut auf denselben Peer zugreifen.
        queried = true
        val tracks = read()
        val selected = Tracks(tracks.mapNotNull(video).single(),
            if(requireAudio) tracks.mapNotNull(audio).single() else null)
        current = selected
        return selected
    }

    // Erst nach Entfernen des Sinks und erfolgreichem Peer-/Factory-Cleanup
    // für einen neuen nativen Verbindungsversuch zurücksetzen.
    fun resetAfterCleanup() {
        current = null
        queried = false
    }
}
