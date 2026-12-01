"""Längenbegrenzte lokale JSON-Nachrichten; noch kein aktiver IPC-Dienst."""

import asyncio
import json
import struct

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


async def read_message(reader: asyncio.StreamReader, timeout: float = 3.0) -> dict:
    """Begrenzt die gesamte Lesezeit und prüft die Länge vor dem Lesen."""
    async with asyncio.timeout(timeout):
        size = struct.unpack("!I", await reader.readexactly(4))[0]
        if not 0 < size <= MAX_MESSAGE_BYTES:
            raise ValueError("Ungültige Nachrichtenlänge")
        data = await reader.readexactly(size)
    message = json.loads(data.decode("utf-8"), parse_constant=_reject_constant)
    if not isinstance(message, dict):
        raise ValueError("JSON-Objekt erwartet")
    return message
