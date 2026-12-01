import numpy as np
import pytest

from babycam.media.motion_detector import MotionDetector


def test_persistent_motion_and_clear():
    detector = MotionDetector()
    base = np.full((180, 320), 80, dtype=np.uint8)
    moved = base.copy()
    moved[20:40, 20:40] = 140
    assert not detector.update(base, 0).initialized
    assert not detector.update(moved, 0.1).active
    assert not detector.update(moved, 0.2).active
    assert detector.update(moved, 0.31).active
    assert not detector.update(base, 0.4).active


def test_global_light_and_gap():
    detector = MotionDetector()
    base = np.full((180, 320), 80, dtype=np.uint8)
    detector.update(base, 0)
    assert detector.update(base + 40, 0.1).score == 0
    assert not detector.update(base, 1).initialized
    with pytest.raises(ValueError):
        detector.update(base, 1)


def test_roi_and_reset():
    roi = np.zeros((180, 320), dtype=bool)
    roi[:20, :20] = True
    detector = MotionDetector(roi=roi)
    base = np.zeros((180, 320), dtype=np.uint8)
    moved = base.copy()
    moved[50:80, 50:80] = 100
    detector.update(base, 0)
    assert detector.update(moved, 0.1).score == 0
    detector.reset()
    assert not detector.update(moved, 0.2).initialized
