"""D10a: Signaling-Grenzen ohne native GStreamer-Abhängigkeit."""

import json
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from babycam.media.webrtc_lab import (
    LabError,
    Peer,
    classify_rtp_caps,
    decode_message,
    encode_message,
    ssh_command,
    validate_sdp,
)

SDP = (
    "v=0\r\n"
    "a=fingerprint:sha-256 " + ":".join(["AB"] * 32) + "\r\n"
    "m=video 9 UDP/TLS/RTP/SAVPF 96\r\n"
    "a=candidate:1 1 UDP 123 192.168.1.2 5000 typ host\r\n"
    "m=audio 9 UDP/TLS/RTP/SAVPF 97\r\n"
)


def test_signaling_roundtrip():
    for kind in ("offer", "answer"):
        assert decode_message(encode_message(kind, SDP), kind) == SDP
    for kind in ("stop", "done"):
        assert decode_message(encode_message(kind), kind) is None


@pytest.mark.parametrize(
    "sdp",
    [
        SDP.replace("UDP/TLS/RTP/SAVPF", "RTP/AVP"),
        SDP.replace("typ host", "typ relay"),
        SDP.replace("typ host", "typ srflx"),
        SDP.replace("sha-256", "sha-1"),
        SDP.replace("m=audio", "m=video"),
        SDP + "a=crypto:1 AES_CM_128_HMAC_SHA1_80 inline:key\r\n",
    ],
)
def test_reject_incompatible_sdp(sdp):
    with pytest.raises(LabError):
        validate_sdp(sdp)


@pytest.mark.parametrize(
    "raw",
    [
        b'{"type":"stop","type":"stop"}',
        b'{"type":"stop","extra":1}',
        b'{"type":"answer"}',
        b'{"type":"done"}',
        b"x" * 65537,
    ],
)
def test_invalid_signaling(raw):
    with pytest.raises(LabError):
        decode_message(raw, "stop")


def test_sdp_field_required():
    with pytest.raises(LabError):
        decode_message(json.dumps({"type": "offer"}).encode(), "offer")


@pytest.mark.parametrize("host", ["-oProxyCommand=x", "x;whoami", "x y", "x@-foo", ""])
def test_invalid_ssh_host(host):
    with pytest.raises(LabError):
        ssh_command(host)


def test_strict_ssh():
    command = ssh_command("babycam@192.168.1.10")
    assert "StrictHostKeyChecking=yes" in command
    assert "BatchMode=yes" in command
    assert command[command.index("--") + 1] == "babycam@192.168.1.10"


class FakeCaps:
    def __init__(self, value, fixed=True):
        self.value = value
        self.fixed = fixed

    def is_fixed(self):
        return self.fixed

    def is_subset(self, other):
        return self.value == other.value

    def get_structure(self, index):
        # Modelliert eine GI-Umgebung ohne nutzbare Structure-Methoden.
        raise AttributeError("StructureWrapper")


def fake_gst():
    return SimpleNamespace(
        Caps=SimpleNamespace(from_string=FakeCaps),
        PadDirection=SimpleNamespace(SRC=1),
        PadLinkReturn=SimpleNamespace(OK=0),
    )


@pytest.mark.parametrize("media,codec", [("video", "H264"), ("audio", "OPUS")])
def test_classify_caps_without_structure_wrapper(media, codec):
    caps = FakeCaps(f"application/x-rtp,media=(string){media},encoding-name=(string){codec}")
    assert classify_rtp_caps(fake_gst(), caps) == media


@pytest.mark.parametrize("caps", [None, FakeCaps("ANY", False), FakeCaps("video/x-raw")])
def test_reject_missing_unfixed_or_wrong_rtp_caps(caps):
    with pytest.raises(LabError):
        classify_rtp_caps(fake_gst(), caps)


def fake_receiver():
    peer = Peer.__new__(Peer)
    peer.gst = fake_gst()
    peer.lock = threading.Lock()
    peer.linked = set()
    peer.callback_error = None
    peer.branches = {"video": Mock(), "audio": Mock()}
    return peer


@pytest.mark.parametrize("current", [True, False])
def test_pad_link_uses_fixed_caps(current):
    peer = fake_receiver()
    pad = Mock()
    pad.get_direction.return_value = peer.gst.PadDirection.SRC
    caps = FakeCaps("application/x-rtp,media=(string)video,encoding-name=(string)H264")
    pad.get_current_caps.return_value = caps if current else None
    pad.query_caps.return_value = caps
    pad.link.return_value = 0
    peer.pad_added(None, pad)
    assert peer.linked == {"video"}
    assert peer.callback_error is None
    assert pad.query_caps.called is not current
    pad.link.assert_called_once_with(peer.branches["video"].get_static_pad.return_value)


def test_pad_failure_reports_stage_without_exception_text():
    peer = fake_receiver()
    pad = Mock()
    pad.get_direction.return_value = peer.gst.PadDirection.SRC
    pad.get_current_caps.side_effect = RuntimeError("Nicht protokollieren: private SDP")
    peer.pad_added(None, pad)
    assert peer.callback_error == "current_caps: RuntimeError"
    pad.link.assert_not_called()


def test_link_error_and_duplicate_track_are_reported():
    peer = fake_receiver()
    pad = Mock()
    pad.get_direction.return_value = peer.gst.PadDirection.SRC
    pad.get_current_caps.return_value = FakeCaps(
        "application/x-rtp,media=(string)audio,encoding-name=(string)OPUS"
    )
    pad.link.return_value = -4
    peer.pad_added(None, pad)
    assert peer.callback_error == "link_audio: RTP-Verknüpfung fehlgeschlagen (Code -4)"
    assert not peer.linked
    peer.callback_error = None
    pad.link.return_value = 0
    peer.pad_added(None, pad)
    peer.pad_added(None, pad)
    assert peer.callback_error == "link_audio: Doppelter RTP-Track"


def test_rtp_receiver_configures_both_recvonly_transceivers():
    peer = fake_receiver()
    peer.rtp_only = True
    peer.rtc = SimpleNamespace(WebRTCRTPTransceiverDirection=SimpleNamespace(RECVONLY=2))
    peer.peer = Mock()
    first, second = Mock(), Mock()
    peer.peer.emit.side_effect = [first, second]
    preferences = ("video-caps", "audio-caps")
    peer.configure_rtp_receiver(preferences)
    calls = peer.peer.emit.call_args_list
    assert [call.args[:2] for call in calls] == [("add-transceiver", 2)] * 2
    assert [call.args[2].value for call in calls] == list(preferences)
    first.set_property.assert_called_once_with("codec-preferences", calls[0].args[2])
    second.set_property.assert_called_once_with("codec-preferences", calls[1].args[2])


def test_rtp_receiver_rejects_missing_transceiver():
    peer = fake_receiver()
    peer.rtp_only = True
    peer.rtc = SimpleNamespace(WebRTCRTPTransceiverDirection=SimpleNamespace(RECVONLY=2))
    peer.peer = Mock()
    peer.peer.emit.return_value = None
    with pytest.raises(LabError, match="RUNTIME_RECEIVER_TRANSCEIVER"):
        peer.configure_rtp_receiver(("video-caps", "audio-caps"))
