from unittest.mock import Mock

import numpy as np
import pytest

from babycam.media.camera import Camera


def test_capture_and_release():
    device = Mock()
    request = device.capture_request.return_value
    request.get_metadata.return_value = {"SensorTimestamp": 100}
    request.make_array.return_value = np.zeros((270, 320), dtype=np.uint8)
    with Camera(lambda: device) as camera:
        frame = camera.capture_luma()
        assert frame.pixels.shape == (180, 320)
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
