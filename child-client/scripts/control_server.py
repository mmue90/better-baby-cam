"""I4.2 – dauerhafter, ausschließlich lesender Statuskanal im Labor-WLAN."""

import argparse
import asyncio
import ipaddress
import json
import logging
import os
import stat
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
from babycam.core.session_lease import SessionLease, slots
from babycam.core.ups import battery

BOOT = str(uuid4())
START = monotonic()


def wifi_network(address):
    raw = subprocess.check_output(["ip", "-j", "-4", "address", "show", "dev", "wlan0"], timeout=3)
    for link in json.loads(raw):
        for info in link["addr_info"]:
            if info["local"] == address and info["prefixlen"] > 0:
                return ipaddress.ip_network((address, info["prefixlen"]), strict=False)
    raise ValueError("Keine passende WLAN-Adresse")


def local_status():
    return snapshot(local=True)


async def session(ws, server_id, read, lease):
    peer = ws.client_id
    sid = str(uuid4())
    incoming, outgoing = Bucket(), Bucket()

    async def send(kind, **fields):
        if kind == "status":
            fields["battery"] = battery()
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
    standby = os.getenv("BABYCAM_I46") == "1"
    previous = None
    synced = acknowledged = False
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
            event = data.pop("_event_id", None)
            current = (data["supervision"], event, *data["event"].values())
            if previous != current or now >= periodic:
                await send("status", request_id=None, **data)
                previous = current
                periodic = now + 2
            if (
                synced
                and acknowledged
                and progress.peer_sequence
                and (event or os.getenv("BABYCAM_I46") == "1")
            ):
                lease.renew(peer, sid, event, now, progress.last_hb, progress.last_ack)
            else:
                lease.clear()
            refresh = now + (0.05 if standby else 0.5)
        try:
            raw = await asyncio.wait_for(ws.recv(), 0.05 if standby else 0.25)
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
            accepted = progress.ack(msg["sequence"], now)
            acknowledged |= accepted
            if accepted and Path("/run/babycam-i43").is_dir():
                logging.info(
                    "i43_ack seq=%d hb=%d age_ms=%d state=%s",
                    msg["sequence"],
                    progress.peer_sequence,
                    int((now - progress.last_hb) * 1000),
                    data["supervision"],
                )
        elif kind == "get_status":
            data = read()
            data.pop("_event_id", None)
            await send("status", request_id=msg["request_id"], **data)
            synced = True


def credential_context(config, directory):
    """Nur für die vom Dienstmanager bereitgestellten Credentials."""
    for field, name in (
        ("ca_cert", "ca.pem"),
        ("server_cert", "server.pem"),
        ("server_key", "server.key"),
    ):
        path = config[field]
        if path != directory / name or not stat.S_ISREG(path.lstat().st_mode):
            raise ValueError("credential_path_invalid")

    # Bei systemd kann die ACL-Lesemaske als Gruppenbit 0440 erscheinen.
    # Ausschließlich den festen Credential-Pfad lesen, niemals die Quelle ändern.
    with config["server_key"].open("rb") as source:
        mode = stat.S_IMODE(os.fstat(source.fileno()).st_mode)
        if mode not in (0o400, 0o440):
            raise ValueError(f"credential_key_permissions mode={mode:04o}")
        with os.fdopen(os.memfd_create("babycam-tls"), "wb") as target:
            os.fchmod(target.fileno(), 0o400)
            target.write(source.read())
            target.flush()
            key = Path(f"/proc/self/fd/{target.fileno()}")
            return tls_context(dict(config, server_key=key))


def listener(config, network, context, read=local_status, *, lease=None):
    if lease is None:
        lease = SessionLease()
    lease.clear()
    leases = [lease]
    if os.getenv("BABYCAM_I46") == "1":
        leases = [SessionLease(path, standby=True) for path in slots()]
        for item in leases:
            item.clear()
    active = {}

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
        if len(active) >= len(leases) or ws.client_id in active:
            return ws.respond(409, "Busy")
        return None

    async def handle(ws):
        if len(active) >= len(leases) or ws.client_id in active:
            await ws.close(1008)
            return
        selected = next(item for item in leases if item not in active.values())
        active[ws.client_id] = selected
        try:
            try:
                await session(ws, config["server_id"], read, selected)
            finally:
                selected.clear()
        except ProtocolError as exc:
            await ws.close(exc.code)
        except TimeoutError:
            await ws.close(1008)
        except ConnectionClosed:
            pass
        finally:
            del active[ws.client_id]
            logging.info("control_session=closed")

    return serve(
        handle,
        config["bind_address"],
        config["port"],
        ssl=context,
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


async def main(check):
    stage = "credentials"
    try:
        directory = Path(os.environ["CREDENTIALS_DIRECTORY"])
        config = read_config(directory / "config.json")
        stage = "tls"
        context = credential_context(config, directory)
        if check:
            logging.info("control_check=ok credentials=tls")
            return
        stage = "wlan0"
        network = wifi_network(config["bind_address"])
        stage = "listen"
        async with listener(config, network, context) as server:
            logging.info("control_ready mode=status_only")
            await server.serve_forever()
    except Exception as exc:
        reason = type(exc).__name__
        if isinstance(exc, ValueError) and str(exc).startswith("credential_"):
            reason = str(exc)
        logging.error("control_start_failed stage=%s reason=%s", stage, reason)
        raise SystemExit(1) from None


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("websockets").setLevel(logging.CRITICAL)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    asyncio.run(main(parser.parse_args().check))
