"""Sequenzgebundener IPC-Client für genau eine laufende Anfrage."""

import asyncio
from time import monotonic

from babycam.common.ipc import (
    encode_message,
    read_message,
    require_same_uid,
    validate_socket_parent,
)
from babycam.common.protocol import TIMEOUT, VERSION, request, validate_response


class IpcClient:
    def __init__(self, path, *, version=VERSION):
        self.path = str(path)
        self.version = version
        self.reader = None
        self.writer = None
        self.sequence = 0

    async def connect(self):
        if self.writer is not None:
            raise RuntimeError("IPC bereits verbunden")
        validate_socket_parent(self.path)
        async with asyncio.timeout(TIMEOUT):
            self.reader, self.writer = await asyncio.open_unix_connection(self.path)
        try:
            require_same_uid(self.writer.get_extra_info("socket"))
        except BaseException:
            await self.close()
            raise
        self.sequence = 0

    async def exchange(self, requested=False):
        if self.writer is None:
            raise RuntimeError("IPC nicht verbunden")
        self.sequence += 1
        async with asyncio.timeout(TIMEOUT):
            self.writer.write(
                encode_message(request(self.sequence, requested, version=self.version))
            )
            await self.writer.drain()
            message = await read_message(self.reader, TIMEOUT)
        return validate_response(message, self.sequence, monotonic(), version=self.version)

    async def close(self):
        writer = self.writer
        self.reader = self.writer = None
        self.sequence = 0
        if writer is not None:
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), 0.5)
            except (OSError, TimeoutError):
                pass
