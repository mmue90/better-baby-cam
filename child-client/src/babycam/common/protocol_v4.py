"""Lokales Recovery-Labor: Freigaben an Mediengenerationen gebunden."""

from babycam.common import protocol_v3 as v3
from babycam.common.protocol import STATUS_MAX_AGE, _number

VERSION = 4
PHASES = {
    "STARTING": ("INITIAL",),
    "RECOVERING": ("RESTARTING",),
    "MONITORING": ("HEALTHY",),
    "FAILED": ("BACKOFF", "BLOCKED", "EXHAUSTED"),
}
EXTRA_KEYS = {"recovery_phase", "retry_count", "retry_in", "recovered_at"}


def _generation(value):
    return type(value) is int and 1 <= value < 2**53


def request(sequence, video=False, audio=False, video_generation=None, audio_generation=None):
    return {
        "version": VERSION,
        "type": "exchange",
        "request_id": sequence,
        "video_requested": video,
        "audio_requested": audio,
        "video_generation": video_generation,
        "audio_generation": audio_generation,
    }


def validate_request(message, expected):
    if set(message) != set(request(1)):
        raise ValueError("Ungültige IPC-v4-Felder")
    if type(message["version"]) is not int or message["version"] != VERSION:
        raise ValueError("IPC-v4-Version erforderlich")
    if message["type"] != "exchange" or type(message["request_id"]) is not int:
        raise ValueError("Ungültige IPC-v4-Anfrage")
    if message["request_id"] != expected or not 1 <= expected < 2**53:
        raise ValueError("Ungültige IPC-v4-Sequenz")
    grants = []
    for name in ("video", "audio"):
        requested, generation = message[f"{name}_requested"], message[f"{name}_generation"]
        if (
            type(requested) is not bool
            or (generation is not None and not _generation(generation))
            or (requested and generation is None)
            or (expected == 1 and (requested or generation is not None))
        ):
            raise ValueError("Ungültige IPC-v4-Generationsfreigabe")
        grants.append((generation, requested))
    return tuple(grants)


def pack_status(video, audio, published_at):
    status = v3.pack_status(
        video.snapshot, audio.snapshot, video.observed_at, audio.observed_at, published_at
    )
    for name, report in (("video", video), ("audio", audio)):
        status[name].update(
            generation=report.generation,
            recovery_phase=report.recovery_phase,
            retry_count=report.retry_count,
            retry_in=report.retry_in,
            recovered_at=report.recovered_at,
        )
    return status


def validate_status(status, now):
    if not isinstance(status, dict) or set(status) != {"published_at", "video", "audio"}:
        raise ValueError("Ungültiger IPC-v4-Status")
    published = status["published_at"]
    if not _number(published) or not 0 <= now - published <= STATUS_MAX_AGE:
        raise ValueError("IPC-v4-Gesamtstatus veraltet")
    normalized = {"published_at": published}
    for name, keys in (("video", v3.VIDEO_KEYS), ("audio", v3.AUDIO_KEYS)):
        path = status[name]
        if not isinstance(path, dict) or set(path) != {
            *keys,
            "generation",
            "observed_at",
            *EXTRA_KEYS,
        }:
            raise ValueError("Ungültige IPC-v4-Medienfelder")
        state, phase = path["state"], path["recovery_phase"]
        gen, retry = path["generation"], path["retry_count"]
        retry_in, recovered = path["retry_in"], path["recovered_at"]
        if (
            not isinstance(state, str)
            or state not in PHASES
            or phase not in PHASES[state]
            or not _generation(gen)
            or type(retry) is not int
            or not 0 <= retry <= 5
            or retry >= gen
            or (state == "STARTING" and gen != 1)
            or (state == "RECOVERING" and gen == 1)
            or (phase == "BACKOFF" and (not _number(retry_in) or retry_in > 16))
            or (phase != "BACKOFF" and retry_in is not None)
            or (
                recovered is not None
                and (not _number(recovered) or recovered > published or gen == 1)
            )
            or (state == "MONITORING" and gen > 1 and recovered is None)
            or (state in ("STARTING", "RECOVERING") and recovered is not None)
        ):
            raise ValueError("Ungültiger IPC-v4-Recoverystatus")
        clean = {key: value for key, value in path.items() if key not in EXTRA_KEYS}
        clean["generation"] = 1
        if state == "RECOVERING":
            if not isinstance(path["reason"], str) or not 0 < len(path["reason"]) <= 128:
                raise ValueError("Recovery ohne Fehlergrund")
            clean.update(state="STARTING", reason=None)
        normalized[name] = clean
    v3.validate_status(normalized, now)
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
        raise ValueError("Ungültige IPC-v4-Antwort")
    return validate_status(message["status"], now)
