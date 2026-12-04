"""Versioniertes lokales Laborprotokoll, getrennt vom WebRTC-Wire-Protokoll."""

from math import isfinite

VERSION = 1
AV_VERSION = 2
TIMEOUT = 3.0
POLL_INTERVAL = 0.1
STATUS_MAX_AGE = 1.0
DEFAULT_SOCKET = "/run/babycam/media.sock"


def _number(value):
    return type(value) in (int, float) and 0 <= value <= 1e15 and isfinite(value)


def request(sequence, encoding, *, version=VERSION):
    return {
        "version": version,
        "type": "exchange",
        "request_id": sequence,
        "encoding_requested": encoding,
    }


def validate_request(message, expected, *, version=VERSION):
    if (
        set(message) != {"version", "type", "request_id", "encoding_requested"}
        or type(message["version"]) is not int
        or message["version"] != version
        or message["type"] != "exchange"
        or type(message["request_id"]) is not int
        or message["request_id"] != expected
        or not 1 <= expected < 2**53
        or type(message["encoding_requested"]) is not bool
        or (expected == 1 and message["encoding_requested"])
    ):
        raise ValueError("Ungültige IPC-Anfrage")
    return message["encoding_requested"]


def validate_status(status, now, *, version=VERSION):
    keys = {
        "published_at",
        "state",
        "reason",
        "motion_active",
        "last_motion_at",
        "samples",
        "max_gap",
        "encoder_state",
        "encoder_cycles",
        "encoder_frames",
    }
    if version == AV_VERSION:
        keys.update(
            (
                "audio_initialized",
                "sound_active",
                "last_sound_at",
                "audio_age",
                "audio_blocks",
                "audio_max_gap",
                "audio_clipped",
            )
        )
    if not isinstance(status, dict) or set(status) != keys:
        raise ValueError("Ungültiger IPC-Status")
    published = status["published_at"]
    if not _number(published) or not 0 <= now - published <= STATUS_MAX_AGE:
        raise ValueError("IPC-Status veraltet")
    state = status["state"]
    motion = status["motion_active"]
    if (
        state not in ("STARTING", "MONITORING", "FAILED")
        or status["encoder_state"] not in ("OFF", "STARTING", "ACTIVE", "STOPPING")
        or (state == "MONITORING" and type(motion) is not bool)
        or (state != "MONITORING" and motion is not None)
        or (state == "FAILED" and not isinstance(status["reason"], str))
        or (state != "FAILED" and status["reason"] is not None)
        or not _number(status["max_gap"])
    ):
        raise ValueError("Ungültiger IPC-Zustand")
    for key in ("samples", "encoder_cycles", "encoder_frames"):
        if type(status[key]) is not int or not 0 <= status[key] < 2**53:
            raise ValueError("Ungültiger IPC-Zähler")
    last = status["last_motion_at"]
    if last is not None and (not _number(last) or last > status["published_at"]):
        raise ValueError("Ungültiger Ereigniszeitpunkt")
    if motion is True and last is None:
        raise ValueError("Aktives Ereignis ohne Zeitstempel")
    if version == AV_VERSION:
        sound = status["sound_active"]
        initialized = status["audio_initialized"]
        age = status["audio_age"]
        last_sound = status["last_sound_at"]
        if (
            type(initialized) is not bool
            or (
                state == "MONITORING"
                and (
                    not initialized
                    or type(sound) is not bool
                    or not _number(age)
                    or age + now - published > 1
                )
            )
            or (state != "MONITORING" and (sound is not None or last_sound is not None))
            or (age is not None and not _number(age))
            or (last_sound is not None and (not _number(last_sound) or last_sound > published))
            or (sound is True and last_sound is None)
            or not _number(status["audio_max_gap"])
        ):
            raise ValueError("Ungültiger Audiozustand")
        for key in ("audio_blocks", "audio_clipped"):
            if type(status[key]) is not int or not 0 <= status[key] < 2**53:
                raise ValueError("Ungültiger Audiozähler")
        if state == "MONITORING" and status["audio_blocks"] < 101:
            raise ValueError("Audioanalyse nicht initialisiert")
    return status


def validate_response(message, sequence, now, *, version=VERSION):
    if (
        set(message) != {"version", "type", "request_id", "status"}
        or type(message["version"]) is not int
        or message["version"] != version
        or message["type"] != "status"
        or type(message["request_id"]) is not int
        or message["request_id"] != sequence
    ):
        raise ValueError("Ungültige IPC-Antwort")
    return validate_status(message["status"], now, version=version)
