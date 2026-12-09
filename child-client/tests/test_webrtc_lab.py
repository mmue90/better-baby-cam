"""D10a: Signaling-Grenzen ohne native GStreamer-Abhängigkeit."""

import json

import pytest

from babycam.media.webrtc_lab import (
    LabError,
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
