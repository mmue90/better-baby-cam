"""Asynchroner WSS-Laborsimulator mit lokalem Fehlerprofil."""
import argparse
import asyncio
import contextlib
import json
import logging
import socket
import time
import uuid
from http import HTTPStatus
from pathlib import Path

from websockets.asyncio.server import ServerConnection, Server
from websockets.server import ServerProtocol
from websockets.exceptions import ConnectionClosed
from .protocol import (Bucket, Progress, ProtocolError, decode, validate, envelope,
                       PATH, SUBPROTOCOL, LIMIT, MAX_INT, require, integer)
from .security import authorize, read_config, tls_context, dns_name

LOG = logging.getLogger("lab")
BOOT = str(uuid.uuid4())
START = time.monotonic()


class State:
    def __init__(self):
        self.mode = "normal"
        self.health = dict(camera=True, microphone=True, motion_detector=True,
                           sound_detector=True, last_frame_age_ms=20, last_audio_age_ms=10)
        self.battery = dict(percent=76, measurement_valid=True, external_power=False, charging=False)
        self.event = dict(motion=False, sound=False)
        self.changed = 0

    def snapshot(self):
        return dict(simulated=True, health=dict(self.health), battery=dict(self.battery),
                    event=dict(self.event))

    def healthy(self):
        h = self.health
        return (all(h[k] for k in ("camera", "microphone", "motion_detector", "sound_detector"))
                and h["last_frame_age_ms"] is not None and h["last_frame_age_ms"] <= 2000
                and h["last_audio_age_ms"] is not None and h["last_audio_age_ms"] <= 1000)

    def apply(self, command):
        """Lokale Befehle, keine Erweiterung des Wire-Vertrags."""
        parts = command.split()
        if parts == ["normal"]:
            self.mode = "normal"
            self.health.update(camera=True, microphone=True, motion_detector=True,
                               sound_detector=True, last_frame_age_ms=20, last_audio_age_ms=10)
        elif len(parts) == 1 and parts[0] in ("mute", "no-ack", "disconnect"):
            self.mode = parts[0]
        elif len(parts) == 3 and parts[0] == "sensor" and parts[1] in (
                "camera", "microphone", "motion_detector", "sound_detector") and parts[2] in ("ok", "fail"):
            self.health[parts[1]] = parts[2] == "ok"
        elif len(parts) == 2 and parts[0] == "battery":
            value = None if parts[1] == "unknown" else int(parts[1])
            if value is not None and not integer(value, 0, 100):
                raise ValueError()
            self.battery.update(percent=value, measurement_valid=value is not None)
        elif len(parts) == 2 and parts[0] == "power" and parts[1] in ("battery", "external", "charging", "unknown"):
            self.battery.update(external_power=None if parts[1]=="unknown" else parts[1]!="battery",
                                charging=None if parts[1]=="unknown" else parts[1]=="charging")
        elif len(parts) == 3 and parts[0] == "event" and parts[1] in self.event and parts[2] in ("on", "off"):
            self.event[parts[1]] = parts[2] == "on"
        elif len(parts) == 3 and parts[0] == "age" and parts[1] in ("camera", "audio"):
            value = None if parts[2] == "unknown" else int(parts[2])
            if value is not None and not integer(value):
                raise ValueError()
            self.health["last_frame_age_ms" if parts[1]=="camera" else "last_audio_age_ms"] = value
        else:
            raise ValueError()
        self.changed += 1


