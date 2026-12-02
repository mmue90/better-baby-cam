"""Tests für die lokale Frame-Kodierung ohne Hardware."""

import asyncio
import struct

import pytest

from babycam.common.ipc import MAX_MESSAGE_BYTES, encode_message, read_message


def test_roundtrip():
    async def run():
        reader = asyncio.StreamReader()
        message = {"version": 1, "type": "request", "request_id": "test"}
        reader.feed_data(encode_message(message))
        assert await read_message(reader) == message

    asyncio.run(run())


def test_oversized():
    with pytest.raises(ValueError):
        encode_message({"data": "x" * MAX_MESSAGE_BYTES})

    async def run():
        reader = asyncio.StreamReader()
        reader.feed_data(struct.pack("!I", MAX_MESSAGE_BYTES + 1))
        with pytest.raises(ValueError):
            await read_message(reader)

    asyncio.run(run())


def test_timeout():
    async def run():
        reader = asyncio.StreamReader()
        with pytest.raises(TimeoutError):
            await read_message(reader, timeout=0.01)

    asyncio.run(run())


def test_non_object():
    async def run():
        reader = asyncio.StreamReader()
        reader.feed_data(struct.pack("!I", 2) + b"[]")
        with pytest.raises(ValueError):
            await read_message(reader)

    asyncio.run(run())
