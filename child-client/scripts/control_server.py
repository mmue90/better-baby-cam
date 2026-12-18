"""I4.2 – dauerhafter, ausschließlich lesender Statuskanal im Labor-WLAN."""

import asyncio
import ipaddress
import json
import logging
import os
import subprocess
from pathlib import Path
from time import monotonic
from uuid import uuid4

from lab.protocol import (
    LIMIT,
    PATH,
    SUBPROTOCOL,
    Bucket,
    Progress,
    ProtocolError,
    decode,
    envelope,
    validate,
)
from lab.security import authorize, read_config, tls_context
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

from babycam.core.control_status import snapshot

BOOT = str(uuid4())
START = monotonic()


def wifi_network(address):
    raw = subprocess.check_output(["ip", "-j", "-4", "address", "show", "dev", "wlan0"], timeout=3)
    for link in json.loads(raw):
        for info in link["addr_info"]:
            if info["local"] == address and info["prefixlen"] > 0:
                return ipaddress.ip_network((address, info["prefixlen"]), strict=False)
    raise ValueError("Keine passende WLAN-Adresse")


async def session(ws, server_id, read):
    peer = ws.client_id
    sid = str(uuid4())
    incoming, outgoing = Bucket(), Bucket()

    async def send(kind, **fields):
        outgoing.take(monotonic())
        message = envelope(kind, server_id, BOOT, sid, **fields)
        async with asyncio.timeout(2):
            await ws.send(json.dumps(message, allow_nan=False))

    hello = decode(await asyncio.wait_for(ws.recv(), 5))
    validate(hello, peer, server_id=server_id)
    await send("hello_response", target_id=peer, nonce=hello["nonce"], simulated=False)
    logging.info("control_session=open")
    progress = Progress(monotonic(), monotonic())
    sequence = 0
    pulse = refresh = periodic = 0.0
    previous = None
    while True:
        now = monotonic()
        if progress.severity(now) == "alarm":
            raise ProtocolError(1008)
        if now >= pulse:
            data = read()
            sequence += 1
            await send(
                "heartbeat",
                sequence=sequence,
                uptime_ms=int((now - START) * 1000),
                state="monitoring" if data["supervision"] == "MONITORING" else "degraded",
                health=data["health"],
            )
            progress.sent(sequence, monotonic())
            pulse = now + 2
        if now >= refresh:
            data = read()
            if previous != data["supervision"] or now >= periodic:
                await send("status", request_id=None, **data)
                previous = data["supervision"]
                periodic = now + 2
            refresh = now + 0.5
        try:
            raw = await asyncio.wait_for(ws.recv(), 0.25)
        except TimeoutError:
            continue
        now = monotonic()
        incoming.take(now)
        msg = decode(raw)
        kind = validate(msg, peer, hello["boot_id"], sid)
        if kind == "heartbeat":
            if progress.heartbeat(msg["sequence"], msg["uptime_ms"], now):
                await send("heartbeat_ack", sequence=msg["sequence"])
        elif kind == "heartbeat_ack":
            progress.ack(msg["sequence"], now)
        elif kind == "get_status":
            await send("status", request_id=msg["request_id"], **read())


def listener(config, network, read=snapshot):
    active = False

    def authenticate(ws, request):
        if request.path != PATH or request.headers.get_all("Sec-WebSocket-Protocol") != [
            SUBPROTOCOL
        ]:
            return ws.respond(400, "Invalid request")
        if ipaddress.ip_address(ws.remote_address[0]) not in network:
            return ws.respond(403, "Forbidden")
        tls = ws.transport.get_extra_info("ssl_object")
        try:
            ws.client_id, _ = authorize(tls.getpeercert(True), config["allowed_clients"])
        except ValueError:
            return ws.respond(403, "Forbidden")
        if active:
            return ws.respond(409, "Busy")
        return None

    async def handle(ws):
        nonlocal active
        if active:
            await ws.close(1008)
            return
        active = True
        try:
            await session(ws, config["server_id"], read)
        except ProtocolError as exc:
            await ws.close(exc.code)
        except TimeoutError:
            await ws.close(1008)
        except ConnectionClosed:
            pass
        finally:
            active = False
            logging.info("control_session=closed")

    return serve(
        handle,
        config["bind_address"],
        config["port"],
        ssl=tls_context(config),
        ssl_handshake_timeout=4,
        process_request=authenticate,
        subprotocols=[SUBPROTOCOL],
        origins=[None],
        compression=None,
        open_timeout=5,
        close_timeout=2,
        ping_interval=None,
        max_size=LIMIT,
        max_queue=8,
        backlog=4,
        server_header=None,
    )


async def main():
    directory = Path(os.environ["CREDENTIALS_DIRECTORY"])
    config = read_config(directory / "config.json")
    for key in ("ca_cert", "server_cert", "server_key"):
        if config[key].parent != directory:
            raise ValueError("Unerwarteter Zertifikatspfad")
    network = wifi_network(config["bind_address"])
    async with listener(config, network) as server:
        logging.info("control_ready mode=status_only")
        await server.serve_forever()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("websockets").setLevel(logging.CRITICAL)
    asyncio.run(main())
