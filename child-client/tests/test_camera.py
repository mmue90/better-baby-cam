from unittest.mock import Mock

import numpy as np
import pytest

from babycam.media.camera import Camera, copy_luma


def test_capture_and_release():
    device = Mock()
    request = device.capture_request.return_value
    request.get_metadata.return_value = {"SensorTimestamp": 100}
    request.make_array.return_value = np.zeros((360, 320), dtype=np.uint8)
    with Camera(lambda: device) as camera:
        frame = camera.capture_luma()
        assert frame.pixels.shape == (240, 320)
        assert frame.sensor_timestamp_ns == 100
        with pytest.raises(RuntimeError):
            camera.capture_luma()
    assert request.release.call_count == 2
    device.stop.assert_called_once()
    device.close.assert_called_once()


def test_start_failure_closes_device():
    device = Mock()
    device.start.side_effect = RuntimeError("Fehler")
    camera = Camera(lambda: device)
    with pytest.raises(RuntimeError):
        camera.start()
    device.close.assert_called_once()


def test_full_sensor_configuration():
    device = Mock()
    with Camera(lambda: device):
        device.create_video_configuration.assert_called_once_with(
            main={"size": (1640, 1232), "format": "YUV420"},
            lores={"size": (320, 240), "format": "YUV420"},
            sensor={"output_size": (1640, 1232), "bit_depth": 10},
            controls={
                "FrameDurationLimits": (40000, 40000),
                "ScalerCrop": (8, 8, 3280, 2464),
            },
            buffer_count=4,
        )
        device.configure.assert_called_once_with(device.create_video_configuration.return_value)


def test_luma_includes_bottom_rows_without_chroma_or_padding():
    request = Mock()
    raw = np.full((360, 352), 200, dtype=np.uint8)
    raw[:240, :320] = 80
    raw[180:240, :320] = 140
    request.make_array.return_value = raw
    pixels = copy_luma(request)
    raw[:] = 0
    assert pixels.shape == (240, 320)
    assert np.all(pixels[:180] == 80)
    assert np.all(pixels[180:] == 140)


@pytest.mark.parametrize(
    "shape,dtype",
    [((270, 320), np.uint8), ((360, 319), np.uint8), ((360, 320), np.uint16)],
)
def test_invalid_luma_rejected(shape, dtype):
    request = Mock()
    request.make_array.return_value = np.zeros(shape, dtype=dtype)
    with pytest.raises(RuntimeError, match="Lores"):
        copy_luma(request)
