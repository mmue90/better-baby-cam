import sys
from threading import Lock
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock

import pytest

from babycam.media.video_encoder import VideoEncoder


def test_encoder_queue(monkeypatch):
    class Output:
        recording = True

    encoders = ModuleType("picamera2.encoders")
    encoders.H264Encoder = Mock()
    outputs = ModuleType("picamera2.outputs")
    outputs.Output = Output
    monkeypatch.setitem(sys.modules, "picamera2", ModuleType("picamera2"))
    monkeypatch.setitem(sys.modules, "picamera2.encoders", encoders)
    monkeypatch.setitem(sys.modules, "picamera2.outputs", outputs)
    device = Mock()
    encoder = VideoEncoder(SimpleNamespace(device=device), queue_size=1, detach_before_stop=False)
    encoder.start()
    output = device.start_encoder.call_args.args[1]
    output.outputframe(b"frame", True, 0)
    frame = encoder.read()
    assert frame.data == b"frame"
    assert frame.keyframe
    assert frame.timestamp_us == 0
    output.outputframe(b"one", False, 40000)
    output.outputframe(b"two", False, 80000)
    assert encoder.failed.is_set()
    with pytest.raises(RuntimeError):
        encoder.read()
    encoder.stop()
    assert encoder.frames.empty()
    device.stop_encoder.assert_called_once()


def test_detach_before_stop(monkeypatch):
    monkeypatch.setattr("babycam.media.video_encoder.version", lambda _: "0.3.39")
    codec = Mock()
    codec.running = False
    device = SimpleNamespace(encoders={codec}, lock=Lock())
    encoder = VideoEncoder(SimpleNamespace(device=device))
    encoder._encoder = codec

    def stop_codec():
        assert codec not in device.encoders
        assert not device.lock.locked()

    codec.stop.side_effect = stop_codec
    encoder.stop()
    codec.stop.assert_called_once()
    assert encoder._encoder is None
    assert not encoder.failed.is_set()
    encoder.stop()
    codec.stop.assert_called_once()


def test_unknown_version_rejected(monkeypatch):
    monkeypatch.setattr("babycam.media.video_encoder.version", lambda _: "0.3.40")
    device = Mock()
    encoder = VideoEncoder(SimpleNamespace(device=device))
    with pytest.raises(RuntimeError, match="nicht validiert"):
        encoder.start()
    device.start_encoder.assert_not_called()


def test_stop_failure_prevents_restart(monkeypatch):
    monkeypatch.setattr("babycam.media.video_encoder.version", lambda _: "0.3.39")
    codec = Mock()
    codec.stop.side_effect = OSError("V4L2")
    device = SimpleNamespace(encoders={codec}, lock=Lock())
    encoder = VideoEncoder(SimpleNamespace(device=device))
    encoder._encoder = codec
    with pytest.raises(OSError):
        encoder.stop()
    assert encoder.failed.is_set()
    assert codec not in device.encoders
    with pytest.raises(RuntimeError, match="neu starten"):
        encoder.start()
