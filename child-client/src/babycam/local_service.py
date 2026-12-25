"""Lokaler Dauerbetrieb, standardmäßig ohne Encoder- oder Netzwerkfreigabe."""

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
from babycam.core.control_status import Publisher
from babycam.core.ipc_v5 import ComponentClient, ComponentState
from babycam.core.local_events import LocalEvents
from babycam.core.session_lease import SessionProbe
from babycam.media.component_runtime import ComponentRuntime
from babycam.media.event_bridge import EventBridge
from babycam.media.event_trace import EventTrace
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

    def __init__(self, *, core=False):
        self.core = core
        self.mode = os.getenv("BABYCAM_I45", "locked")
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
            if not self.core:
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
        active = any(records[n]["state"] in ("STARTING", "ACTIVE", "STOPPING") for n in ENCODERS)
        if self.mode not in ("discard", "webrtc") and active:
            raise RuntimeError("Unerwartete Encoderaktivität")
        if not current(status, now):
            self.reset("Status veraltet")
            return
        encoders = tuple(records[n]["reason"] or records[n]["state"] for n in ENCODERS)
        if self.encoders != encoders:
            if self.mode == "locked":
                LOG.info("local_encoder h264=%s opus=%s transmission=LOCKED", *encoders)
            else:
                LOG.info("i45_encoder h264=%s opus=%s mode=%s", *encoders, self.mode)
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
                if self.core:
                    self.previous = None
                self.report(f"{name} ohne Fortschritt")
                return
        self.previous = sample
        self.next_check = now + 1
        self.monitoring = True
        self.report("Lokale Analyse aktiv, Modus " + self.mode)
        if not self.core:
            notify("WATCHDOG=1" if self.ready else "READY=1\nWATCHDOG=1")
        self.ready = True
        if now >= self.next_report:
            LOG.info("local_counts %s", " ".join(f"{n}={sample[n][1]}" for n in LOCAL))
            self.next_report = now + 30


def run_media(config, stop, progress, prepare, transport=None):
    integrated = progress.mode in ("discard", "webrtc")
    if (progress.mode == "webrtc") != (transport is not None):
        raise ValueError("Transportkonfiguration widersprüchlich")
    if integrated:
        from babycam.media.gst_opus import prepare_gstreamer
        from babycam.media.native.audio import NativeAudio
        from babycam.media.native.bindings import load_library
        from babycam.media.real_audio_diagnostics import DEFAULT_BUFFER_MS

        prepare_gstreamer()
        audio = NativeAudio(load_library("/opt/babycam/lib/libbabycam_gate.so"))
        if transport is not None and os.getenv("BABYCAM_I46") == "1":
            from babycam.media.standby import StandbyBridge

            bridge = StandbyBridge()
        else:
            bridge = EventBridge(network=transport is not None)
        options = audio.options(DEFAULT_BUFFER_MS)
        # Bereits vor dem ersten ALSA-Block vorbereitet.
        options["opus_prepare"] = None
        runtime = ComponentRuntime(config, bridge=bridge, encoded_output=True, **options)
        runtime.output.native_audio = audio
        LOG.info("i45_native_audio=enabled buffer_ms=%d", DEFAULT_BUFFER_MS)
    else:
        runtime = ComponentRuntime(
            config, bridge=MonitorBridge(), preparation_factory=LocalPreparation
        )
    sink = None
    trace = EventTrace("media")
    server = IpcServer(DEFAULT_SOCKET, runtime.bridge)
    try:
        runtime.start()
        runtime.poll()
        server.start()
        if transport is not None:
            transport.start(runtime.output, bridge)
        elif integrated:
            from babycam.media.runtime_encoded_lab import LocalRuntimeSink

            sink = LocalRuntimeSink(runtime.output)
            sink.start()
        while not stop.is_set():
            if server.failed.is_set():
                raise RuntimeError("IPC-Server fehlgeschlagen")
            if integrated:
                bridge.poll_owner()
                if transport is not None:
                    transport.check()
                if sink is not None and sink.failed:
                    raise RuntimeError("Lokale Prüfsenke ausgefallen")
            elif prepare.is_set() and progress.monitoring:
                prepare.clear()
                runtime.preparation.request()
            status = runtime.poll()
            trace.observe(status["components"], monotonic())
            progress.update(status, monotonic())
            stop.wait(0.025 if os.getenv("BABYCAM_I46") == "1" else 0.05)
    finally:
        try:
            server.revoke()
            if integrated:
                bridge.update_owner(None, monotonic())
            if transport is not None:
                transport.close()
            if sink is not None:
                sink.close()
                LOG.info("i45_discard counts=%s", sink.counts)
        finally:
            try:
                runtime.close()
            finally:
                server.close()


