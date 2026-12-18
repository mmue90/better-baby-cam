"""Lokaler Dauerbetrieb ohne Empfänger, Medienfreigabe oder Netzwerktransport."""

import argparse
import asyncio
import logging
import os
import signal
import socket
from threading import Event
from time import monotonic

from babycam.common.config import load_config
from babycam.common.protocol import DEFAULT_SOCKET, POLL_INTERVAL
from babycam.common.protocol_v5 import ENCODERS, current, fresh
from babycam.core.ipc_v5 import ComponentClient, ComponentState
from babycam.media.component_runtime import ComponentRuntime
from babycam.media.ipc_server import IpcServer
from babycam.media.ipc_v5_bridge import ComponentBridge
from babycam.media.local_preparation import LocalPreparation

LOCAL = ("camera", "motion", "capture", "vox")
LOG = logging.getLogger(__name__)


class MonitorBridge(ComponentBridge):
    def exchange(self, epoch, requested):
        if requested != (None, None):
            self.disconnect(epoch)
            raise ValueError("Lokaler Betrieb ohne Encoderfreigaben")
        return super().exchange(epoch, requested)


def notify(message):
    address = os.environ.get("NOTIFY_SOCKET")
    if address:
        if address.startswith("@"):
            address = "\0" + address[1:]
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sender:
            sender.settimeout(0.5)
            sender.sendto(message.encode(), address)


class Progress:
    """Nur Fortschritt aller vier Pfade seit der letzten Probe zählt."""

    def __init__(self):
        self.started = monotonic()
        self.monitoring = False
        self.encoders = None
        self.ready = False
        self.previous = None
        self.last = None
        self.next_check = 0.0
        self.next_report = 0.0

    def report(self, message):
        if self.last != message:
            notify("STATUS=" + message)
            LOG.info("elapsed_ms=%.1f %s", (monotonic() - self.started) * 1000, message)
            self.last = message

    def reset(self, reason):
        self.monitoring = False
        self.previous = None
        self.next_check = 0.0
        self.report(reason)

    def update(self, status, now):
        records = status["components"]
        if any(records[n]["state"] in ("STARTING", "ACTIVE", "STOPPING") for n in ENCODERS):
            raise RuntimeError("Unerwartete Encoderaktivität")
        if not current(status, now):
            self.reset("Status veraltet")
            return
        encoders = tuple(records[n]["reason"] or records[n]["state"] for n in ENCODERS)
        if self.encoders != encoders:
            LOG.info("local_encoder h264=%s opus=%s transmission=LOCKED", *encoders)
            self.encoders = encoders
        for name in LOCAL:
            record = records[name]
            if not fresh(record, name, now):
                self.reset(f"{name} {record['state']} ohne frischen Status")
                return
        sample = {n: (records[n]["generation"], records[n]["count"]) for n in LOCAL}
        if self.previous is None or any(self.previous[n][0] != sample[n][0] for n in LOCAL):
            self.monitoring = False
            self.previous = sample
            self.next_check = now + 1
            self.report("Warte auf lokalen Fortschritt")
            return
        if now < self.next_check:
            return
        for name in LOCAL:
            if sample[name][1] <= self.previous[name][1]:
                self.monitoring = False
                self.report(f"{name} ohne Fortschritt")
                return
        self.previous = sample
        self.next_check = now + 1
        self.monitoring = True
        self.report("Lokale Analyse aktiv, Übertragung gesperrt")
        notify("WATCHDOG=1" if self.ready else "READY=1\nWATCHDOG=1")
        self.ready = True
        if now >= self.next_report:
            LOG.info("local_counts %s", " ".join(f"{n}={sample[n][1]}" for n in LOCAL))
            self.next_report = now + 30


def run_media(config, stop, progress, prepare):
    runtime = ComponentRuntime(
        config, bridge=MonitorBridge(), preparation_factory=LocalPreparation
    )
    server = IpcServer(DEFAULT_SOCKET, runtime.bridge)
    try:
        runtime.start()
        runtime.poll()
        server.start()
        while not stop.is_set():
            if server.failed.is_set():
                raise RuntimeError("IPC-Server fehlgeschlagen")
            if prepare.is_set() and progress.monitoring:
                prepare.clear()
                runtime.preparation.request()
            status = runtime.poll()
            progress.update(status, monotonic())
            stop.wait(0.05)
    finally:
        try:
            server.revoke()
        finally:
            try:
                runtime.close()
            finally:
                server.close()


async def run_core(config, stop, progress):
    client = ComponentClient(DEFAULT_SOCKET)
    state = ComponentState(config.hold_seconds)
    delay = POLL_INTERVAL
    events = None
    try:
        while not stop.is_set():
            try:
                if client.writer is None:
                    await client.connect()
                status = await client.exchange()
                now = monotonic()
                state.update(status, now)
                progress.update(status, now)
                records = status["components"]
                local = "MONITORING" if progress.monitoring else "WAITING"
                observed = (local, records["motion"]["active"], records["vox"]["active"])
                if events != observed:
                    LOG.info("local_state=%s motion=%s vox=%s", *observed)
                    events = observed
                delay = POLL_INTERVAL
            except (OSError, EOFError, ValueError, RecursionError):
                state = ComponentState(config.hold_seconds)
                events = None
                progress.reset("IPC getrennt oder ungültig")
                await client.close()
                delay = min(2.0, delay * 2)
            await asyncio.sleep(delay)
    finally:
        await client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=("media", "core"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    stop = Event()
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: stop.set())
    progress = Progress()
    progress.report("Lokaler Dienst startet")
    try:
        config = load_config()
        if args.role == "media":
            prepare = Event()
            signal.signal(signal.SIGUSR1, lambda *_: prepare.set())
            run_media(config, stop, progress, prepare)
        else:
            asyncio.run(run_core(config, stop, progress))
    finally:
        notify("STOPPING=1")


if __name__ == "__main__":
    main()