class Session:
    def __init__(self, app, ws, identity, peer_pin):
        self.app, self.ws, self.identity, self.peer_pin = app, ws, identity, peer_pin
        self.session = str(uuid.uuid4())
        self.peer_boot = None
        self.incoming, self.outgoing = Bucket(), Bucket()
        self.queue = asyncio.Queue(maxsize=8)
        self.progress = None
        self.sequence = 0
        self.severity = None

    def check_time(self):
        if self.progress:
            now = time.monotonic()
            severity = self.progress.severity(now)
            if severity != self.severity:
                LOG.info("parent_%s hb_age=%.3f ack_age=%.3f", severity, *self.progress.ages(now))
                self.severity = severity
            if severity == "alarm":
                raise ProtocolError(1008)

    async def receive(self):
        raw = await self.ws.recv()
        self.check_time()
        self.incoming.take(time.monotonic())
        return decode(raw)

    def enqueue(self, kind, **fields):
        try:
            self.queue.put_nowait((kind, fields))
        except asyncio.QueueFull as exc:
            raise ProtocolError(1008) from exc

    async def send(self, kind, fields):
        self.outgoing.take(time.monotonic())
        message = envelope(kind, self.app.config["server_id"], BOOT, self.session, **fields)
        async with asyncio.timeout(2):
            await self.ws.send(json.dumps(message, separators=(",", ":"), allow_nan=False))
            if kind == "heartbeat":
                self.progress.sent(fields["sequence"], time.monotonic())

    async def writer(self):
        while True:
            kind, fields = await self.queue.get()
            self.check_time()
            await self.send(kind, fields)

    async def reader(self):
        while True:
            msg = await self.receive()
            kind = validate(msg, self.identity, self.peer_boot, self.session)
            now = time.monotonic()
            if kind == "heartbeat":
                if self.progress.heartbeat(msg["sequence"], msg["uptime_ms"], now):
                    if self.app.state.mode not in ("mute", "no-ack"):
                        self.enqueue("heartbeat_ack", sequence=msg["sequence"])
            elif kind == "heartbeat_ack":
                self.progress.ack(msg["sequence"], now)
            else:
                request = msg["request_id"]
                if self.app.state.mode != "mute":
                    self.enqueue("status", request_id=request, **self.app.state.snapshot())

    async def heartbeat(self):
        while True:
            if self.app.state.mode != "mute":
                self.sequence += 1
                require(self.sequence <= MAX_INT)
                self.enqueue("heartbeat", sequence=self.sequence,
                             uptime_ms=int((time.monotonic()-START)*1000),
                             state="monitoring" if self.app.state.healthy() else "degraded",
                             health=dict(self.app.state.health))
            await asyncio.sleep(2)

    async def status(self):
        last_push = time.monotonic()
        last_change = self.app.state.changed
        while True:
            await asyncio.sleep(0.1)
            now = time.monotonic()
            if self.app.state.mode != "mute" and (
                now-last_push >= 10 or
                (self.app.state.changed != last_change and now-last_push >= 0.5)
            ):
                self.enqueue("status", request_id=None, **self.app.state.snapshot())
                last_push, last_change = now, self.app.state.changed

    async def monitor(self):
        while True:
            self.check_time()
            if self.app.state.mode == "disconnect" or self.app.allowed.get(self.identity) != self.peer_pin:
                raise ProtocolError(1008)
            await asyncio.sleep(0.25)

    async def run(self):
        hello = await asyncio.wait_for(self.receive(), 5)
        validate(hello, self.identity, server_id=self.app.config["server_id"])
        self.peer_boot = hello["boot_id"]
        now = time.monotonic()
        self.progress = Progress(now, now)
        await self.send("hello_response", dict(target_id=self.identity, nonce=hello["nonce"], simulated=True))
        tasks = [asyncio.create_task(fn()) for fn in
                 (self.writer, self.reader, self.heartbeat, self.status, self.monitor)]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)


