"""Lokaler Core-Labormodus: Ereignisentscheidung über IPC."""

import argparse
import asyncio
import logging
import signal
import sys
from importlib.metadata import version
from math import isfinite
from threading import Event
from time import monotonic

from babycam.common.protocol import AV_VERSION, DEFAULT_SOCKET, POLL_INTERVAL, VERSION
from babycam.core.ipc_client import IpcClient
from babycam.core.state_manager import StateManager

LOG = logging.getLogger("babycam.core")


async def run_core(config, path, stop, duration=None, *, av=False):
    state = StateManager(config.hold_seconds)
    client = IpcClient(path, version=AV_VERSION if av else VERSION)
    deadline = None if duration is None else monotonic() + duration
    previous = None
    next_report = 0.0
    retry = 0.5
    try:
        while not stop.is_set() and (deadline is None or monotonic() < deadline):
            try:
                if client.writer is None:
                    await client.connect()
                    state.reset()
                decision = state.decision(monotonic())
                status = await client.exchange(decision.encoding_requested)
                state.update(status)
                retry = 0.5
                decision = state.decision(monotonic())
                current = (
                    status["state"],
                    status["reason"],
                    status["motion_active"],
                    decision.state,
                    status["encoder_state"],
                    status["encoder_cycles"],
                    status.get("sound_active"),
                )
                now = monotonic()
                if current != previous or now >= next_report:
                    LOG.info(
                        "ipc=CONNECTED media=%s reason=%s motion=%s event=%s encoder=%s "
                        "cycle=%d sound=%s samples=%d hold_remaining=%.2f "
                        "frames=%d max_gap_ms=%.1f",
                        *current,
                        status["samples"],
                        decision.hold_remaining,
                        status["encoder_frames"],
                        status["max_gap"] * 1000,
                    )
                    if av:
                        LOG.info(
                            "audio_initialized=%s audio_blocks=%d audio_age=%s "
                            "audio_max_gap_ms=%.1f clipped=%d last_sound_at=%s",
                            status["audio_initialized"],
                            status["audio_blocks"],
                            status["audio_age"],
                            status["audio_max_gap"] * 1000,
                            status["audio_clipped"],
                            status["last_sound_at"],
                        )
                    previous = current
                    next_report = now + 5
                await asyncio.sleep(POLL_INTERVAL)
            except (OSError, EOFError, ValueError, TimeoutError, RecursionError):
                state.reset()
                await client.close()
                if previous != ("DISCONNECTED",):
                    LOG.warning(
                        "ipc=DISCONNECTED media=UNKNOWN motion=None sound=None; keine Freigabe"
                    )
                    previous = ("DISCONNECTED",)
                until = monotonic() + retry
                while not stop.is_set() and monotonic() < until:
                    if deadline is not None and monotonic() >= deadline:
                        break
                    await asyncio.sleep(0.05)
                retry = min(2.0, retry * 2)
        state.decision(monotonic())  # Gültigkeit auch am Laufzeitende prüfen.
        return 0 if state.status is not None and state.status["state"] == "MONITORING" else 1
    finally:
        # EOF widerruft die Freigabe auch bei SIGTERM; kein erneuter Startauftrag.
        state.reset()
        await client.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="babycam-core")
    parser.add_argument("--version", action="version", version=version("better-baby-cam-child"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--lab-ipc", action="store_true")
    mode.add_argument("--lab-av", action="store_true")
    mode.add_argument("--lab-ipc-v3", action="store_true")
    mode.add_argument("--lab-recovery", action="store_true")
    mode.add_argument("--lab-ipc-v5", action="store_true")
    parser.add_argument(
        "--lab-continuous", action="store_true", help="Nur begrenzter lokaler IPC-v5-Vergleichstest"
    )
    parser.add_argument("--lab-no-motion", action="store_true")
    parser.add_argument("--lab-no-vox", action="store_true")
    parser.add_argument("--lab-reference-start", action="store_true")
    parser.add_argument("--ipc-socket", default=DEFAULT_SOCKET)
    parser.add_argument("--config", default="/etc/babycam/config.yaml")
    parser.add_argument("--duration", type=float)
    args = parser.parse_args(argv)
    if not (args.lab_ipc or args.lab_av or args.lab_ipc_v3 or args.lab_recovery or args.lab_ipc_v5):
        print("babycam-core: Produktiver Dienst noch nicht implementiert.", file=sys.stderr)
        return 1
    if args.duration is not None and (not isfinite(args.duration) or args.duration <= 0):
        parser.error("--duration muss positiv und endlich sein")
    if args.lab_continuous and (
        not args.lab_ipc_v5 or args.duration is None or args.duration > 205
    ):
        parser.error("--lab-continuous nur mit IPC-v5 und begrenzter Dauer bis 205 s")
    if (
        args.lab_no_motion or args.lab_no_vox or args.lab_reference_start
    ) and not args.lab_continuous:
        parser.error("Laboroptionen nur mit --lab-continuous")
    from babycam.common.config import ConfigError, load_config

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        config = load_config(args.config)
    except ConfigError as exc:
        LOG.error("Konfigurationsfehler: %s", exc)
        return 2
    stop = Event()

    def request_stop(*_):
        stop.set()

    previous = {}
    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            previous[sig] = signal.signal(sig, request_stop)
        LOG.info("IPC-Laborsteuerung; kein autorisierter Empfänger, kein READY")
        if args.lab_ipc_v5:
            from babycam.core.ipc_v5 import run_core_v5

            return asyncio.run(
                run_core_v5(
                    config,
                    args.ipc_socket,
                    stop,
                    args.duration,
                    continuous=args.lab_continuous,
                    lab_no_motion=args.lab_no_motion,
                    lab_no_vox=args.lab_no_vox,
                    lab_reference_start=args.lab_reference_start,
                )
            )
        if args.lab_recovery:
            from babycam.core.ipc_v3 import run_core_v3

            return asyncio.run(
                run_core_v3(config, args.ipc_socket, stop, args.duration, recovery=True)
            )
        if args.lab_ipc_v3:
            from babycam.core.ipc_v3 import run_core_v3

            return asyncio.run(run_core_v3(config, args.ipc_socket, stop, args.duration))
        if args.lab_av:
            return asyncio.run(run_core(config, args.ipc_socket, stop, args.duration, av=True))
        return asyncio.run(run_core(config, args.ipc_socket, stop, args.duration))
    except Exception:
        LOG.exception("Core-Laborprozess fehlgeschlagen")
        return 1
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


if __name__ == "__main__":
    raise SystemExit(main())
