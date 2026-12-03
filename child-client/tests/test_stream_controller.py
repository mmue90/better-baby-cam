from queue import Queue
from threading import Event
from time import monotonic, sleep
from types import SimpleNamespace

import pytest

from babycam.media.media_health import MediaHealth
from babycam.media.stream_controller import StreamController


class FakeEncoder:
    def __init__(self):
        self.failed = Event()
        self.frames = Queue()
        self.starts = 0
        self.stops = 0
        self.fail_start = False
        self.fail_stop = False

    def start(self):
        self.starts += 1
        if self.fail_start:
            raise OSError("Startfehler")

    def read(self, timeout):
        if self.failed.is_set():
            raise RuntimeError("Ausgabefehler")
        return self.frames.get(timeout=timeout)

    def stop(self):
        self.stops += 1
        if self.fail_stop:
            raise OSError("Stoppfehler")


def initialized_health():
    health = MediaHealth(analysis_timeout=5)
    now = monotonic()
    health.camera_frame(now)
    health.analysis(SimpleNamespace(initialized=True, active=True), now, now)
    return health


def wait_for(predicate):
    deadline = monotonic() + 1
    while not predicate() and monotonic() < deadline:
        sleep(0.005)
    assert predicate()


def test_start_drain_stop_restart():
    encoder = FakeEncoder()
    health = initialized_health()
    controller = StreamController(encoder, health)
    try:
        controller.reconcile(False)
        assert encoder.starts == 0
        controller.reconcile(True)
        controller.reconcile(True)
        assert encoder.starts == 1
        encoder.frames.put(SimpleNamespace(timestamp_us=0, keyframe=True, data=b"x"))
        encoder.frames.put(SimpleNamespace(timestamp_us=40000, keyframe=False, data=b"x"))
        wait_for(lambda: health.snapshot().encoder_frames == 2)
        assert health.snapshot().encoder_state == "ACTIVE"
        controller.reconcile(False)
        controller.reconcile(False)
        assert encoder.stops == 1
        assert health.snapshot().encoder_state == "OFF"
        assert health.snapshot().encoder_age is None
        controller.reconcile(True)
        encoder.frames.put(SimpleNamespace(timestamp_us=0, keyframe=True, data=b"x"))
        wait_for(lambda: health.snapshot().encoder_frames == 1)
        assert health.snapshot().encoder_cycles == 2
    finally:
        controller.close()
    assert encoder.stops == 2


def test_start_rejects_uninitialized_analysis():
    encoder = FakeEncoder()
    controller = StreamController(encoder, MediaHealth())
    with pytest.raises(RuntimeError, match="gültige"):
        controller.start()
    assert encoder.starts == 0


def test_start_failure_cleanup():
    encoder = FakeEncoder()
    encoder.fail_start = True
    health = initialized_health()
    controller = StreamController(encoder, health)
    with pytest.raises(OSError):
        controller.start()
    controller.close()
    assert encoder.stops == 1
    assert health.snapshot().reason == "encoder_start_error"
    with pytest.raises(RuntimeError, match="Prozessneustart"):
        controller.start()


def test_stop_failure_not_retried():
    encoder = FakeEncoder()
    encoder.fail_stop = True
    health = initialized_health()
    controller = StreamController(encoder, health)
    controller.start()
    with pytest.raises(OSError):
        controller.stop()
    controller.close()
    assert encoder.stops == 1
    assert health.snapshot().reason == "encoder_stop_error"
    with pytest.raises(RuntimeError):
        controller.start()


def test_output_failure():
    encoder = FakeEncoder()
    health = initialized_health()
    controller = StreamController(encoder, health)
    try:
        controller.start()
        encoder.failed.set()
        wait_for(lambda: health.snapshot().state == "FAILED")
        assert health.snapshot().reason == "encoder_output_error"
    finally:
        controller.close()
