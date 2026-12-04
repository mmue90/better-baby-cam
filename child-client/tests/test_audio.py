"""Synthetische PCM-Daten und simulierte ALSA-Fehler, keine Hardware."""

from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from babycam.media.audio import BLOCK_BYTES, AlsaCapture, decode_stereo
from babycam.media.audio_health import AudioHealth
from babycam.media.sound_detector import SoundDetector


def tone(dbfs):
    # Sinus mit vorgegebenem RMS-Pegel, 20 ganze Perioden pro Block.
    phase = np.arange(960) * (2 * np.pi * 20 / 960)
    return (np.sin(phase) * np.sqrt(2) * 10 ** (dbfs / 20) * 2**31).astype("<i4")


def warm(detector, level=-60):
    for _ in range(100):
        result = detector.update(tone(level))
        assert not result.initialized and not result.active


def test_pcm_channel_and_sign():
    stereo = np.zeros((960, 2), dtype="<i4")
    stereo[:, 0] = -123456
    stereo[:, 1] = 654321
    assert np.all(decode_stereo(stereo.tobytes()) == -123456)
    assert np.all(decode_stereo(stereo.tobytes(), 1) == 654321)
    with pytest.raises(ValueError):
        decode_stereo(b"short")
    with pytest.raises(ValueError):
        decode_stereo(stereo.tobytes(), 2)


def test_vox_warmup_and_hysteresis():
    detector = SoundDetector()
    warm(detector)
    assert detector.update(tone(-60)).initialized
    assert not detector.update(tone(-20)).active
    for _ in range(20):
        result = detector.update(tone(-20))
    assert result.active
    assert result.rms_dbfs == pytest.approx(-20, abs=0.01)
    for _ in range(10):
        result = detector.update(tone(-38))
    assert result.active
    for _ in range(10):
        result = detector.update(tone(-60))
    assert not result.active


def test_impulse_rejected():
    detector = SoundDetector()
    warm(detector)
    assert not detector.update(tone(-12)).active
    for _ in range(20):
        assert not detector.update(tone(-60)).active


def test_adaptive_threshold():
    detector = SoundDetector(absolute_dbfs=-65)
    warm(detector, -45)
    result = detector.update(tone(-45))
    assert result.threshold_dbfs == pytest.approx(-35, abs=0.01)
    for _ in range(20):
        assert not detector.update(tone(-42)).active


def test_dc_removed_and_invalid_input():
    detector = SoundDetector()
    assert detector.update(np.full(960, 1000000000, dtype="<i4")).rms_dbfs == -120
    with pytest.raises(ValueError):
        detector.update(np.zeros(960, dtype=np.int16))
    with pytest.raises(ValueError):
        detector.update(np.zeros(959, dtype="<i4"))


def test_health_timeout_and_constant_channel():
    clock = SimpleNamespace(now=0.0)
    health = AudioHealth(clock=lambda: clock.now)
    for _ in range(50):
        clock.now += 0.02
        health.observe(np.zeros(960, dtype="<i4"))
    with pytest.raises(RuntimeError, match="audio_constant"):
        health.check()
    health = AudioHealth(clock=lambda: clock.now)
    clock.now += 1.01
    with pytest.raises(RuntimeError, match="audio_timeout"):
        health.check()


def test_health_clip_and_gap():
    clock = SimpleNamespace(now=0.0)
    health = AudioHealth(clock=lambda: clock.now)
    block = tone(-30)
    block[0] = -2147483648
    block[1] = 2147483392
    for _ in range(3):
        clock.now += 0.02
        health.observe(block)
        health.check()
    assert health.blocks == 3
    assert health.clipped_samples == 6
    assert health.max_gap == pytest.approx(0.02)


def test_capture_partial_reads_and_cleanup(monkeypatch):
    process = Mock()
    process.poll.return_value = None
    data = tone(-30)
    stereo = np.column_stack((data, np.zeros(960, dtype="<i4"))).tobytes()
    chunks = iter((stereo[:100], stereo[100:]))
    launch = Mock(return_value=process)
    monkeypatch.setattr("babycam.media.audio.subprocess.Popen", launch)
    monkeypatch.setattr("babycam.media.audio.select.select", lambda *args: ([1], [], []))
    monkeypatch.setattr("babycam.media.audio.os.read", lambda *args: next(chunks))
    with AlsaCapture("hw:CARD=adau7002,DEV=0") as source:
        assert np.array_equal(source.read(), data)
        assert launch.call_args.args[0][-1] == "-"
    process.terminate.assert_called_once()
    process.wait.assert_called_once()
    process.stdout.close.assert_called_once()
    assert len(stereo) == BLOCK_BYTES


def test_capture_timeout(monkeypatch):
    process = Mock()
    monkeypatch.setattr("babycam.media.audio.subprocess.Popen", Mock(return_value=process))
    monkeypatch.setattr("babycam.media.audio.select.select", lambda *args: ([], [], []))
    with AlsaCapture("hw:0,0") as source, pytest.raises(TimeoutError):
        source.read()


def test_capture_rejects_implicit_device():
    with pytest.raises(ValueError):
        AlsaCapture("default")


def test_warmup_ignores_start_transient():
    detector = SoundDetector(absolute_dbfs=-60)
    for _ in range(10):
        assert not detector.update(tone(-10)).initialized
    for _ in range(90):
        assert not detector.update(tone(-70)).initialized
    result = detector.update(tone(-70))
    assert result.initialized and not result.active
    assert result.noise_dbfs == pytest.approx(-70, abs=0.01)
    assert result.threshold_dbfs == pytest.approx(-60, abs=0.01)


def test_background_rise_limited():
    detector = SoundDetector(absolute_dbfs=-60)
    warm(detector, -75)
    for _ in range(500):
        result = detector.update(tone(-67))
        assert not result.active
    assert -75 < result.noise_dbfs <= -70 + 0.01


def test_near_threshold_not_learned():
    detector = SoundDetector(absolute_dbfs=-60)
    warm(detector, -70)
    # Das 100-ms-Fenster enthält beim Pegelsprung zunächst noch Ruheblöcke.
    for _ in range(5):
        result = detector.update(tone(-63))
        assert not result.active
    baseline = result.noise_dbfs
    assert baseline <= -70 + 0.05 + 0.001
    for _ in range(500):
        result = detector.update(tone(-63))
        assert not result.active
    assert result.noise_dbfs == baseline


def test_repeated_events_freeze_upward_learning():
    detector = SoundDetector(absolute_dbfs=-60)
    warm(detector, -70)
    for _ in range(10):
        for _ in range(25):
            result = detector.update(tone(-50))
        assert result.active
        for _ in range(60):
            result = detector.update(tone(-66))
        assert not result.active
        assert result.noise_dbfs == pytest.approx(-70, abs=0.01)


def test_learning_resumes_and_background_can_fall():
    detector = SoundDetector(absolute_dbfs=-60)
    warm(detector, -70)
    for _ in range(25):
        result = detector.update(tone(-50))
    assert result.active
    for _ in range(250):
        result = detector.update(tone(-67))
    assert not result.active
    assert result.noise_dbfs > -69.5
    for _ in range(250):
        result = detector.update(tone(-75))
    assert result.noise_dbfs < -74
