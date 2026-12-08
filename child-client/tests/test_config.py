from dataclasses import FrozenInstanceError

import pytest

from babycam.common.config import ConfigError, load_config


def load(tmp_path, text):
    path = tmp_path / "config.yaml"
    path.write_text(text, encoding="utf-8")
    return load_config(path)


def test_fixed_video_and_defaults(tmp_path):
    config = load(
        tmp_path,
        """
config_version: 1
network_mode: LOCAL_ONLY
relay_enabled: false
video:
  width: 1640
  height: 1232
  fps: 25
  bitrate: 3000000
streaming:
  hold_seconds: 30
""",
    )
    assert config.motion.threshold == 18
    assert config.motion.max_gap == 0.35
    assert config.hold_seconds == 30
    with pytest.raises(FrozenInstanceError):
        config.motion.ratio = 0.1


@pytest.mark.parametrize(
    "extra",
    [
        "config_version: 1",
        "relay_enabled: true",
        "video: {fps: 30}",
        "video: {width: 1440, height: 1080}",
        "motion_detection: {ratio: .nan}",
        "motion_detection: {threshold: true}",
        "motion_detection: {max_gap: 0.8}",
        "motion_detection: {duration: 0.8}",
        "health: {startup_timeout: 3}",
        "unknown: true",
        "motion_detection: []",
        "motion_detection: {ratio: 0.01, ratio: 0.02}",
    ],
)
def test_reject_invalid(tmp_path, extra):
    with pytest.raises(ConfigError):
        load(tmp_path, "config_version: 1\n" + extra)


def test_custom_values(tmp_path):
    config = load(
        tmp_path,
        """
config_version: 1
motion_detection:
  threshold: 25
  ratio: 0.01
health:
  startup_timeout: 9
""",
    )
    assert config.motion.threshold == 25
    assert config.motion.ratio == 0.01
    assert config.startup_timeout == 9


def test_old_video_requires_explicit_migration(tmp_path):
    with pytest.raises(ConfigError, match="alte Auflösung"):
        load(tmp_path, "config_version: 1\nvideo: {width: 1920, height: 1080}\n")
