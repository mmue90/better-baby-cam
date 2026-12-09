"""IPC v5: sechs Komponenten und einmalig freigebbare Encoderzyklen."""

from copy import deepcopy

from babycam.common.protocol import STATUS_MAX_AGE, _number

VERSION = 5
NAMES = ("camera", "motion", "h264", "capture", "vox", "opus")
CHANNELS = ("video", "audio")
PATHS = {"video": ("camera", "h264"), "audio": ("capture", "opus")}
SOURCES = {"motion": "camera", "h264": "camera", "vox": "capture", "opus": "capture"}
ANALYSES = ("motion", "vox")
ENCODERS = ("h264", "opus")
GAPS = {"camera": 2.0, "motion": 0.35, "h264": 1.0, "capture": 1.0, "vox": 1.0, "opus": 1.0}
FAULTS = ("FAILED", "BACKOFF", "BLOCKED", "EXHAUSTED", "UNAVAILABLE")
KEYS = {
    "generation",
    "state",
    "reason",
    "observed_at",
    "state_since",
    "progress_at",
    "count",
    "active",
    "last_event_at",
}


def _integer(value, minimum=0):
    return type(value) is int and minimum <= value < 2**53


def token(value):
    if not isinstance(value, list) or len(value) != 2 or not all(_integer(n, 1) for n in value):
        raise ValueError("Ungültige IPC-v5-Generation")
    return tuple(value)


def request(sequence, video=None, audio=None):
    return {
        "version": VERSION,
        "type": "exchange",
        "request_id": sequence,
        "video": None if video is None else list(video),
        "audio": None if audio is None else list(audio),
    }


def validate_request(message, expected):
    if (
        not isinstance(message, dict)
        or set(message) != set(request(1))
        or type(message["version"]) is not int
        or message["version"] != VERSION
        or message["type"] != "exchange"
        or not _integer(message["request_id"], 1)
        or message["request_id"] != expected
    ):
        raise ValueError("Ungültige IPC-v5-Anfrage")
    result = tuple(None if message[name] is None else token(message[name]) for name in CHANNELS)
    if expected == 1 and result != (None, None):
        raise ValueError("IPC-v5-Erstabgleich ohne Freigaben erforderlich")
    return result


def generation(record):
    value = record["generation"]
    return None if value is None else token(value)


def validate_status(status, now):
    if not isinstance(status, dict) or set(status) != {"published_at", "components"}:
        raise ValueError("Ungültiger IPC-v5-Status")
    published = status["published_at"]
    if not _number(published) or not 0 <= now - published <= STATUS_MAX_AGE:
        raise ValueError("IPC-v5-Gesamtstatus veraltet")
    records = status["components"]
    if not isinstance(records, dict) or set(records) != set(NAMES):
        raise ValueError("Sechs IPC-v5-Komponenten erforderlich")
    for name in NAMES:
        record = records[name]
        if not isinstance(record, dict) or set(record) != KEYS:
            raise ValueError("Ungültige IPC-v5-Komponentenfelder")
        state = record["state"]
        states = (
            ("OFF", "STARTING", "ACTIVE", "STOPPING")
            if name in ENCODERS
            else ("STARTING", "HEALTHY")
        )
        if state not in (*states, *FAULTS, "RECOVERING"):
            raise ValueError("Ungültiger IPC-v5-Komponentenzustand")
        gen = generation(record)
        reason = record["reason"]
        observed, since, progress = (
            record["observed_at"],
            record["state_since"],
            record["progress_at"],
        )
        count, active, last = record["count"], record["active"], record["last_event_at"]
        faulty = state in (*FAULTS, "RECOVERING")
        if (
            (gen is None) != (state == "UNAVAILABLE")
            or (name in ("camera", "capture") and gen is not None and gen[1] != 1)
            or (faulty and (not isinstance(reason, str) or not 0 < len(reason) <= 128))
            or (not faulty and reason is not None)
            or not _number(observed)
            or not _number(since)
            or not since <= observed <= published
            or not _integer(count)
            or (progress is None) != (count == 0)
            or (progress is not None and (not _number(progress) or progress > observed))
            or (state in ("OFF", "UNAVAILABLE") and count != 0)
            or (state in ("HEALTHY", "ACTIVE") and count == 0)
        ):
            raise ValueError("Ungültige IPC-v5-Komponentenmetadaten")
        if name in ANALYSES and state == "HEALTHY":
            if (
                type(active) is not bool
                or (active and last is None)
                or (last is not None and (not _number(last) or last > progress))
            ):
                raise ValueError("Ungültiges IPC-v5-Analyseereignis")
        elif active is not None or last is not None:
            raise ValueError("Ereignis ohne gesunde Analyse")
    for child, source in SOURCES.items():
        child_gen, source_gen = generation(records[child]), generation(records[source])
        if child_gen is not None and (source_gen is None or child_gen[0] != source_gen[0]):
            raise ValueError("IPC-v5-Kindgeneration gehört nicht zur Quelle")
    return status


def current(status, now):
    return status is not None and 0 <= now - status["published_at"] <= STATUS_MAX_AGE


