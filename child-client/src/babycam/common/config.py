"""Validierte, unveränderliche Konfiguration für den aktuellen Laborstand."""

from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from re import fullmatch

import yaml

from babycam.common.video_format import VIDEO_FPS, VIDEO_SIZE


class ConfigError(ValueError):
    """Ungültige oder noch nicht unterstützte Einstellung."""


class UniqueLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        self.flatten_mapping(node)
        result = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str) or key in result:
                raise ConfigError("YAML-Schlüssel ungültig oder doppelt")
            result[key] = self.construct_object(value_node, deep=deep)
        return result


@dataclass(frozen=True)
class MotionConfig:
    threshold: int = 18
    ratio: float = 0.005
    duration: float = 0.2
    learning_rate: float = 0.02
    max_gap: float = 0.35
    warmup: float = 2.0
    temporal_window: float = 0.5


@dataclass(frozen=True)
class SoundConfig:
    device: str = "hw:CARD=adau7002,DEV=0"
    channel: int = 0
    absolute_dbfs: float = -60.0


@dataclass(frozen=True)
class MediaConfig:
    motion: MotionConfig = MotionConfig()
    startup_timeout: float = 8.0
    camera_timeout: float = 2.0
    hold_seconds: float = 30.0
    manual_lease_seconds: float = 120.0
    sound: SoundConfig = SoundConfig()
    audio_start_timeout: float = 4.0


def _mapping(value, name, keys):
    if not isinstance(value, dict) or set(value) - set(keys):
        raise ConfigError(f"{name}: ungültige Struktur oder unbekannte Schlüssel")
    return value


def _number(value, name, lower, upper, integer=False):
    if type(value) not in (int, float) or (integer and type(value) is not int):
        raise ConfigError(f"{name}: Zahl erwartet")
    if not lower <= value <= upper or not isfinite(value):
        raise ConfigError(f"{name}: außerhalb des erlaubten Bereichs")
    return value if integer else float(value)


def _fixed(value, name, expected):
    value = _mapping(value, name, expected)
    for key, default in expected.items():
        current = value.get(key, default)
        if type(current) is not type(default) or current != default:
            raise ConfigError(f"{name}.{key}: derzeit nur Referenzwert unterstützt")


def load_config(path="/etc/babycam/config.yaml"):
    # Begrenzte lokale Datei; keine Geheimnisse oder Konfigurationsinhalte loggen.
    try:
        with Path(path).open("rb") as source:
            data = source.read(65537)
        if len(data) > 65536:
            raise ConfigError("Konfigurationsdatei zu groß")
        root = yaml.load(data, Loader=UniqueLoader)
    except (OSError, yaml.YAMLError, UnicodeError, RecursionError) as exc:
        raise ConfigError("Konfiguration nicht lesbar oder ungültiges YAML") from exc
    root = _mapping(
        root,
        "config",
        (
            "config_version",
            "network_mode",
            "relay_enabled",
            "video",
            "audio",
            "streaming",
            "ipc",
            "motion_detection",
            "sound_detection",
            "health",
        ),
    )
    if type(root.get("config_version")) is not int or root["config_version"] != 1:
        raise ConfigError("config_version: erwartet 1")
    if root.get("network_mode", "LOCAL_ONLY") != "LOCAL_ONLY":
        raise ConfigError("Laborprozess unterstützt nur LOCAL_ONLY")
    if root.get("relay_enabled", False) is not False:
        raise ConfigError("Relay im Labor nicht unterstützt")
    video = root.get("video", {})
    if isinstance(video, dict) and (video.get("width"), video.get("height")) == (1920, 1080):
        raise ConfigError("video: alte Auflösung; width=1640 und height=1232 eintragen")
    _fixed(
        video,
        "video",
        {
            "width": VIDEO_SIZE[0],
            "height": VIDEO_SIZE[1],
            "fps": VIDEO_FPS,
            "bitrate": 3000000,
        },
    )
    _fixed(
        root.get("audio", {}),
        "audio",
        {
            "sample_rate": 48000,
            "channels": 1,
            "bitrate": 32000,
        },
    )
    _fixed(
        root.get("ipc", {}),
        "ipc",
        {
            "socket_path": "/run/babycam/media.sock",
            "timeout_seconds": 3,
            "max_message_bytes": 65536,
        },
    )
    defaults = MotionConfig()
    limits = {
        "threshold": (1, 255),
        "ratio": (0.00001, 1),
        "duration": (0, 5),
        "learning_rate": (0.00001, 1),
        "max_gap": (0.2, 0.35),
        "warmup": (0, 10),
        "temporal_window": (0.1, 5),
    }
    motion = _mapping(root.get("motion_detection", {}), "motion_detection", limits)
    values = {
        key: _number(
            motion.get(key, getattr(defaults, key)), key, *bounds, integer=key == "threshold"
        )
        for key, bounds in limits.items()
    }
    if values["duration"] >= values["temporal_window"]:
        raise ConfigError("duration muss kleiner als temporal_window sein")
    health = _mapping(
        root.get("health", {}),
        "health",
        ("startup_timeout", "camera_timeout", "audio_start_timeout"),
    )
    startup = _number(health.get("startup_timeout", 8), "startup_timeout", 3, 30)
    camera = _number(health.get("camera_timeout", 2), "camera_timeout", 0.35, 2)
    if startup <= values["warmup"] + camera:
        raise ConfigError("startup_timeout muss Einschwingzeit und Kamerareserve umfassen")
    streaming = _mapping(
        root.get("streaming", {}), "streaming", ("hold_seconds", "manual_lease_seconds")
    )
    sound = _mapping(
        root.get("sound_detection", {}), "sound_detection", ("device", "channel", "absolute_dbfs")
    )
    device = sound.get("device", SoundConfig.device)
    if not isinstance(device, str) or not fullmatch(
        r"hw:(?:CARD=)?[A-Za-z0-9_]+,(?:DEV=)?[0-9]+", device
    ):
        raise ConfigError("sound_detection.device: explizites hw-Gerät erwartet")
    return MediaConfig(
        sound=SoundConfig(
            device=device,
            channel=_number(sound.get("channel", 0), "sound.channel", 0, 1, integer=True),
            absolute_dbfs=_number(sound.get("absolute_dbfs", -60), "sound.absolute_dbfs", -90, -10),
        ),
        motion=MotionConfig(**values),
        startup_timeout=startup,
        audio_start_timeout=_number(
            health.get("audio_start_timeout", 4), "audio_start_timeout", 0.1, 10
        ),
        camera_timeout=camera,
        hold_seconds=_number(streaming.get("hold_seconds", 30), "hold_seconds", 1, 600),
        manual_lease_seconds=_number(
            streaming.get("manual_lease_seconds", 120),
            "manual_lease_seconds",
            1,
            600,
        ),
    )
