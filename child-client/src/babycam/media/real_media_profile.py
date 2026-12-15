"""D10c: enger echter Laborprofilvertrag; keine Änderung des synthetischen Modus."""

import re

from babycam.media.d10b_sources import START_CODE, validate_video_au
from babycam.media.webrtc_lab import LabError

REAL_ALPN = "babycam-real-media-lab/3"


def constrained_baseline(value):
    # RFC 6184: 0x42, Profil-IOP x1xx0000. Nur dieses Encoderprofil zulassen.
    return len(value) == 3 and value[0] == 66 and value[1] & 0x4F == 0x40


def sps_profile(frame):
    if not validate_video_au(frame, first=True):
        raise LabError("REAL_IDR_REQUIRED")
    starts = list(START_CODE.finditer(frame.data))
    profiles = set()
    for i, start in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(frame.data)
        if frame.data[start.end()] & 31 == 7:
            if end - start.end() < 4:
                raise LabError("REAL_SPS_SHORT")
            value = frame.data[start.end() + 1 : start.end() + 4]
            if not constrained_baseline(value) or not 40 <= value[2] <= 42:
                raise LabError("REAL_SPS_PROFILE")
            profiles.add(value.hex())
    if len(profiles) != 1:
        raise LabError("REAL_SPS_AMBIGUOUS")
    return profiles.pop()


def validate_real_sdp(sdp, profile):
    # Keine SDP-Umschreibung und kein stilles Herabsetzen des tatsächlichen Levels.
    video = None
    for part in sdp.split("m=")[1:]:
        if part.startswith("video "):
            if video is not None:
                raise LabError("REAL_SDP_VIDEO")
            video = part.splitlines()
    if not video or "96" not in video[0].split()[3:]:
        # Nach split("m="): video PORT TRANSPORT PAYLOAD...
        raise LabError("REAL_SDP_PAYLOAD")
    if "a=rtpmap:96 H264/90000" not in video:
        # Codec-Name ist nicht case-sensitiv.
        if not any(line.lower() == "a=rtpmap:96 h264/90000" for line in video):
            raise LabError("REAL_SDP_CODEC")
    fmtp = [line[10:] for line in video if line.startswith("a=fmtp:96 ")]
    if len(fmtp) != 1:
        raise LabError("REAL_SDP_FMTP")
    fields = {}
    for pair in fmtp[0].split(";"):
        key, sep, value = pair.strip().partition("=")
        if not sep or key in fields:
            raise LabError("REAL_SDP_FMTP")
        fields[key] = value
    selected = fields.get("profile-level-id", "")
    if not re.fullmatch(r"[0-9a-fA-F]{6}", selected):
        raise LabError("REAL_SDP_PROFILE")
    actual, negotiated = bytes.fromhex(profile), bytes.fromhex(selected)
    if not constrained_baseline(actual) or not constrained_baseline(negotiated):
        raise LabError("REAL_SDP_PROFILE_MISMATCH")
    if negotiated[2] not in (40, 41, 42, 50, 51, 52) or negotiated[2] < actual[2]:
        raise LabError("REAL_SDP_LEVEL_TOO_LOW_OR_INVALID")
    if fields.get("packetization-mode") != "1":
        raise LabError("REAL_SDP_PACKETIZATION")
    return selected.lower()


def opus_packet_samples(data):
    # RFC 6716 TOC: Anzahl und Dauer der kodierten Frames, nicht Gst-Bufferdauer.
    if not data:
        raise LabError("REAL_OPUS_EMPTY")
    config, code = data[0] >> 3, data[0] & 3
    if config < 12:
        samples = (480, 960, 1920, 2880)[config & 3]
    elif config < 16:
        samples = (480, 960)[config & 1]
    else:
        samples = (120, 240, 480, 960)[config & 3]
    if code == 3:
        if len(data) < 2:
            raise LabError("REAL_OPUS_TOC")
        count = data[1] & 63
    else:
        count = 1 if code == 0 else 2
    if count < 1 or samples * count != 960:
        raise LabError("REAL_OPUS_DURATION")
    return samples * count


def real_caps(profile):
    if not re.fullmatch(r"42[0-9a-f]{2}2[89a]", profile) or not constrained_baseline(
        bytes.fromhex(profile)
    ):
        raise LabError("REAL_PROFILE_INVALID")
    return {
        "video": (
            "application/x-rtp,media=(string)video,encoding-name=(string)H264,"
            "clock-rate=(int)90000,payload=(int)96"
        ),
        "audio": (
            "application/x-rtp,media=(string)audio,encoding-name=(string)OPUS,"
            "clock-rate=(int)48000,payload=(int)97"
        ),
    }


def receiver_codec_preferences(offer, profile):
    """Nur für den RTP-only-Laborempfänger; keine Dekoderfähigkeit behaupten."""
    selected = validate_real_sdp(offer, profile)
    caps = real_caps(profile)
    caps["video"] += f",packetization-mode=(string)1,profile-level-id=(string){selected}"
    # Transceiver-Reihenfolge entspricht den validierten Medienabschnitten des Offers.
    order = [part.split()[0] for part in offer.split("m=")[1:]]
    if len(order) != 2 or set(order) != set(caps):
        raise LabError("RUNTIME_RECEIVER_MEDIA_ORDER")
    return tuple(caps[kind] for kind in order)


def sender_pipeline(profile):
    caps = real_caps(profile)
    video_caps, audio_caps = caps["video"], caps["audio"]
    return (
        "webrtcbin name=peer bundle-policy=max-bundle "
        "appsrc name=video_encoded is-live=true format=time block=false "
        "max-buffers=4 max-bytes=4194304 max-time=0 "
        'caps="video/x-h264,stream-format=byte-stream,alignment=au,framerate=25/1" ! '
        "h264parse ! rtph264pay pt=96 config-interval=-1 aggregate-mode=none mtu=1200 ! "
        f'capsfilter name=video_rtp caps="{video_caps}" ! peer. '
        "appsrc name=audio_encoded is-live=true format=time block=false "
        "max-buffers=8 max-bytes=32768 max-time=0 "
        'caps="audio/x-opus,channel-mapping-family=(int)0,channels=(int)1,rate=(int)48000" ! '
        "rtpopuspay pt=97 mtu=1200 ! "
        f'capsfilter name=audio_rtp caps="{audio_caps}" ! peer.'
    )
