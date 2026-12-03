"""Versioniertes lokales Laborprotokoll, getrennt vom WebRTC-Wire-Protokoll."""

from math import isfinite

VERSION = 1
TIMEOUT = 3.0
POLL_INTERVAL = 0.1
STATUS_MAX_AGE = 1.0
DEFAULT_SOCKET = "/run/babycam/media.sock"


def _number(value):
    return type(value) in (int, float) and 0 <= value <= 1e15 and isfinite(value)


def request(sequence, encoding):
    return {
        "version": VERSION,
        "type": "exchange",
        "request_id": sequence,
        "encoding_requested": encoding,
    }


def validate_request(message, expected):
    if (
        set(message) != {"version", "type", "request_id", "encoding_requested"}
        or type(message["version"]) is not int
        or message["version"] != VERSION
        or message["type"] != "exchange"
        or type(message["request_id"]) is not int
        or message["request_id"] != expected
        or not 1 <= expected < 2**53
        or type(message["encoding_requested"]) is not bool
        or (expected == 1 and message["encoding_requested"])
    ):
        raise ValueError("Ungültige IPC-Anfrage")
    return message["encoding_requested"]


def validate_status(status, now):
    if not isinstance(status, dict) or set(status) != {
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
    }:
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
    return status


def validate_response(message, sequence, now):
    if (
        set(message) != {"version", "type", "request_id", "status"}
        or type(message["version"]) is not int
        or message["version"] != VERSION
        or message["type"] != "status"
        or type(message["request_id"]) is not int
        or message["request_id"] != sequence
    ):
        raise ValueError("Ungültige IPC-Antwort")
    return validate_status(message["status"], now)
