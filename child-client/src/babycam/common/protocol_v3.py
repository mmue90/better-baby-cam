"""Lokales IPC v3: getrennte Medienzustände und Freigaben."""

from types import SimpleNamespace

from babycam.common.protocol import STATUS_MAX_AGE, _number

VERSION = 3
VIDEO_KEYS = (
    "state",
    "reason",
    "motion_active",
    "last_motion_at",
    "camera_age",
    "analysis_age",
    "samples",
    "max_gap",
    "encoder_state",
    "encoder_cycles",
    "encoder_frames",
    "encoder_age",
)
AUDIO_KEYS = ("state", "reason", "active", "last_event", "age", "blocks", "max_gap", "clipped")
STATES = ("STARTING", "MONITORING", "FAILED")


def request(sequence, video=False, audio=False):
    return {
        "version": VERSION,
        "type": "exchange",
        "request_id": sequence,
        "video_requested": video,
        "audio_requested": audio,
    }


def validate_request(message, expected):
    if (
        set(message) != {"version", "type", "request_id", "video_requested", "audio_requested"}
        or type(message["version"]) is not int
        or message["version"] != VERSION
        or message["type"] != "exchange"
        or type(message["request_id"]) is not int
        or message["request_id"] != expected
        or not 1 <= expected < 2**53
        or type(message["video_requested"]) is not bool
        or type(message["audio_requested"]) is not bool
        or (expected == 1 and (message["video_requested"] or message["audio_requested"]))
    ):
        raise ValueError("Ungültige IPC-v3-Anfrage")
    return message["video_requested"], message["audio_requested"]


def pack_status(video, audio, video_at, audio_at, published_at):
    # Beobachtungszeit vor snapshot(): Altersberechnung bewusst konservativ.
    return {
        "published_at": published_at,
        "video": {
            **{key: getattr(video, key) for key in VIDEO_KEYS},
            "observed_at": video_at,
            "generation": 1,
        },
        "audio": {
            **{key: getattr(audio, key) for key in AUDIO_KEYS},
            "observed_at": audio_at,
            "generation": 1,
        },
    }


def _counter(value):
    return type(value) is int and 0 <= value < 2**53


def _validate_path(path, published, *, video):
    keys = VIDEO_KEYS if video else AUDIO_KEYS
    if not isinstance(path, dict) or set(path) != {*keys, "observed_at", "generation"}:
        raise ValueError("Ungültige Medienfelder")
    state, reason = path["state"], path["reason"]
    active = path["motion_active" if video else "active"]
    last = path["last_motion_at" if video else "last_event"]
    observed = path["observed_at"]
    if (
        state not in STATES
        or not _number(observed)
        or observed > published
        or type(path["generation"]) is not int
        or path["generation"] != 1
        or (state == "FAILED" and (not isinstance(reason, str) or not 0 < len(reason) <= 128))
        or (state != "FAILED" and reason is not None)
        or (state == "MONITORING" and type(active) is not bool)
        or (state != "MONITORING" and (active is not None or last is not None))
        or (last is not None and (not _number(last) or last > published))
        or (active is True and last is None)
        or not _number(path["max_gap"])
    ):
        raise ValueError("Ungültiger Medienzustand")
    ages = ("camera_age", "analysis_age", "encoder_age") if video else ("age",)
    counters = ("samples", "encoder_cycles", "encoder_frames") if video else ("blocks", "clipped")
    for key in ages:
        if path[key] is not None and not _number(path[key]):
            raise ValueError("Ungültiges Medienalter")
    for key in counters:
        if not _counter(path[key]):
            raise ValueError("Ungültiger Medienzähler")
    if video:
        encoder = path["encoder_state"]
        if (
            encoder not in ("OFF", "STARTING", "ACTIVE", "STOPPING")
            or (
                encoder == "ACTIVE" and (path["encoder_age"] is None or path["encoder_frames"] == 0)
            )
            or (encoder != "OFF" and path["encoder_cycles"] == 0)
            or (
                state == "MONITORING"
                and (
                    path["camera_age"] is None
                    or path["analysis_age"] is None
                    or path["samples"] == 0
                )
            )
        ):
            raise ValueError("Ungültiger Videostatus")
    elif state == "MONITORING" and (path["age"] is None or path["blocks"] < 101):
        raise ValueError("Ungültiger Audiostatus")


def validate_status(status, now):
    if not isinstance(status, dict) or set(status) != {"published_at", "video", "audio"}:
        raise ValueError("Ungültiger IPC-v3-Status")
    published = status["published_at"]
    if not _number(published) or not 0 <= now - published <= STATUS_MAX_AGE:
        raise ValueError("IPC-v3-Gesamtstatus veraltet")
    _validate_path(status["video"], published, video=True)
    _validate_path(status["audio"], published, video=False)
    return status


def path_fresh(path, now, *, video):
    elapsed = now - path["observed_at"]
    if not 0 <= elapsed <= STATUS_MAX_AGE or path["state"] != "MONITORING":
        return False
    if video:
        return (
            path["camera_age"] is not None
            and path["camera_age"] + elapsed <= 2
            and path["analysis_age"] is not None
            and path["analysis_age"] + elapsed <= 0.35
            and (
                path["encoder_state"] != "ACTIVE"
                or (path["encoder_age"] is not None and path["encoder_age"] + elapsed <= 1)
            )
        )
    return path["age"] is not None and path["age"] + elapsed <= 1


def effective_paths(status, now):
    """Veraltete Einzelzustände nicht als gesund oder echte Hardwarediagnose ausgeben."""
    paths = []
    for name in ("video", "audio"):
        path = dict(status[name])
        if path["state"] == "MONITORING" and not path_fresh(path, now, video=name == "video"):
            path["state"] = "FAILED"
            path["reason"] = f"ipc_{name}_stale"
            path["motion_active" if name == "video" else "active"] = None
            path["last_motion_at" if name == "video" else "last_event"] = None
        paths.append(SimpleNamespace(**path))
    return tuple(paths)


def validate_response(message, sequence, now):
    if (
        set(message) != {"version", "type", "request_id", "status"}
        or type(message["version"]) is not int
        or message["version"] != VERSION
        or message["type"] != "status"
        or type(message["request_id"]) is not int
        or message["request_id"] != sequence
    ):
        raise ValueError("Ungültige IPC-v3-Antwort")
    return validate_status(message["status"], now)
