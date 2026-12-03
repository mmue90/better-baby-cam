"""Schlanker Relay-Laborentwurf, getrennt vom Produkt-Peer-Protokoll."""
import asyncio
import base64
import hashlib
import hmac
import http.client
import ipaddress
import json
import os
import re
import signal
import socket
import ssl
import sys
import time
from pathlib import Path

from aiohttp import web, WSMsgType

ROOT = Path("/config")
ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
HEX = re.compile(r"[0-9a-f]{64}")
HOST = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?")
TTL = 3600


def load_config(root=ROOT):
    cfg = json.loads((root / "config.json").read_text())
    if set(cfg) != {"bind_ip", "public_ip", "hostname", "devices"}:
        raise ValueError("config")
    for key in ("bind_ip", "public_ip"):
        addr = ipaddress.IPv4Address(cfg[key])
        if addr.is_unspecified or addr.is_multicast:
            raise ValueError("address")
    if not HOST.fullmatch(cfg["hostname"]):
        raise ValueError("hostname")
    devices = cfg["devices"]
    if not isinstance(devices, dict) or not 1 <= len(devices) <= 64:
        raise ValueError("devices")
    for device, entry in devices.items():
        if not ID.fullmatch(device) or set(entry) != {"token_sha256", "peers"}:
            raise ValueError("device")
        if not HEX.fullmatch(entry["token_sha256"]):
            raise ValueError("token hash")
        peers = entry["peers"]
        if not isinstance(peers, list) or not peers or len(peers) != len(set(peers)):
            raise ValueError("peers")
        if any(peer == device or peer not in devices for peer in peers):
            raise ValueError("peer")
    if any(d not in devices[p]["peers"] for d, e in devices.items() for p in e["peers"]):
        raise ValueError("asymmetric peers")
    if len({v["token_sha256"] for v in devices.values()}) != len(devices):
        raise ValueError("duplicate tokens")
    secret = (root / "turn.secret").read_text().strip()
    if not HEX.fullmatch(secret):
        raise ValueError("turn secret")
    return cfg, secret


def authorized(devices, device, header):
    if not ID.fullmatch(device) or not header.startswith("Bearer "):
        return False
    token = header[7:]
    if not HEX.fullmatch(token):
        return False
    entry = devices.get(device)
    digest = hashlib.sha256(token.encode()).hexdigest()
    expected = entry["token_sha256"] if entry else "0" * 64
    return hmac.compare_digest(digest, expected) and entry is not None


def credentials(secret, hostname, device, now=None):
    expires = int(time.time() if now is None else now) + TTL
    username = f"{expires}:{device}"
    # Coturn REST API verlangt HMAC-SHA1.
    password = base64.b64encode(hmac.digest(secret.encode(), username.encode(), "sha1")).decode()
    return {"version": 1, "type": "turn_credentials", "username": username,
            "credential": password, "expires_at": expires,
            "urls": [f"turn:{hostname}:3478?transport=udp",
                     f"turn:{hostname}:3478?transport=tcp",
                     f"turns:{hostname}:5349?transport=tcp"]}


def turn_config(cfg, secret, root=ROOT):
    bind, public = cfg["bind_ip"], cfg["public_ip"]
    lines = [
        f"listening-ip={bind}", f"relay-ip={bind}", "listening-port=3478",
        "tls-listening-port=5349", f"realm={cfg['hostname']}",
        "fingerprint", "use-auth-secret", f"static-auth-secret={secret}",
        f"cert={root / 'tls.crt'}", f"pkey={root / 'tls.key'}",
        "no-tlsv1", "no-tlsv1_1", "no-dtls", "no-tcp-relay",
        "no-cli", "no-multicast-peers", "relay-threads=1",
        "min-port=49160", "max-port=49259", "total-quota=32", "user-quota=4",
        "max-bps=1000000", "bps-capacity=8000000", "max-allocate-lifetime=600",
        "userdb=/tmp/turn.sqlite", "pidfile=/tmp/turn.pid",
        "no-stdout-log", "simple-log", "log-file=/dev/null",
    ]
    if bind != public:
        lines.append(f"external-ip={public}/{bind}")
    for block in ("0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8",
                  "169.254.0.0/16", "172.16.0.0/12", "192.0.0.0/24",
                  "192.168.0.0/16", "198.18.0.0/15", "224.0.0.0/4", "240.0.0.0/4"):
        net = ipaddress.IPv4Network(block)
        lines.append(f"denied-peer-ip={net.network_address}-{net.broadcast_address}")
    # Coturn 4.6.1 behandelt :: als familienübergreifenden Wildcard-Minimalwert.
    # Seine IPv6-Bereichsprüfung vergleicht außerdem einzelne Bytes.
    # 16 Bereiche mit jeweils einem gesetzten Byte decken jede Nichtnull-IPv6-
    # Adresse ab, ohne IPv4 zu sperren. :: wird von coturn selbst abgewiesen.
    ipv6_max = ipaddress.IPv6Address((1 << 128) - 1)
    for index in range(16):
        ipv6_min = ipaddress.IPv6Address(1 << (8 * index))
        lines.append(f"denied-peer-ip={ipv6_min}-{ipv6_max}")
    return "\n".join(lines) + "\n"


