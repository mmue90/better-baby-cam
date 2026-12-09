"""D8b.3: getrennte Videolebenszyklen ohne echte Kamera oder Encoder."""

from threading import Event, Thread, get_ident
from time import monotonic, sleep
from types import SimpleNamespace

import numpy as np
import pytest

from babycam.common.config import MediaConfig, MotionConfig
from babycam.media.component_health import ComponentGeneration
from babycam.media.recovery import BACKOFF
from babycam.media.video_components import VideoComponents
from babycam.media.video_encoder import EncodedFrame


class CameraDouble:
    def __init__(self, owner):
        self.owner = owner
        self.device = SimpleNamespace(post_callback=None)
        self.cleanup_safe = True
        self.running = False
        self.sensor = 0

    def start(self):
        assert get_ident() == self.owner.thread
        assert self.owner.live == 0
        self.owner.opened += 1
        self.owner.live += 1
        self.cleanup_safe = False
        self.running = True

    def close(self):
        assert get_ident() == self.owner.thread
        assert self.device.post_callback is None
        assert self.owner.encoder_live == 0
        self.running = False
        self.owner.live -= 1
        self.owner.closed += 1
        self.cleanup_safe = True

    def frame(self, *, repeated=False):
        if not self.running or self.device.post_callback is None:
            return
        if not repeated:
            self.sensor += 40_000_000
        pixels = np.zeros((360, 320), dtype=np.uint8)
        # Ein lokaler Bildwechsel bleibt auch im 10-Hz-Abtastraster sichtbar.
        if self.owner.moving:
            pixels[:100, :100] = 100
        request = SimpleNamespace(
            get_metadata=lambda: {"SensorTimestamp": self.sensor},
            make_array=lambda stream: pixels,
        )
        self.device.post_callback(request)


class EncoderDouble:
    def __init__(self, owner, camera):
        self.owner = owner
        self.camera = camera
        self.failed = Event()
        self.running = False
        self.count = 0

    def start(self):
        assert get_ident() == self.owner.thread
        assert self.camera.running and self.owner.encoder_live == 0
        self.owner.encoder_started += 1
        self.owner.encoder_live += 1
        self.running = True

    def read(self, timeout=0.05):
        assert get_ident() != self.owner.thread
        sleep(0.01)
        if self.owner.encoder_fail:
            raise RuntimeError("simulierter Ausgabefehler")
        self.count += 1
        return EncodedFrame(
            b"synthetic", self.count * 40_000, self.count == 1 and not self.owner.no_keyframe
        )

    def stop(self):
        assert get_ident() == self.owner.thread
        if self.owner.encoder_cleanup_fail:
            raise RuntimeError("simulierter Encoder-Stoppfehler")
        assert self.running
        self.running = False
        self.owner.encoder_live -= 1
        self.owner.encoder_stopped += 1


class Devices:
    def __init__(self):
        self.thread = get_ident()
        self.cameras = []
        self.encoders = []
        self.opened = self.closed = self.live = 0
        self.encoder_started = self.encoder_stopped = self.encoder_live = 0
        self.encoder_fail = self.encoder_cleanup_fail = self.no_keyframe = False
        self.moving = False

    def camera(self):
        result = CameraDouble(self)
        self.cameras.append(result)
        return result

    def encoder(self, camera):
        result = EncoderDouble(self, camera)
        self.encoders.append(result)
        return result

    def frame(self):
        if self.cameras:
            self.cameras[-1].frame()


class Detectors:
    def __init__(self):
        self.created = 0
        self.fail = self.block = False
        self.entered = Event()
        self.release = Event()

    def __call__(self, **kwargs):
        self.created += 1
        return SimpleNamespace(update=self.update)

    def update(self, pixels, received):
        assert pixels.shape == (240, 320)
        if self.block:
            self.entered.set()
            if not self.release.wait(5):
                raise RuntimeError("Testfreigabe fehlt")
        if self.fail:
            raise RuntimeError("simulierter Motion-Fehler")
        return SimpleNamespace(initialized=True, active=True)


def setup_video(*, real_detector=False):
    devices = Devices()
    detectors = Detectors()
    clock = SimpleNamespace(now=10.0)
    kwargs = {} if real_detector else {"detector_factory": detectors}
    video = VideoComponents(
        MediaConfig(motion=MotionConfig(warmup=0.0, duration=0.0)),
        camera_factory=devices.camera,
        encoder_factory=devices.encoder,
        recovery_clock=lambda: clock.now,
        **kwargs,
    )
    video.start()
    return video, devices, detectors, clock


