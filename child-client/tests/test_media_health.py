from types import SimpleNamespace

from babycam.media.media_health import MediaHealth


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def result(initialized=True, active=False):
    return SimpleNamespace(initialized=initialized, active=active)


def test_real_progress_and_stale_analysis():
    clock = Clock()
    health = MediaHealth(clock=clock)
    assert health.snapshot().state == "STARTING"
    clock.now = 0.1
    health.camera_frame(0.1)
    health.analysis(result(False), 0.1, 0.1)
    assert health.snapshot().motion_active is None
    clock.now = 0.2
    health.camera_frame(0.2)
    health.analysis(result(active=True), 0.2, 0.2)
    assert health.snapshot().state == "MONITORING"
    assert health.snapshot().motion_active is True
    clock.now = 0.6
    health.camera_frame(0.6)
    snapshot = health.snapshot()
    assert snapshot.state == "FAILED"
    assert snapshot.reason == "analysis_stale"
    assert snapshot.motion_active is None
    health.analysis(result(), 0.6, 0.6)
    assert health.snapshot().state == "FAILED"


def test_gap_and_reset_latched_even_between_checks():
    clock = Clock()
    health = MediaHealth(clock=clock)
    health.analysis(result(), 0, 0)
    clock.now = 0.5
    health.analysis(result(False), 0.5, 0.5)
    assert health.snapshot().reason == "analysis_gap"


def test_camera_stale_and_startup_timeout():
    clock = Clock()
    health = MediaHealth(clock=clock)
    clock.now = 9
    assert health.snapshot().reason == "startup_timeout"
    health = MediaHealth(clock=clock)
    health.camera_frame(9)
    clock.now = 11.1
    assert health.snapshot().reason == "camera_stale"


def test_queue_error_is_not_ready():
    health = MediaHealth()
    health.fail("analysis_queue_overflow")
    assert health.snapshot().state == "FAILED"
    assert health.snapshot().motion_active is None


def test_sensor_gap_even_when_callbacks_are_fresh():
    clock = Clock()
    health = MediaHealth(clock=clock)
    health.camera_frame(0, 100)
    health.analysis(result(), 0, 0)
    clock.now = 0.1
    health.camera_frame(0.1, 100.5)
    assert health.snapshot().reason == "sensor_gap"
