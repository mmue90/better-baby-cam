"""D10c: reale Codec-Zulassung und getrennte Signaling-Framing-Tests."""

from types import SimpleNamespace

import pytest

from babycam.media.real_media_profile import (
    REAL_ALPN,
    opus_packet_samples,
    receiver_codec_preferences,
    sender_pipeline,
    sps_profile,
    validate_real_sdp,
)
from babycam.media.real_media_sources import check_capacity
from babycam.media.webrtc_lab import LabError, decode_message, encode_message

PROFILE = "42c028"
SDP = (
    "v=0\r\n"
    "m=video 9 UDP/TLS/RTP/SAVPF 96\r\n"
    "a=rtpmap:96 H264/90000\r\n"
    "a=fmtp:96 packetization-mode=1;profile-level-id=42e028;level-asymmetry-allowed=1\r\n"
    "m=audio 9 UDP/TLS/RTP/SAVPF 97\r\n"
)


def test_sps_profile_from_real_idr_structure():
    frame = SimpleNamespace(
        data=b"\x00\x00\x01\x67\x42\xc0\x28\x80\x00\x00\x01\x68\x80\x00\x00\x01\x65\x80",
        keyframe=True,
    )
    assert sps_profile(frame) == PROFILE


def test_sdp_never_downgrades_actual_level_or_mode():
    validate_real_sdp(SDP, PROFILE)
    for invalid in (
        SDP.replace("42e028", "42e01f"),
        SDP.replace("42e028", "640028"),
        SDP.replace("packetization-mode=1", "packetization-mode=0"),
        SDP.replace("profile-level-id=42e028", "profile-level-id=nothex"),
    ):
        with pytest.raises(LabError):
            validate_real_sdp(invalid, PROFILE)


@pytest.mark.parametrize("toc", [8, 104, 152, 248])
def test_opus_20ms_single_frame(toc):
    assert opus_packet_samples(bytes([toc, 0])) == 960


def test_opus_two_10ms_frames_and_invalid_duration():
    assert opus_packet_samples(bytes([1, 0, 0])) == 960
    for data in (b"", bytes([0, 0]), bytes([3]), bytes([3, 0]), bytes([3, 3])):
        with pytest.raises(LabError):
            opus_packet_samples(data)


def test_real_sender_has_no_local_decoder_or_test_sources():
    pipeline = sender_pipeline(PROFILE)
    assert "video_encoded" in pipeline and "audio_encoded" in pipeline
    assert "rtph264pay" in pipeline and "rtpopuspay" in pipeline
    assert "webrtcbin" in pipeline
    for element in ("openh264dec", "v4l2h264dec", "opusdec", "videotestsrc", "audiotestsrc"):
        assert element not in pipeline
    with pytest.raises(LabError):
        sender_pipeline("42c028 ! udpsink")


def test_ready_has_distinct_type_and_cannot_be_stop():
    assert REAL_ALPN != "babycam-media-lab/1"
    assert decode_message(encode_message("ready"), "ready") is None
    with pytest.raises(LabError):
        decode_message(encode_message("ready"), "stop")


def test_capacity_is_not_expanded():
    check_capacity(3, 100, 100, 4, 200)
    with pytest.raises(LabError, match="REAL_APPSRC_FULL"):
        check_capacity(4, 100, 1, 4, 200)


@pytest.mark.parametrize("profile", [b"\x42\x80\x28", b"\x42\x81\x28", b"\x42\xc1\x28"])
def test_sps_rejects_nonconstrained_or_reserved_flags(profile):
    frame = SimpleNamespace(
        data=(b"\x00\x00\x01\x67" + profile + b"\x80\x00\x00\x01\x68\x80\x00\x00\x01\x65\x80"),
        keyframe=True,
    )
    with pytest.raises(LabError, match="REAL_SPS_PROFILE"):
        sps_profile(frame)


def test_answer_rejects_baseline_and_distinguishes_level_mismatch():
    with pytest.raises(LabError, match="REAL_SDP_PROFILE_MISMATCH"):
        validate_real_sdp(SDP.replace("42e028", "428028"), PROFILE)
    with pytest.raises(LabError, match="REAL_SDP_LEVEL_TOO_LOW_OR_INVALID"):
        validate_real_sdp(SDP.replace("42e028", "42e01f"), PROFILE)
    with pytest.raises(LabError, match="REAL_PROFILE_INVALID"):
        sender_pipeline("428028")


def test_offer_caps_are_not_prefabricated():
    pipeline = sender_pipeline(PROFILE)
    # Der Payloader muss Profil/Level und die Codec-Parameter selbst ermitteln.
    for attribute in ("profile-level-id", "packetization-mode", "encoding-params"):
        assert attribute not in pipeline
    assert "aggregate-mode=none" in pipeline


def test_named_rtp_filters_are_directly_before_webrtc():
    pipeline = sender_pipeline(PROFILE)
    assert 'capsfilter name=video_rtp caps="' in pipeline
    assert 'capsfilter name=audio_rtp caps="' in pipeline
    assert pipeline.count(" ! peer.") == 2


def test_receiver_preferences_use_validated_offer_profile_and_order():
    video, audio = receiver_codec_preferences(SDP, PROFILE)
    assert "profile-level-id=(string)42e028" in video
    assert "packetization-mode=(string)1" in video
    assert "payload=(int)96" in video
    assert "encoding-name=(string)OPUS" in audio
    assert "payload=(int)97" in audio
    header, video_section, audio_section = SDP.split("m=")
    reversed_sdp = header + "m=" + audio_section + "m=" + video_section
    assert receiver_codec_preferences(reversed_sdp, PROFILE) == (audio, video)


@pytest.mark.parametrize(
    "offer",
    [
        SDP.replace(";profile-level-id=42e028", ""),
        SDP.replace("42e028", "42e01f"),
        SDP.replace("42e028", "640028"),
        SDP.replace("packetization-mode=1", "packetization-mode=0"),
    ],
)
def test_receiver_preferences_never_accept_invalid_profile(offer):
    with pytest.raises(LabError):
        receiver_codec_preferences(offer, PROFILE)
