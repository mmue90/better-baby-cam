"""Strikte Lab-v1-Nachrichten und monotone Fortschrittsprüfung."""
import json
import re
import time
import uuid
from dataclasses import dataclass

PROFILE = "babycam.lab"
SUBPROTOCOL = "babycam.lab.v1"
PATH = "/lab/v1"
LIMIT = 16 * 1024
MAX_INT = 2**53 - 1
COMMON = {"profile", "version", "type", "sender_id", "boot_id", "session_id"}
FIELDS = {
    "hello_request": {"target_id", "nonce"},
    "heartbeat": {"sequence", "uptime_ms", "state"},
    "heartbeat_ack": {"sequence"},
    "get_status": {"request_id"},
}


class ProtocolError(ValueError):
    def __init__(self, code=1002):
        super().__init__("invalid_message")
        self.code = code


def require(condition):
    if not condition:
        raise ProtocolError()


def uuid4(value):
    if type(value) is not str:
        return False
    try:
        parsed = uuid.UUID(value)
        return parsed.version == 4 and str(parsed) == value
    except ValueError:
        return False


def hex64(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def integer(value, minimum=0, maximum=MAX_INT):
    return type(value) is int and minimum <= value <= maximum


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result)
        result[key] = value
    return result


def reject_constant(_):
    raise ProtocolError()


def check_depth(value, depth=0):
    if isinstance(value, (dict, list)):
        require(depth < 6)
        for child in (value.values() if isinstance(value, dict) else value):
            check_depth(child, depth + 1)


def decode(raw):
    if not isinstance(raw, str):
        raise ProtocolError()
    try:
        if len(raw.encode("utf-8")) > LIMIT:
            raise ProtocolError(1009)
        result = json.loads(raw, object_pairs_hook=unique_pairs, parse_constant=reject_constant)
        check_depth(result)
        require(type(result) is dict)
        return result
    except UnicodeError as exc:
        raise ProtocolError(1007) from exc
    except (ValueError, RecursionError) as exc:
        if isinstance(exc, ProtocolError):
            raise
        raise ProtocolError() from exc


def validate(message, peer_id, boot_id=None, session_id=None, server_id=None):
    """Erlaubt ausschließlich Eltern-Nachrichten der jeweiligen Phase."""
    kind = message.get("type")
    require(type(kind) is str and kind in FIELDS)
    require(set(message) == COMMON | FIELDS[kind])
    require(message["profile"] == PROFILE and type(message["profile"]) is str)
    require(type(message["version"]) is int and message["version"] == 1)
    require(uuid4(message["sender_id"]) and message["sender_id"] == peer_id)
    require(uuid4(message["boot_id"]))
    if session_id is None:
        require(kind == "hello_request" and message["session_id"] is None)
        require(uuid4(message["target_id"]) and message["target_id"] == server_id)
        require(hex64(message["nonce"]))
    else:
        require(kind != "hello_request")
        require(uuid4(message["session_id"]) and message["session_id"] == session_id)
        require(message["boot_id"] == boot_id)
        if kind in ("heartbeat", "heartbeat_ack"):
            require(integer(message["sequence"], 1))
        if kind == "heartbeat":
            require(integer(message["uptime_ms"]))
            require(message["state"] in ("monitoring", "degraded"))
        if kind == "get_status":
            require(uuid4(message["request_id"]))
    return kind


def envelope(kind, server_id, boot_id, session_id, **fields):
    return dict(profile=PROFILE, version=1, type=kind, sender_id=server_id,
                boot_id=boot_id, session_id=session_id, **fields)


class Bucket:
    def __init__(self, now=None):
        self.tokens = 16.0
        self.last = time.monotonic() if now is None else now

    def take(self, now):
        self.tokens = min(16.0, self.tokens + max(0, now - self.last) * 8)
        self.last = now
        if self.tokens < 1:
            raise ProtocolError(1008)
        self.tokens -= 1


@dataclass
class Progress:
    last_hb: float
    last_ack: float
    peer_sequence: int = 0
    peer_uptime: int = 0
    sent_sequence: int = 0
    sent_at: float = 0.0
    acked: bool = False

    def heartbeat(self, seq, uptime, now):
        if seq <= self.peer_sequence:
            return False
        require(self.peer_sequence != 0 or seq == 1)
        require(uptime >= self.peer_uptime)
        self.peer_sequence, self.peer_uptime, self.last_hb = seq, uptime, now
        return True

    def sent(self, seq, now):
        self.sent_sequence, self.sent_at, self.acked = seq, now, False

    def ack(self, seq, now):
        if (seq != self.sent_sequence or self.acked or
                not 0 <= now - self.sent_at < 4):
            return False
        self.acked, self.last_ack = True, now
        return True

    def ages(self, now):
        return now - self.last_hb, now - self.last_ack

    def severity(self, now):
        age = max(self.ages(now))
        return "alarm" if age >= 6 else "warning" if age >= 4 else "monitoring"
