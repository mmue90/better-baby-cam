package io.github.mmue90.betterbabycam.prototype.core.media

import android.media.MediaCodecInfo.CodecProfileLevel
import org.junit.Assert.*
import org.junit.Test
import org.webrtc.VideoCodecInfo
import org.webrtc.VideoDecoder
import org.webrtc.VideoDecoderFactory

class RealH264DecoderFactoryTest {
    @Test fun onlyConstrainedBaselineLevel4Accepted() {
        for(value in listOf("42c028","42e028","424028","42E028"))
            assertTrue(value,isConstrainedBaselineLevel4(value))
        for(value in listOf(null,"42e01f","428028","640028","42e128","42e029","42e028,42e01f"))
            assertFalse(value,isConstrainedBaselineLevel4(value))
    }
    @Test fun onlyReportedBaselineAndKnownSufficientLevelAccepted() {
        assertTrue(isBaselineLevelAtLeast4(CodecProfileLevel.AVCProfileBaseline,CodecProfileLevel.AVCLevel4))
        assertTrue(isBaselineLevelAtLeast4(CodecProfileLevel.AVCProfileConstrainedBaseline,CodecProfileLevel.AVCLevel51))
        assertFalse(isBaselineLevelAtLeast4(CodecProfileLevel.AVCProfileBaseline,CodecProfileLevel.AVCLevel31))
        assertFalse(isBaselineLevelAtLeast4(CodecProfileLevel.AVCProfileHigh,CodecProfileLevel.AVCLevel4))
        assertFalse(isBaselineLevelAtLeast4(CodecProfileLevel.AVCProfileBaseline,Int.MAX_VALUE))
    }
    @Test fun factoryAdvertisesOnlyQualifiedLevelAndDoesNotFallback() {
        var calls = 0
        val delegate = object : VideoDecoderFactory {
            override fun createDecoder(info: VideoCodecInfo): VideoDecoder? {
                calls++
                return null
            }
        }
        fun codec(profile: String,mode: String = "1") = VideoCodecInfo("H264",hashMapOf(
            "profile-level-id" to profile,"packetization-mode" to mode,"level-asymmetry-allowed" to "1"
        ), mutableListOf())
        val original = codec("42e01f")
        val factory = RealH264DecoderFactory(delegate,original)
        assertEquals("42e028",factory.supportedCodecs.single().params["profile-level-id"])
        assertEquals("42e01f",original.params["profile-level-id"])
        assertNull(factory.createDecoder(codec("42e01f")))
        assertNull(factory.createDecoder(codec("428028")))
        assertNull(factory.createDecoder(codec("42e028","0")))
        assertEquals(0,calls)
        assertNull(factory.createDecoder(codec("42e028")))
        assertEquals(1,calls)
    }
}