def wait_report(video, devices, predicate, *, grant=False):
    deadline = monotonic() + 4
    while monotonic() < deadline:
        devices.frame()
        if grant:
            video.request_encoder(video._source.generation, True)
        result = video.poll()
        if predicate(result):
            return result
        sleep(0.012)
    raise AssertionError("Erwarteter Zustand nicht erreicht")


def healthy(video, devices, *, grant=False, generation=1, motion_generation=1):
    def ready(report):
        return (
            report.source.generation == generation
            and report.source.recovery_phase == "HEALTHY"
            and report.motion is not None
            and report.motion.generation == motion_generation
            and report.motion.recovery_phase == "HEALTHY"
            and report.active is not None
            and (not grant or report.encoder.state == "ACTIVE")
        )

    return wait_report(video, devices, ready, grant=grant)


def test_real_motion_and_explicit_encoder_start_stop():
    video, devices, _, _ = setup_video(real_detector=True)
    try:
        initial = healthy(video, devices)
        assert initial.active is False
        assert initial.encoder.state == "OFF"
        assert devices.encoder_started == 0
        devices.moving = True
        wait_report(video, devices, lambda r: r.active is True)
        assert devices.encoder_started == 0
        active = healthy(video, devices, grant=True)
        assert active.encoder.generation == ComponentGeneration(1, 1)
        assert video.request_encoder(1, False)
        off = wait_report(video, devices, lambda r: r.encoder.state == "OFF")
        assert off.source.generation == 1
        assert off.motion.generation == 1
        assert devices.encoder_stopped == 1
        next_cycle = healthy(video, devices, grant=True)
        assert next_cycle.encoder.generation == ComponentGeneration(1, 2)
        assert devices.opened == 1
    finally:
        video.close()
    assert devices.live == devices.encoder_live == 0
    video.close()


def test_motion_failure_keeps_camera_callback_and_encoder():
    video, devices, detectors, clock = setup_video()
    try:
        initial = healthy(video, devices, grant=True)
        callback = devices.cameras[0].device.post_callback
        old_worker = video._source.worker.motion.worker
        detectors.fail = True
        failed = wait_report(
            video,
            devices,
            lambda r: r.motion is not None and r.motion.recovery_phase == "BACKOFF",
            grant=True,
        )
        assert failed.motion.snapshot.reason == "motion_analysis_error"
        assert failed.active is None and failed.last_event is None
        assert failed.encoder.state == "ACTIVE"
        assert failed.encoder.generation == initial.encoder.generation
        detectors.fail = False
        clock.now += 1.01
        recovered = healthy(video, devices, grant=True, motion_generation=2)
        assert recovered.encoder.generation == initial.encoder.generation
        assert recovered.encoder.frames > initial.encoder.frames
        assert recovered.source.snapshot.count > initial.source.snapshot.count
        assert old_worker.finished and old_worker.cleanup_safe.is_set()
        assert devices.cameras[0].device.post_callback is callback
        assert devices.opened == devices.encoder_started == 1
    finally:
        video.close()


def test_blocked_motion_does_not_restart_camera_or_encoder():
    video, devices, detectors, clock = setup_video()
    try:
        initial = healthy(video, devices, grant=True)
        detectors.block = True
        wait_report(video, devices, lambda r: detectors.entered.is_set(), grant=True)
        failed = wait_report(
            video,
            devices,
            lambda r: r.motion is not None and r.motion.recovery_phase == "BACKOFF",
            grant=True,
        )
        assert failed.motion.snapshot.reason == "motion_queue_overflow"
        clock.now += 6.1
        blocked = wait_report(
            video, devices, lambda r: r.motion.recovery_phase == "BLOCKED", grant=True
        )
        assert blocked.active is None
        detectors.block = False
        detectors.release.set()
        clock.now += 100
        later = wait_report(
            video,
            devices,
            lambda r: r.encoder.frames > blocked.encoder.frames + 5,
            grant=True,
        )
        assert later.motion.recovery_phase == "BLOCKED"
        assert later.encoder.generation == initial.encoder.generation
        assert devices.opened == devices.encoder_started == detectors.created == 1
    finally:
        detectors.release.set()
        video.close()


