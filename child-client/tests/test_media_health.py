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


def test_last_motion_survives_inactive_analysis():
    clock = Clock()
    health = MediaHealth(clock=clock)
    health.analysis(result(active=True), 0, 0)
    clock.now = 0.1
    health.analysis(result(), 0.1, 0.1)
    assert health.snapshot().last_motion_at == 0
    assert health.snapshot().motion_active is False


def test_encoder_progress_and_stop():
    clock = Clock()
    health = MediaHealth(clock=clock)
    health.encoder_starting()
    clock.now = 0.2
    health.encoder_frame(0, True, 100, 0.2)
    clock.now = 0.24
    health.encoder_frame(40000, False, 100, 0.24)
    assert health.snapshot().encoder_frames == 2
    assert health.snapshot().encoder_first_frame_ms == 200
    assert health.snapshot().encoder_max_gap_ms == 40
    health.encoder_stopping()
    health.encoder_stopped()
    clock.now = 2
    assert health.snapshot().reason is None
    assert health.snapshot().encoder_state == "OFF"
    assert health.snapshot().encoder_age is None


def test_missing_first_frame_timeout():
    clock = Clock()
    health = MediaHealth(clock=clock)
    health.encoder_starting()
    clock.now = 1.01
    assert health.snapshot().reason == "encoder_timeout"


def test_encoder_stale_after_first_frame():
    clock = Clock()
    health = MediaHealth(clock=clock)
    health.encoder_starting()
    clock.now = 0.1
    health.encoder_frame(0, True, 10, 0.1)
    clock.now = 1.11
    assert health.snapshot().reason == "encoder_timeout"


def test_invalid_first_keyframe_and_late_frame():
    clock = Clock()
    health = MediaHealth(clock=clock)
    health.encoder_starting()
    health.encoder_frame(0, False, 10, 0)
    assert health.snapshot().reason == "encoder_first_keyframe"
    health = MediaHealth(clock=clock)
    health.encoder_starting()
    clock.now = 1.1
    health.encoder_frame(0, True, 10, 1.1)
    assert health.snapshot().reason == "encoder_timeout"


def test_encoder_pts_gap():
    clock = Clock()
    health = MediaHealth(clock=clock)
    health.encoder_starting()
    health.encoder_frame(0, True, 10, 0)
    clock.now = 0.2
    health.encoder_frame(200000, False, 10, 0.2)
    assert health.snapshot().reason == "encoder_pts_gap"