class App:
    def __init__(self, config, control):
        self.config = config
        self.allowed = dict(config["allowed_clients"])
        self.state = State()
        self.control = control
        self.active = None
        self.reserved = None
        self.delayed = None

    def process_request(self, connection, request):
        try:
            if request.path != PATH:
                return connection.respond(HTTPStatus.NOT_FOUND, "Not found\n")
            offered = request.headers.get_all("Sec-WebSocket-Protocol")
            if offered != [SUBPROTOCOL]:
                return connection.respond(HTTPStatus.BAD_REQUEST, "Invalid protocol\n")
            ssl_object = connection.transport.get_extra_info("ssl_object")
            identity, peer_pin = authorize(ssl_object.getpeercert(binary_form=True), self.allowed)
            if self.reserved is not None or self.active is not None:
                return connection.respond(HTTPStatus.CONFLICT, "Busy\n")
            if self.state.mode == "disconnect":
                return connection.respond(HTTPStatus.SERVICE_UNAVAILABLE, "Unavailable\n")
            connection.lab_identity = (identity, peer_pin)
            self.reserved = connection
        except Exception:
            return connection.respond(HTTPStatus.FORBIDDEN, "Forbidden\n")

    async def handler(self, ws):
        self.reserved = None
        identity, peer_pin = ws.lab_identity
        self.active = ws
        try:
            await Session(self, ws, identity, peer_pin).run()
        except ProtocolError as exc:
            await ws.close(exc.code)
        except asyncio.TimeoutError:
            await ws.close(1008)
        except ConnectionClosed:
            pass
        except Exception:
            LOG.error("internal_error")
            await ws.close(1011)
        finally:
            self.active = None
            LOG.info("session_closed")

    async def command(self, reader, writer):
        try:
            raw = await asyncio.wait_for(reader.readline(), 2)
            command = raw.decode("utf-8").strip()
            if command.startswith("after "):
                _, seconds, action = command.split(" ", 2)
                delay = int(seconds)
                if not 15 <= delay <= 86400:
                    raise ValueError()
                # Befehlsvalidierung vor der verzögerten Ausführung.
                probe = State()
                probe.apply(action)
                if self.delayed:
                    self.delayed.cancel()
                async def later():
                    await asyncio.sleep(delay)
                    self.state.apply(action)
                self.delayed = asyncio.create_task(later())
            elif command == "cancel":
                if self.delayed:
                    self.delayed.cancel()
            elif command.startswith("revoke "):
                identity = command.split()[1]
                self.allowed.pop(identity, None)
                if self.active and self.active.lab_identity[0] == identity:
                    await self.active.close(1008)
            elif command == "show":
                writer.write((json.dumps(dict(mode=self.state.mode, **self.state.snapshot()))+"\n").encode())
                await writer.drain()
                return
            else:
                self.state.apply(command)
            writer.write(b"OK\n")
            await writer.drain()
        except (ValueError, UnicodeError, asyncio.TimeoutError):
            writer.write(b"ERROR\n")
        finally:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()

    async def accept_tls(self, listener, context, server):
        """Maximal vier akzeptierte Sockets vor TLS/Upgrade; keine eigenen Protokollstacks."""
        loop = asyncio.get_running_loop()
        slots = asyncio.Semaphore(4)
        pending = set()
        app = self

        class LimitedConnection(ServerConnection):
            def connection_lost(self, exc):
                if app.reserved is self:
                    app.reserved = None
                super().connection_lost(exc)

        async def handle(sock):
            try:
                def factory():
                    protocol = ServerProtocol(subprotocols=[SUBPROTOCOL], max_size=LIMIT)
                    return LimitedConnection(protocol, server, ping_interval=None,
                                             close_timeout=2, max_queue=8, write_limit=16384)
                _, connection = await loop.connect_accepted_socket(factory, sock, ssl=context,
                                            ssl_handshake_timeout=5, ssl_shutdown_timeout=2)
                task = server.handlers.get(connection)
                if task:
                    await task
            except (OSError, asyncio.TimeoutError):
                pass
            finally:
                sock.close()
                slots.release()

        try:
            while True:
                await slots.acquire()
                try:
                    sock, _ = await loop.sock_accept(listener)
                except BaseException:
                    slots.release()
                    raise
                task = asyncio.create_task(handle(sock))
                pending.add(task)
                task.add_done_callback(pending.discard)
        finally:
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)

    async def run(self):
        context = tls_context(self.config)
        self.control.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.control.exists():
            raise ValueError("control_socket_exists")
        admin = await asyncio.start_unix_server(self.command, path=self.control, limit=1024)
        self.control.chmod(0o600)
        zeroconf = info = None
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.setblocking(False)
        accept_task = None
        try:
            listener.bind((self.config["bind_address"], self.config["port"]))
            listener.listen(4)
            server = Server(self.handler, process_request=self.process_request, open_timeout=5)
            # Der WebSocket-Server benötigt den Listenerstatus für das Upgrade.
            class ListenerState:
                def is_serving(self):
                    return listener.fileno() >= 0
            server.server = ListenerState()
            accept_task = asyncio.create_task(self.accept_tls(listener, context, server))
            async with admin:
                if self.config["mdns"]:
                    from zeroconf import IPVersion
                    from zeroconf.asyncio import AsyncZeroconf, AsyncServiceInfo
                    address = self.config["bind_address"]
                    identity = self.config["server_id"]
                    service = "_babycam-lab._tcp.local."
                    info = AsyncServiceInfo(service, f"{identity}.{service}",
                        addresses=[socket.inet_aton(address)], port=self.config["port"],
                        properties=dict(id=identity, profile="babycam.lab", version="1", model="simulator"),
                        server=f"lab-{identity}.local.")
                    zeroconf = AsyncZeroconf(interfaces=[address], ip_version=IPVersion.V4Only)
                    await zeroconf.async_register_service(info)
                LOG.info("simulator_listening")
                await accept_task
        finally:
            if accept_task:
                accept_task.cancel()
                await asyncio.gather(accept_task, return_exceptions=True)
            listener.close()
            if self.delayed:
                self.delayed.cancel()
            if zeroconf:
                try:
                    if info:
                        await zeroconf.async_unregister_service(info)
                finally:
                    await zeroconf.async_close()
            self.control.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--control", type=Path, default=Path("/run/babycam/control.sock"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(relativeCreated)dms %(levelname)s %(message)s")
    logging.getLogger("websockets").setLevel(logging.CRITICAL)
    try:
        asyncio.run(App(read_config(args.config), args.control).run())
    except KeyboardInterrupt:
        pass
    except Exception:
        LOG.error("startup_or_runtime_failure")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
