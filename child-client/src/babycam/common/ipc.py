"""Längenbegrenzte lokale JSON-Nachrichten und Linux-Socket-Prüfungen."""

import asyncio
import json
import os
import socket
import stat
import struct
from pathlib import Path

MAX_MESSAGE_BYTES = 65536


def encode_message(message: dict) -> bytes:
    """Erzeugt einen Frame mit vier Byte Längenpräfix."""
    if not isinstance(message, dict):
        raise ValueError("JSON-Objekt erwartet")
    data = json.dumps(message, allow_nan=False, separators=(",", ":")).encode("utf-8")
    if not 0 < len(data) <= MAX_MESSAGE_BYTES:
        raise ValueError("Ungültige Nachrichtenlänge")
    return struct.pack("!I", len(data)) + data


def _reject_constant(value: str) -> None:
    raise ValueError(f"Ungültige JSON-Konstante: {value}")


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Doppelter JSON-Schlüssel")
        result[key] = value
    return result


def validate_socket_parent(path):
    path = Path(path)
    if not path.is_absolute():
        raise ValueError("Absoluter IPC-Pfad erforderlich")
    parent = path.parent.lstat()
    if (
        not stat.S_ISDIR(parent.st_mode)
        or parent.st_uid != os.getuid()
        or parent.st_mode & 0o077
    ):
        raise PermissionError("IPC-Verzeichnis muss privat und im eigenen Besitz sein")


def require_same_uid(peer):
    _, uid, _ = struct.unpack("3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    if uid != os.getuid():
        raise PermissionError("IPC-Gegenstelle hat andere UID")


async def read_message(reader: asyncio.StreamReader, timeout: float = 3.0) -> dict:
    """Begrenzt die gesamte Lesezeit und prüft die Länge vor dem Lesen."""
    async with asyncio.timeout(timeout):
        size = struct.unpack("!I", await reader.readexactly(4))[0]
        if not 0 < size <= MAX_MESSAGE_BYTES:
            raise ValueError("Ungültige Nachrichtenlänge")
        data = await reader.readexactly(size)
    message = json.loads(
        data.decode("utf-8"), parse_constant=_reject_constant, object_pairs_hook=_unique_pairs
    )
    if not isinstance(message, dict):
        raise ValueError("JSON-Objekt erwartet")
    return message
