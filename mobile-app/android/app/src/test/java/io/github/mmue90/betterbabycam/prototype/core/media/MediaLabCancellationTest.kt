package io.github.mmue90.betterbabycam.prototype.core.media

import org.junit.Test
import org.junit.Assert.*
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream

class MediaLabCancellationTest {
    @Test fun earlyCancellationDoesNotPermitMediaPhase() {
        val c = MediaLabCancellation()
        assertEquals(MediaLabCancellation.Request.EARLY,c.request())
        assertEquals(MediaLabCancellation.Request.IGNORED,c.request())
        assertThrows(MediaEarlyAbort::class.java) { c.enterMedia() }
    }

    @Test fun mediaCancellationHasExactlyOneOwner() {
        val c = MediaLabCancellation()
        c.enterMedia()
        assertEquals(MediaLabCancellation.Request.GRACEFUL,c.request())
        assertTrue(c.requested())
        assertEquals(MediaLabCancellation.Request.IGNORED,c.request())
        assertTrue(c.beginFinish())
        assertEquals(MediaLabCancellation.Request.IGNORED,c.request())
        assertThrows(IllegalStateException::class.java) { c.beginFinish() }
    }

    @Test fun lateCancellationCannotChangeNormalCompletion() {
        val c = MediaLabCancellation()
        c.enterMedia()
        assertFalse(c.beginFinish())
        assertEquals(MediaLabCancellation.Request.IGNORED,c.request())
    }

    @Test fun stopRequiresExactDone() {
        val output = ByteArrayOutputStream()
        MediaLabSignaling.stopAndAwaitDone(
            ByteArrayInputStream(MediaLabSignaling.encode("done")),output) {}
        assertArrayEquals(MediaLabSignaling.encode("stop"),output.toByteArray())
    }

    @Test fun eofAndUnexpectedMessageAreNotDone() {
        for(bytes in listOf(byteArrayOf(),MediaLabSignaling.encode("stop"))) {
            assertThrows(IllegalArgumentException::class.java) {
                MediaLabSignaling.stopAndAwaitDone(ByteArrayInputStream(bytes),ByteArrayOutputStream()) {}
            }
        }
    }

    @Test fun guardRemainsActiveBeforeSendAndDuringRead() {
        val output = ByteArrayOutputStream()
        assertThrows(MediaStopTimeout::class.java) {
            MediaLabSignaling.stopAndAwaitDone(ByteArrayInputStream(byteArrayOf()),output) { throw MediaStopTimeout() }
        }
        assertEquals(0,output.size())
        var checks = 0
        assertThrows(MediaStopTimeout::class.java) {
            MediaLabSignaling.stopAndAwaitDone(ByteArrayInputStream(MediaLabSignaling.encode("done")),output) {
                if(++checks > 1) throw MediaStopTimeout()
            }
        }
        assertArrayEquals(MediaLabSignaling.encode("stop"),output.toByteArray())
    }
}
