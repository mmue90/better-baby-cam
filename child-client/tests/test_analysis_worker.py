from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from babycam.media.analysis_worker import AnalysisWorker


def test_sampling_copy_and_timestamp_error():
    health = Mock()
    worker = AnalysisWorker(Mock(), Mock(), health)
    request = Mock()
    pixels = np.full((360, 320), 80, dtype=np.uint8)
    request.make_array.return_value = pixels
    request.get_metadata.return_value = {"SensorTimestamp": 100_000_000}
    worker._on_frame(request)
    pixels[:] = 0
    _, captured = worker._queue.get_nowait()
    assert captured.shape == (240, 320)
    assert captured.min() == 80
    request.get_metadata.return_value = {"SensorTimestamp": 140_000_000}
    worker._on_frame(request)
    assert worker._queue.empty()
    worker._on_frame(request)
    health.fail.assert_called_once_with("sensor_timestamp")


def test_queue_overflow_is_fault():
    health = Mock()
    worker = AnalysisWorker(Mock(), Mock(), health)
    request = Mock()
    request.make_array.return_value = np.zeros((360, 320), dtype=np.uint8)
    for i in range(3):
        request.get_metadata.return_value = {"SensorTimestamp": i * 120_000_000}
        worker._on_frame(request)
    health.fail.assert_called_once_with("analysis_queue_overflow")


def test_worker_lifecycle():
    received = Event()
    health = Mock()
    health.analysis.side_effect = lambda *args: received.set()
    device = SimpleNamespace(post_callback=None)
    worker = AnalysisWorker(SimpleNamespace(device=device), Mock(), health)
    request = Mock()
    request.make_array.return_value = np.zeros((360, 320), dtype=np.uint8)
    request.get_metadata.return_value = {"SensorTimestamp": 100}
    try:
        worker.start()
        device.post_callback(request)
        assert received.wait(timeout=2)
    finally:
        worker.close()
    assert device.post_callback is None
    assert not worker._thread.is_alive()


def test_old_luma_format_is_camera_fault():
    health = Mock()
    worker = AnalysisWorker(Mock(), Mock(), health)
    request = Mock()
    request.make_array.return_value = np.zeros((270, 320), dtype=np.uint8)
    request.get_metadata.return_value = {"SensorTimestamp": 100}
    worker._on_frame(request)
    health.fail.assert_called_once_with("camera_callback_error")
    assert worker._queue.empty()
