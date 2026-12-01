import sys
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
    encoder = VideoEncoder(SimpleNamespace(device=device), queue_size=1)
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