class Relay:
    def __init__(self, cfg, secret, alive=lambda: True):
        self.cfg, self.secret, self.alive = cfg, secret, alive
        self.online = {}

    async def health(self, _request):
        ok = self.alive()
        return web.Response(text="ok" if ok else "unavailable", status=200 if ok else 503)

    async def send(self, peer, data):
        ws, lock = peer
        async with asyncio.timeout(2):
            async with lock:
                await ws.send_json(data)

    async def connect(self, request):
        device = request.headers.get("X-Device-ID", "")
        if request.headers.get("Origin") is not None:
            raise web.HTTPForbidden()
        if not authorized(self.cfg["devices"], device, request.headers.get("Authorization", "")):
            raise web.HTTPUnauthorized()
        if not self.alive():
            raise web.HTTPServiceUnavailable()
        if device in self.online:
            raise web.HTTPConflict()
        ws = web.WebSocketResponse(heartbeat=20, compress=False, max_msg_size=65536)
        if not ws.can_prepare(request).ok:
            raise web.HTTPBadRequest()
        peer = (ws, asyncio.Lock())
        self.online[device] = peer
        tokens, last, last_turn = 30.0, time.monotonic(), float("-inf")
        try:
            await ws.prepare(request)
            await self.send(peer, {"version": 1, "type": "ready"})
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    if msg.type == WSMsgType.BINARY:
                        await ws.close(code=1003)
                    break
                now = time.monotonic()
                tokens = min(30.0, tokens + (now - last) * 10)
                last = now
                if tokens < 1:
                    await ws.close(code=1008)
                    break
                tokens -= 1
                try:
                    data = json.loads(msg.data)
                    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
                        raise ValueError()
                    if data.get("type") == "turn_credentials" and set(data) == {"type", "version"}:
                        if now - last_turn < 30:
                            await self.send(peer, {"version": 1, "type": "error", "code": "rate_limited"})
                        else:
                            last_turn = now
                            await self.send(peer, credentials(self.secret, self.cfg["hostname"], device))
                        continue
                    if data.get("type") != "signal" or set(data) != {"type", "version", "to", "payload"}:
                        raise ValueError()
                    target, payload = data["to"], data["payload"]
                    if not isinstance(target, str) or not isinstance(payload, str):
                        raise ValueError()
                    if not payload or len(payload.encode()) > 32768:
                        raise ValueError()
                except (ValueError, TypeError, RecursionError, UnicodeError):
                    await ws.close(code=1007)
                    break
                if target not in self.cfg["devices"][device]["peers"]:
                    code = "forbidden"
                else:
                    dest = self.online.get(target)
                    code = "peer_unavailable"
                    if dest and dest[0].prepared and not dest[0].closed:
                        try:
                            await self.send(dest, {"version": 1, "type": "signal", "from": device, "payload": payload})
                            continue
                        except (TimeoutError, ConnectionError, RuntimeError):
                            pass
                await self.send(peer, {"version": 1, "type": "error", "code": code})
        except (ConnectionError, TimeoutError, RuntimeError):
            pass
        finally:
            self.online.pop(device, None)
            await ws.close()
        return ws

    async def shutdown(self, _app):
        await asyncio.gather(*(ws.close(code=1001) for ws, _ in list(self.online.values())),
                             return_exceptions=True)

    def app(self):
        app = web.Application(client_max_size=65536)
        app.router.add_get("/healthz", self.health)
        app.router.add_get("/relay/v1", self.connect)
        app.on_shutdown.append(self.shutdown)
        return app


async def wait_turn(proc, host):
    for _ in range(50):
        if proc.returncode is not None:
            raise RuntimeError("coturn exited")
        try:
            _, writer = await asyncio.wait_for(asyncio.open_connection(host, 3478), 0.3)
            writer.close()
            await writer.wait_closed()
            return
        except (OSError, TimeoutError):
            await asyncio.sleep(0.1)
    raise RuntimeError("coturn not listening")


async def main():
    cfg, secret = load_config()
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.minimum_version = ssl.TLSVersion.TLSv1_2
    tls.load_cert_chain(ROOT / "tls.crt", ROOT / "tls.key")
    os.umask(0o077)
    path = Path("/tmp/turnserver.conf")
    path.write_text(turn_config(cfg, secret))
    proc = await asyncio.create_subprocess_exec("turnserver", "-c", str(path),
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
    runner, tasks = None, []
    try:
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, stop.set)
        await wait_turn(proc, cfg["bind_ip"])
        runner = web.AppRunner(Relay(cfg, secret, lambda: proc.returncode is None).app(),
                               access_log=None, shutdown_timeout=3)
        await runner.setup()
        await web.TCPSite(runner, cfg["bind_ip"], 8443, ssl_context=tls).start()
        print("relay started", flush=True)
        tasks = [asyncio.create_task(stop.wait()), asyncio.create_task(proc.wait())]
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        if proc.returncode is not None and not stop.is_set():
            raise RuntimeError("coturn exited")
    finally:
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        if runner is not None:
            await runner.cleanup()
        if proc.returncode is None:
            proc.terminate()
            try:
                await asyncio.wait_for(proc.wait(), 5)
            except TimeoutError:
                proc.kill()
                await proc.wait()
        path.unlink(missing_ok=True)


def healthcheck():
    # Lokaler TLS-Test mit Zertifikatsprüfung und festem Ziel.
    cfg, _ = load_config()
    ctx = ssl.create_default_context(cafile=str(ROOT / "tls.crt"))
    ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    with socket.create_connection((cfg["bind_ip"], 8443), timeout=3) as raw:
        with ctx.wrap_socket(raw, server_hostname=cfg["hostname"]) as conn:
            conn.sendall(b"GET /healthz HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n")
            response = http.client.HTTPResponse(conn)
            response.begin()
            return response.status == 200 and response.read(16) == b"ok"


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["health"]:
            sys.exit(0 if healthcheck() else 1)
        if sys.argv[1:]:
            sys.exit(2)
        asyncio.run(main())
    except Exception:
        # Keine Tokens, Konfigurationswerte oder SDP protokollieren.
        print("relay startup/runtime failure", file=sys.stderr, flush=True)
        sys.exit(1)
