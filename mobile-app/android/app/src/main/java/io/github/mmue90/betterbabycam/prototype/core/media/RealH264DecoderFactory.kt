package io.github.mmue90.betterbabycam.prototype.core.media

import android.media.MediaCodecInfo
import android.media.MediaCodecInfo.CodecCapabilities
import android.media.MediaCodecInfo.CodecProfileLevel
import android.media.MediaCodecList
import android.media.MediaFormat
import org.webrtc.EglBase
import org.webrtc.HardwareVideoDecoderFactory
import org.webrtc.Predicate
import org.webrtc.VideoCodecInfo
import org.webrtc.VideoDecoder
import org.webrtc.VideoDecoderFactory

// D10c-Laborformat aus D9. Keine pauschale Erweiterung des Android-Angebots
// und keine Änderung des synthetischen A3b/A3c-Decoderpfads.
private const val WIDTH = 1640
private const val HEIGHT = 1232
private const val FPS = 25
private const val BITRATE = 3_000_000
private const val LEVEL4_PROFILE = "42e028"

internal fun isConstrainedBaselineLevel4(value: String?): Boolean {
    if(value == null || !value.matches(Regex("(?i)42[0-9a-f]{2}28"))) return false
    return (value.substring(2,4).toInt(16) and 0x4f) == 0x40
}

internal fun isBaselineLevelAtLeast4(profile: Int, level: Int): Boolean {
    if(profile != CodecProfileLevel.AVCProfileBaseline &&
        profile != CodecProfileLevel.AVCProfileConstrainedBaseline) return false
    // Android verwendet diskrete Konstanten, nicht die H.264-Level-IDC.
    return level in setOf(
        CodecProfileLevel.AVCLevel4, CodecProfileLevel.AVCLevel41, CodecProfileLevel.AVCLevel42,
        CodecProfileLevel.AVCLevel5, CodecProfileLevel.AVCLevel51, CodecProfileLevel.AVCLevel52,
        CodecProfileLevel.AVCLevel6, CodecProfileLevel.AVCLevel61, CodecProfileLevel.AVCLevel62
    )
}

private fun supportsLabFormat(info: MediaCodecInfo): Boolean = runCatching {
    if(info.isEncoder || !info.isHardwareAccelerated || info.isSoftwareOnly ||
        MediaFormat.MIMETYPE_VIDEO_AVC !in info.supportedTypes) return@runCatching false
    val caps = info.getCapabilitiesForType(MediaFormat.MIMETYPE_VIDEO_AVC)
    if(caps.isFeatureRequired(CodecCapabilities.FEATURE_SecurePlayback) ||
        caps.isFeatureRequired(CodecCapabilities.FEATURE_TunneledPlayback)) return@runCatching false
    val video = caps.videoCapabilities ?: return@runCatching false
    if(!video.areSizeAndRateSupported(WIDTH,HEIGHT,FPS.toDouble()) ||
        !video.bitrateRange.contains(BITRATE)) return@runCatching false
    caps.profileLevels.any { entry ->
        if(!isBaselineLevelAtLeast4(entry.profile,entry.level)) false
        else {
            val format = MediaFormat.createVideoFormat(MediaFormat.MIMETYPE_VIDEO_AVC,WIDTH,HEIGHT)
            format.setInteger(MediaFormat.KEY_FRAME_RATE,FPS)
            format.setInteger(MediaFormat.KEY_BIT_RATE,BITRATE)
            format.setInteger(MediaFormat.KEY_PROFILE,entry.profile)
            format.setInteger(MediaFormat.KEY_LEVEL,CodecProfileLevel.AVCLevel4)
            caps.isFormatSupported(format)
        }
    }
}.getOrDefault(false)

// Nur auf bereits qualifizierter, gefilterter Hardware-Factory aufbauen.
// Das native WebRTC erhält die Codec-Fähigkeit vor createAnswer, keine SDP-Umschreibung.
internal class RealH264DecoderFactory(
    private val delegate: VideoDecoderFactory,
    baseline: VideoCodecInfo
) : VideoDecoderFactory {
    init {
        require(baseline.name == "H264" &&
            baseline.params["profile-level-id"] == "42e01f" &&
            baseline.params["packetization-mode"] == "1")
    }
    private val params = baseline.params.toMap() + ("profile-level-id" to LEVEL4_PROFILE)

    override fun getSupportedCodecs(): Array<VideoCodecInfo> =
        arrayOf(VideoCodecInfo("H264",params.toMutableMap(), mutableListOf()))

    override fun createDecoder(info: VideoCodecInfo): VideoDecoder? {
        // Kein Rückfall auf ungeprüfte Decoder oder ein anderes Codec-Profil.
        if(info.name != "H264" ||
            info.params["packetization-mode"] != "1" ||
            !isConstrainedBaselineLevel4(info.params["profile-level-id"])) return null
        return delegate.createDecoder(info)
    }
}

internal data class RealDecoderSelection(val factory: RealH264DecoderFactory?,val diagnostic: String)

internal fun selectRealH264Decoder(context: EglBase.Context): RealDecoderSelection {
    val qualified = MediaCodecList(MediaCodecList.REGULAR_CODECS).codecInfos
        .filter(::supportsLabFormat).map { it.name }.toSet()
    val diagnostic = "MediaCodec HW Level4 / 1640x1232 / 25 FPS / 3 Mbit/s: " + qualified.size
    if(qualified.isEmpty()) return RealDecoderSelection(null,diagnostic)
    // Dieselbe Einschränkung gilt sowohl für die Codec-Liste als auch bei
    // createDecoder. Eine beliebige andere Hardware wird nicht ausgewählt.
    val delegate = HardwareVideoDecoderFactory(context,Predicate<MediaCodecInfo> {
        it.name in qualified
    })
    val baseline = delegate.supportedCodecs.firstOrNull {
        it.name == "H264" && it.params["profile-level-id"] == "42e01f" &&
            it.params["packetization-mode"] == "1"
    } ?: return RealDecoderSelection(null,diagnostic + "; kein WebRTC-kompatibler Decoder")
    return RealDecoderSelection(RealH264DecoderFactory(delegate,baseline),diagnostic)
}