def test_encoder_failure_retries_without_restarting_camera_or_motion():
    video, devices, detectors, clock = setup_video()
    try:
        initial = healthy(video, devices, grant=True)
        devices.encoder_fail = True
        failed = wait_report(video, devices, lambda r: r.encoder.state == "BACKOFF", grant=True)
        assert failed.encoder.reason == "encoder_output_error"
        assert failed.encoder.retry_in == 1
        assert failed.motion.recovery_phase == "HEALTHY"
        assert failed.active is True
        assert devices.encoder_live == 0
        devices.encoder_fail = False
        video.request_encoder(1, False)
        clock.now += 1.01
        wait_report(
            video, devices, lambda r: r.source.snapshot.count > failed.source.snapshot.count
        )
        assert devices.encoder_started == 1
        recovered = healthy(video, devices, grant=True)
        assert recovered.encoder.generation == ComponentGeneration(1, 2)
        assert recovered.encoder.retry_count == 1
        assert recovered.motion.generation == initial.motion.generation
        assert devices.opened == detectors.created == 1
    finally:
        video.close()


def test_encoder_budget_exhaustion_not_reset_by_grant_toggle():
    video, devices, detectors, clock = setup_video()
    try:
        healthy(video, devices)
        devices.no_keyframe = True
        for index, delay in enumerate(BACKOFF, 1):
            failed = wait_report(
                video,
                devices,
                lambda r, index=index: (
                    r.encoder.state == "BACKOFF" and r.encoder.generation.component == index
                ),
                grant=True,
            )
            assert failed.encoder.reason == "encoder_first_keyframe"
            assert failed.encoder.retry_in == delay
            video.request_encoder(1, False)
            clock.now += delay + 0.01
            assert video.poll().encoder.state == "BACKOFF"
        exhausted = wait_report(
            video, devices, lambda r: r.encoder.state == "EXHAUSTED", grant=True
        )
        assert exhausted.encoder.generation == ComponentGeneration(1, 6)
        clock.now += 100
        later = wait_report(
            video,
            devices,
            lambda r: r.source.snapshot.count > exhausted.source.snapshot.count + 3,
            grant=True,
        )
        assert later.encoder.state == "EXHAUSTED"
        assert devices.encoder_started == devices.encoder_stopped == 6
        assert devices.opened == detectors.created == 1
    finally:
        video.close()


def test_encoder_cleanup_failure_blocks_shared_hardware():
    video, devices, _, clock = setup_video()
    healthy(video, devices, grant=True)
    devices.encoder_cleanup_fail = True
    devices.encoder_fail = True
    failed = wait_report(video, devices, lambda r: r.source.recovery_phase == "BLOCKED")
    assert failed.encoder.state == "BLOCKED"
    assert failed.active is None
    clock.now += 100
    assert video.poll().source.generation == 1
    assert devices.opened == devices.encoder_started == 1
    assert devices.closed == 0
    assert devices.cameras[0].device.post_callback is None
    with pytest.raises(RuntimeError, match="Cleanup"):
        video.close()
    with pytest.raises(RuntimeError, match="Cleanup"):
        video.close()


def test_camera_failure_invalidates_children_and_old_grant():
    video, devices, _, clock = setup_video()
    try:
        healthy(video, devices, grant=True)
        old = devices.cameras[0]
        old_callback = old.device.post_callback
        old.frame(repeated=True)
        failed = video.poll()
        assert failed.source.snapshot.reason == "camera_sensor_gap"
        assert failed.active is None
        assert devices.closed == devices.encoder_stopped == 1
        clock.now += 1.01
        recovered = healthy(video, devices, generation=2)
        assert recovered.encoder.state == "OFF"
        assert recovered.motion.snapshot.generation == ComponentGeneration(2, 1)
        assert not video.request_encoder(1, True)
        # Ein verspäteter Callback darf die neue Quelle nicht verändern.
        old_callback(None)
        assert video.poll().source.recovery_phase == "HEALTHY"
        assert devices.encoder_started == 1
        active = healthy(video, devices, grant=True, generation=2)
        assert active.encoder.generation == ComponentGeneration(2, 1)
    finally:
        video.close()


def test_local_lease_expiry_stops_encoder_without_stopping_analysis():
    video, devices, _, _ = setup_video()
    try:
        initial = healthy(video, devices, grant=True)
        off = wait_report(video, devices, lambda r: r.encoder.state == "OFF")
        assert off.source.generation == off.motion.generation == 1
        assert off.motion.recovery_phase == "HEALTHY"
        assert off.source.snapshot.count > initial.source.snapshot.count
        assert devices.encoder_stopped == 1
    finally:
        video.close()


def test_native_lifecycle_rejects_other_control_thread():
    video, devices, _, _ = setup_video()
    errors = []

    def wrong_thread():
        try:
            video.poll()
        except RuntimeError as exc:
            errors.append(str(exc))

    thread = Thread(target=wrong_thread)
    thread.start()
    thread.join(timeout=2)
    try:
        assert errors == ["Kameraoperation außerhalb des Steuerthreads"]
        healthy(video, devices)
    finally:
        video.close()