class CoreHealth:
    """Nur die Hauptschleife darf nach abgeschlossener Arbeit den Watchdog bedienen."""

    def __init__(self, started):
        self.started = started
        self.ready = False
        self.next_pulse = 0.0
        self.state = None
        self.outage = None
        self.interruptions = 0

    def complete(self, progress, connected, now):
        if not connected:
            state = "IPC_LOST"
        elif progress.monitoring:
            state = "MONITORING"
        elif progress.previous is None:
            state = "MEDIA_UNHEALTHY"
        else:
            state = "VERIFYING"
        if state != self.state:
            if state == "MONITORING" and self.outage is not None:
                duration = now - self.outage
                LOG.info("outage_end id=%d duration_s=%.3f", self.interruptions, duration)
                self.outage = None
            elif self.outage is None and (
                self.state == "MONITORING" or state in ("IPC_LOST", "MEDIA_UNHEALTHY")
            ):
                self.interruptions += 1
                self.outage = now
                LOG.warning("outage_start id=%d cause=%s", self.interruptions, state)
            self.state = state
            LOG.info("core_loop=RUNNING supervision=%s", state)
            detail = progress.last if state == "MONITORING" else state
            notify(f"STATUS={detail} interruptions={self.interruptions}")
        # Beim normalen Start zunächst die Vergleichsprobe abwarten. Bei Störung
        # muss der Core trotzdem betriebsfähig bleiben und seinen Zustand melden.
        if not self.ready and (progress.monitoring or now - self.started >= 4):
            notify("READY=1\nWATCHDOG=1")
            self.ready = True
            self.next_pulse = now + 1
        elif self.ready and now >= self.next_pulse:
            notify("WATCHDOG=1")
            self.next_pulse = now + 1


async def run_core(config, stop, progress):
    progress.core = True
    trace = EventTrace("core")
    health = CoreHealth(progress.started)
    integrated = progress.mode in ("discard", "webrtc")
    publisher = Publisher(window=True) if integrated else Publisher()
    requests = (None, None)
    probe = SessionProbe(network=progress.mode == "webrtc")
    demand = LocalEvents(config.hold_seconds, progress.started, network=progress.mode == "webrtc")
    client = ComponentClient(DEFAULT_SOCKET)
    state = ComponentState(config.hold_seconds, independent=os.getenv("BABYCAM_I46") == "1")
    interval = 0.04 if os.getenv("BABYCAM_I46") == "1" else POLL_INTERVAL
    delay = interval
    events = None
    loop = asyncio.get_running_loop()
    loss_timer = None

    def refresh_loss():
        # Nur den bekannten Ausfall erneuern, auch während eines Verbindungsversuchs.
        # Bei blockierter Ereignisschleife verfällt der Status weiterhin nach 1 s.
        nonlocal loss_timer
        publisher.publish("IPC_LOST", None, monotonic())
        probe.update(None, monotonic())
        loss_timer = loop.call_later(0.4, refresh_loss)

    try:
        while not stop.is_set():
            try:
                if client.writer is None:
                    await client.connect()
                status = await client.exchange(*requests)
                now = monotonic()
                state.update(status, now)
                progress.update(status, now)
                records = status["components"]
                trace.observe(records, now)
                demand.update(records, now, monitoring=progress.monitoring)
                local = "MONITORING" if progress.monitoring else "WAITING"
                observed = (local, records["motion"]["active"], records["vox"]["active"])
                if events != observed:
                    LOG.info("local_state=%s motion=%s vox=%s", *observed)
                    events = observed
                connected = True
                if loss_timer is not None:
                    loss_timer.cancel()
                    loss_timer = None
                delay = interval
            except (OSError, EOFError, ValueError, RecursionError):
                state = ComponentState(
                    config.hold_seconds, independent=os.getenv("BABYCAM_I46") == "1"
                )
                requests = (None, None)
                connected = False
                events = None
                demand.update(None, monotonic(), monitoring=False)
                progress.reset("IPC getrennt oder ungültig")
                if loss_timer is None:
                    refresh_loss()
                await client.close()
                delay = min(2.0, delay * 2)
            health.complete(progress, connected, monotonic())
            if connected:
                publisher.publish(health.state, records, monotonic(), demand.sources)
                owner = probe.update(publisher.event_id, monotonic())
                if integrated:
                    requests = state.requests(
                        monotonic(),
                        permitted=owner is not None and progress.monitoring,
                        trigger=demand.last_trigger,
                    )
            await asyncio.sleep(delay)
    finally:
        if loss_timer is not None:
            loss_timer.cancel()
        await client.close()


def main(transport=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=("media", "core"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    from importlib.metadata import PackageNotFoundError, version

    from babycam.media.video_encoder import video_bitrate

    try:
        package = version("better-baby-cam-child")
    except PackageNotFoundError:
        package = "source"
    LOG.info(
        "service=%s version=%s build=I4.6.10-1 video_bps=%d",
        args.role,
        package,
        video_bitrate(),
    )
    stop = Event()
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: stop.set())
    progress = Progress(core=args.role == "core")
    progress.report("Lokaler Dienst startet")
    try:
        config = load_config()
        if args.role == "media":
            prepare = Event()
            signal.signal(signal.SIGUSR1, lambda *_: prepare.set())
            run_media(config, stop, progress, prepare, transport)
        else:
            asyncio.run(run_core(config, stop, progress))
    finally:
        notify("STOPPING=1")


if __name__ == "__main__":
    main()
