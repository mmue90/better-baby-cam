"""Synthetische TURN-Last im internen Testnetz; niemals am Produktivdienst."""
import asyncio
import json
import os
import select
import socket
import struct
import threading
import time
from contextlib import AsyncExitStack
from pathlib import Path

from aiohttp import ClientSession
from turn_integration import Turn, SERVER, CLIENT, tls_context

WORK = Path("/bench")
PACKET = 1200
RATE = 3_032_000
HEADER = struct.Struct("!IQ")
PROBE_EVERY = 100


def publish(name, value):
    tmp = WORK / (name + ".tmp")
    tmp.write_text(json.dumps(value))
    tmp.replace(WORK / name)


def readable(sock, timeout):
    return (hasattr(sock, "pending") and sock.pending() > 0) or bool(select.select([sock], [], [], timeout)[0])


def channel_payload(turn):
    frame = turn.receive()
    channel, size = struct.unpack("!HH", frame[:4])
    if channel != 0x4001 or len(frame) < 4 + size:
        raise ValueError("unexpected channel frame")
    return frame[4:4+size]


class Stream:
    def __init__(self, mode, route, credentials):
        self.sender = Turn(mode, credentials[0])
        self.receiver = None
        self.peer = None
        try:
            self.sender.allocate()
            if route == "dual":
                self.receiver = Turn(mode, credentials[1])
                self.receiver.allocate()
                self.sender.bind(self.receiver.address)
                self.receiver.bind(self.sender.address)
            else:
                self.peer = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                self.peer.bind((CLIENT, 0))
                self.peer.settimeout(3)
                self.sender.bind(self.peer.getsockname())
            self.body = os.urandom(PACKET - HEADER.size)
            self.sent = 0
            self.received = set()
            self.duplicates = self.reordered = self.invalid = 0
            self.rtt = []
            self.jitter = 0.0
            self.errors = []
        except BaseException:
            self.close()
            raise

    def close(self):
        # Jede Messung verwendet einen frischen Server; keine alten Allocations wiederverwenden.
        for sock in (self.sender.socket, self.receiver.socket if self.receiver else None, self.peer):
            if sock is not None:
                sock.close()

    def send_loop(self, start, end):
        try:
            interval = PACKET * 8 / RATE
            next_send = start
            while time.monotonic() < end:
                now = time.monotonic()
                if now < next_send:
                    time.sleep(min(next_send-now, .002))
                    continue
                stamp = time.monotonic_ns()
                self.sender.send_channel(HEADER.pack(self.sent, stamp) + self.body)
                self.sent += 1
                next_send += interval
                # Kein unbeschränkter Nachholburst bei Scheduler-Verzögerungen.
                if next_send < now - interval:
                    next_send = now + interval
                while readable(self.sender.socket, 0):
                    echo = channel_payload(self.sender)
                    seq, sent_ns = HEADER.unpack(echo)
                    if seq % PROBE_EVERY or seq >= self.sent:
                        raise ValueError("invalid echo")
                    self.rtt.append((time.monotonic_ns()-sent_ns)/1e6)
            # Letzte Echoantworten noch erfassen.
            until = end + .7
            while time.monotonic() < until:
                if readable(self.sender.socket, .03):
                    echo = channel_payload(self.sender)
                    seq, sent_ns = HEADER.unpack(echo)
                    if seq % PROBE_EVERY or seq >= self.sent:
                        raise ValueError("invalid echo")
                    self.rtt.append((time.monotonic_ns()-sent_ns)/1e6)
        except Exception as exc:
            self.errors.append("sender:" + type(exc).__name__)

    def receive_loop(self, end):
        highest = -1
        previous_transit = None
        try:
            sock = self.receiver.socket if self.receiver else self.peer
            while time.monotonic() < end + .7:
                if not readable(sock, .03):
                    continue
                if self.receiver:
                    payload = channel_payload(self.receiver)
                else:
                    payload, address = self.peer.recvfrom(2048)
                    if address != self.sender.address:
                        self.invalid += 1
                        continue
                if len(payload) != PACKET or payload[HEADER.size:] != self.body:
                    self.invalid += 1
                    continue
                seq, sent_ns = HEADER.unpack(payload[:HEADER.size])
                if seq in self.received:
                    self.duplicates += 1
                    continue
                self.received.add(seq)
                if seq < highest:
                    self.reordered += 1
                highest = max(highest, seq)
                transit = (time.monotonic_ns()-sent_ns)/1e6
                if previous_transit is not None:
                    self.jitter += (abs(transit-previous_transit)-self.jitter)/16
                previous_transit = transit
                if seq % PROBE_EVERY == 0:
                    if self.receiver:
                        self.receiver.send_channel(payload[:HEADER.size])
                    else:
                        self.peer.sendto(payload[:HEADER.size], self.sender.address)
        except Exception as exc:
            self.errors.append("receiver:" + type(exc).__name__)

    def result(self):
        valid = sum(0 <= seq < self.sent for seq in self.received)
        return {"sent": self.sent, "received": valid, "duplicates": self.duplicates,
                "reordered": self.reordered, "invalid": self.invalid + len(self.received)-valid,
                "rtt_ms": self.rtt, "jitter_ms": self.jitter, "errors": self.errors}


