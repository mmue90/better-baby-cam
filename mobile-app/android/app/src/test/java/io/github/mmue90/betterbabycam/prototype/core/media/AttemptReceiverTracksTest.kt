package io.github.mmue90.betterbabycam.prototype.core.media

import org.junit.Assert.*
import org.junit.Test

class AttemptReceiverTracksTest {
    private class FakeTrack(val kind: String) {
        var valid = true
        var gain = 1.0
        fun mute() { check(valid); gain = 0.0 }
    }

    // Modelliert die destructive Receiver-Abfrage der nativen API.
    private class FakePeer {
        var reads = 0
        private var previous = emptyList<FakeTrack>()
        fun receivers(): List<FakeTrack> {
            reads++
            previous.forEach { it.valid = false }
            return listOf(FakeTrack("video"),FakeTrack("audio")).also { previous = it }
        }
        fun dispose() { previous.forEach { it.valid = false } }
    }

    private fun capture(binding: AttemptReceiverTracks<FakeTrack,FakeTrack>,
                        peer: FakePeer,real: Boolean = true) =
        binding.capture(real,peer::receivers,
            { it.takeIf { track -> track.kind == "video" } },
            { it.takeIf { track -> track.kind == "audio" } })

    @Test fun audioMuteDoesNotInvalidateVideoTrackAndDuplicateReadIsRejected() {
        val peer = FakePeer()
        val binding = AttemptReceiverTracks<FakeTrack,FakeTrack>()
        val tracks = capture(binding,peer)
        val audio = checkNotNull(binding.current?.audio)
        audio.mute()
        assertEquals(0.0,audio.gain,0.0)
        assertSame(tracks.video,binding.current?.video)
        assertTrue(tracks.video.valid)
        assertThrows(IllegalStateException::class.java) { capture(binding,peer) }
        assertEquals(1,peer.reads)
        assertTrue(tracks.video.valid)
    }

    @Test fun nextAttemptUsesNewPeerOnlyAfterCleanup() {
        val binding = AttemptReceiverTracks<FakeTrack,FakeTrack>()
        val first = FakePeer()
        val old = capture(binding,first)
        first.dispose()
        binding.resetAfterCleanup()
        assertNull(binding.current)
        val second = FakePeer()
        val next = capture(binding,second)
        assertFalse(old.video.valid)
        assertNotSame(old.video,next.video)
        assertTrue(next.video.valid)
        assertEquals(1,first.reads)
        assertEquals(1,second.reads)
    }

    @Test fun missingAudioCannotTriggerSecondReadAndSyntheticNeedsOnlyVideo() {
        val binding = AttemptReceiverTracks<FakeTrack,FakeTrack>()
        var reads = 0
        fun read() = listOf(FakeTrack("video")).also { reads++ }
        fun bind(real: Boolean) = binding.capture(real,::read,
            { it.takeIf { track -> track.kind == "video" } },
            { it.takeIf { track -> track.kind == "audio" } })
        assertThrows(NoSuchElementException::class.java) { bind(true) }
        assertNull(binding.current)
        assertThrows(IllegalStateException::class.java) { bind(true) }
        assertEquals(1,reads)
        binding.resetAfterCleanup()
        assertNull(bind(false).audio)
        assertEquals(2,reads)
    }
}