def fresh(record, name, now):
    if not 0 <= now - record["observed_at"] <= STATUS_MAX_AGE:
        return False
    state = record["state"]
    if name in ENCODERS and state == "OFF":
        return True
    if name in ENCODERS and state == "STARTING":
        return 0 <= now - record["state_since"] <= GAPS[name]
    return (
        state == ("ACTIVE" if name in ENCODERS else "HEALTHY")
        and record["progress_at"] is not None
        and 0 <= now - record["progress_at"] <= GAPS[name]
    )


def available(status, channel, now):
    if not current(status, now):
        return False
    records = status["components"]
    return all(fresh(records[name], name, now) for name in PATHS[channel])


def encoder_token(status, channel):
    return generation(status["components"][PATHS[channel][1]])


class StatusHistory:
    """Hohe Wasserstände über fehlende Komponenten hinweg, je Medienprozess."""

    def __init__(self):
        self.published = None
        self.records = {}
        self.missing = set()

    def update(self, status):
        published = status["published_at"]
        if self.published is not None and published < self.published:
            raise ValueError("IPC-v5-Publikation rückläufig")
        records = deepcopy(self.records)
        missing = set(self.missing)
        for name, new in status["components"].items():
            old = records.get(name)
            new_gen = generation(new)
            if new_gen is None:
                missing.add(name)
                continue
            if old is not None:
                old_gen = generation(old)
                if new_gen < old_gen or new["observed_at"] < old["observed_at"]:
                    raise ValueError("IPC-v5-Generation oder Beobachtung rückläufig")
                if new_gen == old_gen:
                    self._same_generation(name, old, new, missing)
                elif old["state"] == "BLOCKED" and (
                    name in ("camera", "capture") or new_gen[0] == old_gen[0]
                ):
                    raise ValueError("IPC-v5-BLOCKED ohne neue sichere Quelle")
            records[name] = deepcopy(new)
            missing.discard(name)
        self.records, self.missing, self.published = records, missing, published

    @staticmethod
    def _same_generation(name, old, new, missing):
        a, b = old["state"], new["state"]
        old_progress, progress = old["progress_at"], new["progress_at"]
        old_event, event = old["last_event_at"], new["last_event_at"]
        if (
            name in missing
            or new["count"] < old["count"]
            or new["state_since"] < old["state_since"]
            or (a == b and new["state_since"] != old["state_since"])
            or (a in FAULTS and b not in FAULTS)
            or (a in ("BLOCKED", "EXHAUSTED") and b != a)
            or (a == "RECOVERING" and b == "STARTING")
            or (a in ("HEALTHY", "ACTIVE") and b in ("STARTING", "RECOVERING", "OFF"))
            or (name in ENCODERS and a != "OFF" and b == "OFF")
            or (a == "STOPPING" and b in ("STARTING", "ACTIVE"))
            or (old_progress is not None and (progress is None or progress < old_progress))
            or (new["count"] == old["count"] and progress != old_progress)
            or (
                new["count"] > old["count"]
                and old_progress is not None
                and progress <= old_progress
            )
            or (old_event is not None and b == "HEALTHY" and (event is None or event < old_event))
        ):
            raise ValueError("IPC-v5-Fortschritt oder Zustand rückläufig")


def validate_exchange_status(status, now):
    if not isinstance(status, dict) or set(status) != {
        "published_at",
        "components",
        "epoch",
        "granted",
        "off_ready",
    }:
        raise ValueError("Ungültiger IPC-v5-Antwortstatus")
    validate_status({key: status[key] for key in ("published_at", "components")}, now)
    if not _integer(status["epoch"], 1):
        raise ValueError("Ungültige IPC-v5-Epoch")
    for field in ("granted", "off_ready"):
        values = status[field]
        if not isinstance(values, dict) or set(values) != set(CHANNELS):
            raise ValueError("Ungültiger IPC-v5-Freigabestatus")
        for channel, value in values.items():
            if value is None:
                continue
            if token(value) != encoder_token(status, channel) or not available(
                status, channel, status["published_at"]
            ):
                raise ValueError("IPC-v5-Freigabegeneration falsch")
            state = status["components"][PATHS[channel][1]]["state"]
            if state not in ("OFF", "STARTING", "ACTIVE") or (
                field == "off_ready" and state != "OFF"
            ):
                raise ValueError("IPC-v5-Freigabestatus widersprüchlich")
    for channel in CHANNELS:
        if status["granted"][channel] is not None and status["off_ready"][channel] is not None:
            raise ValueError("IPC-v5-OFF und Freigabe gleichzeitig")
    return status


def validate_response(message, sequence, now):
    if (
        not isinstance(message, dict)
        or set(message) != {"version", "type", "request_id", "status"}
        or type(message["version"]) is not int
        or message["version"] != VERSION
        or message["type"] != "status"
        or not _integer(message["request_id"], 1)
        or message["request_id"] != sequence
    ):
        raise ValueError("Ungültige IPC-v5-Antwort")
    return validate_exchange_status(message["status"], now)
