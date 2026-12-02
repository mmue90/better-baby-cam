"""Lokaler Medienprozess; noch kein produktiver Netzwerkdienst."""

import argparse
import logging
import signal
from dataclasses import asdict
from importlib.metadata import version
from math import isfinite
from threading import Event
from time import monotonic

LOG = logging.getLogger("babycam.media")


def run_monitor(config, stop, duration=None):
    from babycam.media.analysis_worker import AnalysisWorker
    from babycam.media.camera import Camera
    from babycam.media.media_health import MediaHealth
    from babycam.media.motion_detector import MotionDetector

    detector = MotionDetector(**asdict(config.motion))
    with Camera() as camera:
        health = MediaHealth(
            startup_timeout=config.startup_timeout,
            camera_timeout=config.camera_timeout,
            analysis_timeout=config.motion.max_gap,
        )
        worker = AnalysisWorker(camera, detector, health)
        try:
            worker.start()
            deadline = None if duration is None else monotonic() + duration
            last = None
            next_report = 0.0
            while not stop.is_set():
                snapshot = health.snapshot()
                state = (snapshot.state, snapshot.reason, snapshot.motion_active)
                now = monotonic()
                if state != last or now >= next_report:
                    LOG.info(
                        "state=%s reason=%s motion=%s samples=%d max_gap_ms=%.1f "
                        "camera_age=%s analysis_age=%s",
                        *state, snapshot.samples, snapshot.max_gap * 1000,
                        snapshot.camera_age, snapshot.analysis_age,
                    )
                    last = state
                    next_report = now + 5
                if snapshot.state == "FAILED":
                    return 1
                if deadline is not None and now >= deadline:
                    return 0 if snapshot.state == "MONITORING" else 1
                stop.wait(0.05)
            return 0 if health.snapshot().state != "FAILED" else 1
        finally:
            worker.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="babycam-media")
    parser.add_argument("--version", action="version", version=version("better-baby-cam-child"))
    parser.add_argument("--check-config", action="store_true")
    parser.add_argument("--lab-monitor", action="store_true")
    parser.add_argument("--config", default="/etc/babycam/config.yaml")
    parser.add_argument("--duration", type=float)
    args = parser.parse_args(argv)
    if not args.check_config and not args.lab_monitor:
        parser.print_usage()
        print("babycam-media: Kein produktiver Dienst verfügbar; Labormodus wählen.")
        return 1
    if args.check_config and args.lab_monitor:
        parser.error("Genau einen Labormodus wählen")
    if args.duration is not None and (
        not args.lab_monitor or not isfinite(args.duration) or args.duration <= 0
    ):
        parser.error("--duration nur für positiven, endlichen Labormonitor")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    from babycam.common.config import ConfigError, load_config

    try:
        config = load_config(args.config)
    except ConfigError as exc:
        LOG.error("Konfigurationsfehler: %s", exc)
        return 2
    if args.check_config:
        LOG.info("Konfiguration gültig; keine Hardware geöffnet")
        return 0
    stop = Event()

    def request_stop(*_):
        stop.set()

    previous = {}
    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            previous[sig] = signal.signal(sig, request_stop)
        LOG.info("Lokaler Labormonitor; kein READY, keine Übertragung")
        return run_monitor(config, stop, args.duration)
    except Exception:
        LOG.exception("Medienprozess fehlgeschlagen")
        return 1
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


if __name__ == "__main__":
    raise SystemExit(main())