async def run():
    spec = json.loads((WORK / "input.json").read_text())
    mode, route, count, duration = (spec[k] for k in ("mode","route","streams","seconds"))
    streams, idle_turns = [], []
    try:
        async with AsyncExitStack() as stack:
            session = await stack.enter_async_context(ClientSession())
            credentials = []
            # WSS bleibt während der Messung verbunden.
            for device, token in spec["tokens"].items():
                ws = await stack.enter_async_context(session.ws_connect(
                    f"wss://{SERVER}:8443/relay/v1", ssl=tls_context(),
                    headers={"X-Device-ID": device, "Authorization": "Bearer " + token},
                    heartbeat=20))
                if (await ws.receive_json(timeout=3))["type"] != "ready":
                    raise RuntimeError("WSS not ready")
                await ws.send_json({"version":1,"type":"turn_credentials"})
                reply = await ws.receive_json(timeout=3)
                if reply["type"] != "turn_credentials":
                    raise RuntimeError("credentials rejected")
                credentials.append((reply["username"],reply["credential"]))
            if route == "idle-connected":
                for cred in credentials:
                    turn = Turn(mode, cred)
                    idle_turns.append(turn)
                    turn.allocate()
                idle_turns[0].bind(idle_turns[1].address)
                idle_turns[1].bind(idle_turns[0].address)
            for i in range(count):
                try:
                    streams.append(Stream(mode, route, credentials[i*2:i*2+2]))
                except AssertionError as exc:
                    if str(exc) == "allocation failed: 486":
                        publish("result.json", {"status":"capacity_rejected","allocated_streams":len(streams)})
                        return
                    raise
            publish("ready.json", {"allocations":count*(2 if route=="dual" else 1)+len(idle_turns)})
            limit = time.monotonic()+30
            while not (WORK/"go").exists():
                if time.monotonic()>limit:
                    raise TimeoutError("start signal")
                await asyncio.sleep(.02)
            start = time.monotonic()+.1
            end = start+duration
            threads = []
            for stream in streams:
                threads.extend([threading.Thread(target=stream.receive_loop,args=(end,),daemon=True),
                                threading.Thread(target=stream.send_loop,args=(start,end),daemon=True)])
            for thread in threads:
                thread.start()
            await asyncio.sleep(max(0,end-time.monotonic()))
            publish("active_done.json", {})
            # Drain-Fenster nach Messende für verspätete Pakete.
            for thread in threads:
                await asyncio.to_thread(thread.join, 5)
            if any(t.is_alive() for t in threads):
                raise TimeoutError("traffic worker")
            rows = [s.result() for s in streams]
            status = "ok" if all(not r["errors"] and not r["invalid"] for r in rows) else "traffic_error"
            publish("result.json", {"status":status,"streams":rows})
    finally:
        for stream in streams:
            stream.close()
        for turn in idle_turns:
            turn.socket.close()


if __name__ == "__main__":
    try:
        asyncio.run(run())
    except Exception as exc:
        # Keine Credentials oder Signaling-Inhalte im Bericht.
        publish("result.json", {"status":"error","error":type(exc).__name__,
                               "detail":str(exc) if isinstance(exc, AssertionError) else ""})
        raise SystemExit(1)
