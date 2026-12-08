import numpy as np
import pytest

from babycam.media.motion_detector import MotionDetector


def test_persistent_motion_and_clear():
    detector = MotionDetector(warmup=0)
    base = np.full((240, 320), 80, dtype=np.uint8)
    moved = base.copy()
    moved[20:40, 20:40] = 140
    assert not detector.update(base, 0).initialized
    assert not detector.update(moved, 0.1).active
    assert not detector.update(moved, 0.2).active
    assert detector.update(moved, 0.31).active
    # Rückkehr zur Ausgangslage ist ebenfalls eine aktuelle Änderung.
    detector.update(base, 0.4)
    assert not detector.update(base, 0.5).active


def test_global_light_and_gap():
    detector = MotionDetector(warmup=0)
    base = np.full((240, 320), 80, dtype=np.uint8)
    detector.update(base, 0)
    assert detector.update(base + 40, 0.1).score == 0
    assert not detector.update(base, 1).initialized
    with pytest.raises(ValueError):
        detector.update(base, 1)


def test_roi_and_reset():
    roi = np.zeros((240, 320), dtype=bool)
    roi[:20, :20] = True
    detector = MotionDetector(roi=roi, warmup=0)
    base = np.zeros((240, 320), dtype=np.uint8)
    moved = base.copy()
    moved[50:80, 50:80] = 100
    detector.update(base, 0)
    assert detector.update(moved, 0.1).score == 0
    detector.reset()
    assert not detector.update(moved, 0.2).initialized


def test_static_scene_change_expires():
    detector = MotionDetector(warmup=0)
    base = np.full((240, 320), 80, dtype=np.uint8)
    moved = base.copy()
    moved[20:40, 20:40] = 140
    detector.update(base, 0)
    detector.update(moved, 0.1)
    assert detector.update(moved, 0.31).active
    for i in range(4, 101):
        result = detector.update(moved, i / 10)
        if i >= 7:
            assert not result.active
    assert result.background_score == 0


def test_warmup_and_reset():
    detector = MotionDetector()
    base = np.full((240, 320), 80, dtype=np.uint8)
    for i in range(20):
        assert not detector.update(base, i / 10).initialized
    assert detector.update(base, 2).initialized
    assert not detector.update(base, 2.5).initialized


def test_continuous_motion():
    detector = MotionDetector(warmup=0)
    base = np.full((240, 320), 80, dtype=np.uint8)
    detector.update(base, 0)
    # Bei der größeren Analysefläche muss die synthetische Änderung >0,5 % bleiben.
    for i in range(1, 21):
        frame = base.copy()
        frame[20:40, i * 12 : i * 12 + 30] = 160
        result = detector.update(frame, i / 10)
    assert result.active


def test_motion_in_new_lower_image_area():
    detector = MotionDetector(warmup=0)
    base = np.full((240, 320), 80, dtype=np.uint8)
    moved = base.copy()
    moved[200:224, 40:64] = 160
    detector.update(base, 0)
    detector.update(moved, 0.1)
    assert detector.update(moved, 0.31).active


def test_new_roi_geometry_and_rejection_of_old_geometry():
    roi = np.zeros((240, 320), dtype=bool)
    roi[200:224, 40:64] = True
    detector = MotionDetector(roi=roi, warmup=0)
    base = np.full((240, 320), 80, dtype=np.uint8)
    moved = base.copy()
    moved[200:224, 40:64] = 160
    detector.update(base, 0)
    assert detector.update(moved, 0.1).score == 1
    with pytest.raises(ValueError):
        MotionDetector(roi=np.ones((180, 320), dtype=bool))
    with pytest.raises(ValueError):
        detector.update(np.zeros((180, 320), dtype=np.uint8), 0.2)
