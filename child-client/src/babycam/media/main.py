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


def run_monitor(config, stop, duration=None, *, event_encoding=False, ipc_socket=None, av=False):
    from babycam.common.protocol import AV_VERSION, VERSION
    from babycam.core.event_manager import EventManager
    from babycam.media.analysis_worker import AnalysisWorker
    from babycam.media.audio_worker import AudioWorker
    from babycam.media.camera import Camera
    from babycam.media.ipc_server import IpcServer, MediaBridge
    from babycam.media.media_health import MediaHealth
    from babycam.media.motion_detector import MotionDetector
    from babycam.media.stream_controller import StreamController
    from babycam.media.video_encoder import VideoEncoder

    detector = MotionDetector(**asdict(config.motion))
    with Camera() as camera:
        health = MediaHealth(
            startup_timeout=config.startup_timeout,
            camera_timeout=config.camera_timeout,
            analysis_timeout=config.motion.max_gap,
            audio_required=av,
        )
        worker = AnalysisWorker(camera, detector, health)
        audio = AudioWorker(config.sound, health) if av else None
        controller = (
            StreamController(VideoEncoder(camera), health)
            if event_encoding or ipc_socket is not None
            else None
        )
        bridge = (
            MediaBridge(version=AV_VERSION if av else VERSION) if ipc_socket is not None else None
        )
        server = IpcServer(ipc_socket, bridge) if bridge is not None else None
        last_epoch = 0
        events = EventManager(config.hold_seconds)
        try:
            worker.start()
            if audio is not None:
                audio.start()
            if server is not None:
                bridge.publish(health.snapshot())
                server.start()
            deadline = None if duration is None else monotonic() + duration
            last = None
            next_report = 0.0
            while not stop.is_set():
                if server is not None and server.failed.is_set():
                    health.fail("ipc_server_error")
                snapshot = health.snapshot()
                now = monotonic()
                # Auch während der Encoderübergänge erfasste Ereignisse bleiben
                # über last_motion_at erhalten. Kein Autorisierungsstatus im Labor.
                decision = events.decide(
                    now=now,
                    last_event_at=snapshot.last_motion_at,
                    event_active=snapshot.motion_active is True,
                    healthy=snapshot.state == "MONITORING",
                    permitted=event_encoding,
                )
                requested = decision.encoding_requested
                event_state = decision.state
                ipc_link = "DISABLED"
                if bridge is not None:
                    bridge.publish(snapshot)
                    epoch, requested, ipc_link = bridge.desired()
                    if epoch != last_epoch:
                        # Alte Sitzung immer beenden, auch bei schnellem Reconnect.
                        LOG.info("ipc_epoch=%d; alte Encoderfreigabe widerrufen", epoch)
                        last_epoch = epoch
                        requested = False
                    event_state = "IPC_REQUESTED" if requested else "IPC_IDLE"
                state = (
                    snapshot.state,
                    snapshot.reason,
                    snapshot.motion_active,
                    event_state,
                    snapshot.encoder_state,
                    snapshot.encoder_cycles,
                    ipc_link,
                    snapshot.sound_active,
                )
                if state != last or now >= next_report:
                    LOG.info(
                        "state=%s reason=%s motion=%s samples=%d max_gap_ms=%.1f "
                        "camera_age=%s analysis_age=%s event=%s encoder=%s "
                        "cycle=%d ipc=%s hold_remaining=%.2f frames=%d first_frame_ms=%s "
                        "encoder_max_gap_ms=%.3f encoder_age=%s",
                        *state[:3],
                        snapshot.samples,
                        snapshot.max_gap * 1000,
                        snapshot.camera_age,
                        snapshot.analysis_age,
                        *state[3:7],
                        decision.hold_remaining,
                        snapshot.encoder_frames,
                        snapshot.encoder_first_frame_ms,
                        snapshot.encoder_max_gap_ms,
                        snapshot.encoder_age,
                    )
                    if av:
                        LOG.info(
                            "audio_initialized=%s sound=%s audio_blocks=%d audio_age=%s "
                            "audio_max_gap_ms=%.1f clipped=%d rms_dbfs=%s noise_dbfs=%s "
                            "threshold_dbfs=%s last_sound_at=%s",
                            snapshot.audio_initialized,
                            snapshot.sound_active,
                            snapshot.audio_blocks,
                            snapshot.audio_age,
                            snapshot.audio_max_gap * 1000,
                            snapshot.audio_clipped,
                            snapshot.rms_dbfs,
                            snapshot.noise_dbfs,
                            snapshot.threshold_dbfs,
                            snapshot.last_sound_at,
                        )
                    last = state
                    next_report = now + 5
                if snapshot.state == "FAILED":
                    return 1
                if deadline is not None and now >= deadline:
                    return 0 if snapshot.state == "MONITORING" else 1
                if controller is not None:
                    controller.reconcile(requested and not stop.is_set())
                stop.wait(0.05)
            return 0 if health.snapshot().state != "FAILED" else 1
        finally:
            try:
                if server is not None:
                    server.revoke()
                try:
                    if controller is not None:
                        controller.close()
                        snapshot = health.snapshot()
                        LOG.info(
                            "encoder_final=%s cycles=%d frames_last_cycle=%d "
                            "max_gap_ms=%.1f reason=%s",
                            snapshot.encoder_state,
                            snapshot.encoder_cycles,
                            snapshot.encoder_frames,
                            snapshot.max_gap * 1000,
                            snapshot.reason,
                        )
                        if snapshot.state == "FAILED":
                            raise RuntimeError("Medienfehler beim Beenden")
                finally:
                    if server is not None:
                        server.close()
            finally:
                try:
                    if audio is not None:
                        snapshot = health.snapshot()
                        audio.close()
                        LOG.info(
                            "audio_final blocks=%d max_gap_ms=%.1f clipped=%d reason=%s",
                            snapshot.audio_blocks,
                            snapshot.audio_max_gap * 1000,
                            snapshot.audio_clipped,
                            snapshot.reason,
                        )
                finally:
                    worker.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="babycam-media")
    parser.add_argument("--version", action="version", version=version("better-baby-cam-child"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check-config", action="store_true")
    mode.add_argument("--lab-monitor", action="store_true")
    mode.add_argument("--lab-events", action="store_true")
    mode.add_argument("--lab-ipc", action="store_true")
    mode.add_argument("--lab-av", action="store_true")
    mode.add_argument("--lab-resilience", action="store_true")
    mode.add_argument("--lab-ipc-v3", action="store_true")
    mode.add_argument("--lab-recovery", action="store_true")
    mode.add_argument("--lab-ipc-v5", action="store_true")
    parser.add_argument(
        "--lab-encoded-output",
        action="store_true",
        help="IPC-v5 mit echten Zeitstempeln und lokaler kodierter Prüfsenke, kein Netzwerk",
    )
    parser.add_argument(
        "--lab-runtime-webrtc",
        action="store_true",
        help="IPC-v5 mit echten Encoderpaketen und ausschließlich lokalem WebRTC-Empfänger",
    )
    parser.add_argument("--ipc-socket", default=None)
    parser.add_argument("--config", default="/etc/babycam/config.yaml")
    parser.add_argument("--duration", type=float)
    parser.add_argument(
        "--lab-v5-fault",
        choices=("camera", "motion", "h264", "capture", "vox", "opus", "preparation"),
        help="Einmaliger D8e.3-Laborfehler nach stabiler AV-Kodierung bzw. bei Vorbereitung",
    )
    parser.add_argument("--lab-fail-video-after", type=float)
    parser.add_argument("--lab-fail-audio-after", type=float)
    parser.add_argument("--lab-diagnostics", action="store_true")
    parser.add_argument(
        "--lab-start-order",
        choices=("parallel", "audio-first", "video-first", "dynamic"),
        help="Vergleichsvariante mit Diagnose; Recovery-Standard: dynamic",
    )
    parser.add_argument("--lab-audio-buffer-ms", type=int, choices=(80, 160, 240))
    args = parser.parse_args(argv)
    lab_mode = (
        args.lab_monitor
        or args.lab_events
        or args.lab_ipc
        or args.lab_av
        or args.lab_resilience
        or args.lab_ipc_v3
        or args.lab_recovery
        or args.lab_ipc_v5
    )
    if args.lab_encoded_output and args.lab_runtime_webrtc:
        parser.error("Nur eine lokale Prüfsenke zulässig")
    if (args.lab_encoded_output or args.lab_runtime_webrtc) and (
        not args.lab_ipc_v5
        or args.lab_v5_fault is not None
        or args.duration is None
        or not isfinite(args.duration)
        or not 0 < args.duration <= 600
        or args.ipc_socket is None
    ):
        parser.error("Kodierte Prüfsenke nur mit IPC-v5, privatem Socket und bis 600 s")
    if args.lab_v5_fault is not None and (
        not args.lab_ipc_v5
        or args.duration is None
        or not isfinite(args.duration)
        or not 0 < args.duration <= 600
        or args.ipc_socket is None
    ):
        parser.error("--lab-v5-fault nur mit IPC-v5, privatem Socket und Laufzeit bis 600 s")
    if not (args.check_config or lab_mode):
        parser.print_usage()
        print("babycam-media: Kein produktiver Dienst verfügbar; Labormodus wählen.")
        return 1
    if args.duration is not None and (
        not lab_mode or not isfinite(args.duration) or args.duration <= 0
    ):
        parser.error("--duration nur für positiven, endlichen Labormonitor")
    if args.ipc_socket is not None and not (
        args.lab_ipc or args.lab_av or args.lab_ipc_v3 or args.lab_recovery or args.lab_ipc_v5
    ):
        parser.error("--ipc-socket nur in einem IPC-Labormodus")
    if args.lab_fail_video_after is not None and (
        not (args.lab_resilience or args.lab_ipc_v3 or args.lab_recovery)
        or not isfinite(args.lab_fail_video_after)
        or args.lab_fail_video_after <= 0
        or (args.duration is not None and args.lab_fail_video_after >= args.duration)
    ):
        parser.error("--lab-fail-video-after nur im R20-Labor und innerhalb der Laufzeit")
    if args.lab_fail_audio_after is not None and (
        not args.lab_recovery
        or not isfinite(args.lab_fail_audio_after)
        or args.lab_fail_audio_after <= 0
        or (args.duration is not None and args.lab_fail_audio_after >= args.duration)
    ):
        parser.error("--lab-fail-audio-after nur im Recovery-Labor und innerhalb der Laufzeit")
    if args.lab_diagnostics and not args.lab_recovery:
        parser.error("--lab-diagnostics nur mit --lab-recovery")
    if (args.lab_start_order is not None or args.lab_audio_buffer_ms is not None) and not (
        args.lab_recovery and args.lab_diagnostics
    ):
        parser.error("Start-/Puffervergleich nur im Recovery-Labor mit Diagnose")
    if args.lab_start_order in ("audio-first", "video-first"):
        for seconds in (args.duration, args.lab_fail_video_after, args.lab_fail_audio_after):
            if seconds is not None and seconds <= 4:
                parser.error("Gestaffelter Start: mehr als 4 s bis Ende oder Injektion nötig")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    from babycam.common.config import ConfigError, load_config

    try:
        config = load_config(args.config)
    except ConfigError as exc:
        LOG.error("Konfigurationsfehler: %s", exc)
        return 2
    from babycam.media.diagnostics import DEFAULT_START_ORDER

    start_order = args.lab_start_order or DEFAULT_START_ORDER
    if (
        args.lab_recovery
        and start_order == "dynamic"
        and args.lab_fail_audio_after is not None
        and args.lab_fail_audio_after <= config.audio_start_timeout
    ):
        parser.error("Audioinjektion im dynamischen Start erst nach audio_start_timeout")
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
        if args.lab_runtime_webrtc:
            LOG.info("WebRTC-Loopback-Labor; kein externer Empfänger, kein Produkt-READY")
        else:
            LOG.info("Lokaler Labormonitor; kein READY, keine Übertragung")
        if args.lab_events:
            LOG.info(
                "Lokaler Ereignistest; H.264 wird verworfen; hold_seconds=%.2f", config.hold_seconds
            )
        if args.lab_ipc_v5:
            from babycam.common.protocol import DEFAULT_SOCKET
            from babycam.media.component_runtime import run_components

            LOG.info("IPC-v5-Komponentenlabor; lokale H.264-/Opus-Kodierung, kein READY")
            return run_components(
                config,
                stop,
                args.duration,
                ipc_socket=args.ipc_socket or DEFAULT_SOCKET,
                lab_fault=args.lab_v5_fault,
                encoded_lab=args.lab_encoded_output,
                webrtc_lab=args.lab_runtime_webrtc,
            )
        if args.lab_recovery:
            from babycam.common.protocol import DEFAULT_SOCKET
            from babycam.media.recovery_runtime import run_recovery

            LOG.info("IPC-v4-Recovery-Labor; kein Opus, kein READY")
            return run_recovery(
                config,
                stop,
                args.duration,
                ipc_socket=args.ipc_socket or DEFAULT_SOCKET,
                fail_video_after=args.lab_fail_video_after,
                fail_audio_after=args.lab_fail_audio_after,
                diagnostics=args.lab_diagnostics,
                start_order=start_order,
                audio_buffer_ms=args.lab_audio_buffer_ms or 80,
            )
        if args.lab_ipc_v3:
            from babycam.common.protocol import DEFAULT_SOCKET
            from babycam.media.resilient_runtime import run_resilient

            LOG.info("IPC-v3-Labor: getrennte Freigaben; kein Opus, kein READY")
            return run_resilient(
                config,
                stop,
                args.duration,
                fail_video_after=args.lab_fail_video_after,
                ipc_socket=args.ipc_socket or DEFAULT_SOCKET,
            )
        if args.lab_resilience:
            from babycam.media.resilient_runtime import run_resilient

            LOG.info("R20-Labor: lokale Fehlerisolation, kein IPC, kein Opus, keine Übertragung")
            return run_resilient(
                config, stop, args.duration, fail_video_after=args.lab_fail_video_after
            )
        if args.lab_av:
            from babycam.common.protocol import DEFAULT_SOCKET

            LOG.info("AV-Labor: PCM und H.264 werden verworfen; kein Opus")
            return run_monitor(
                config, stop, args.duration, ipc_socket=args.ipc_socket or DEFAULT_SOCKET, av=True
            )
        if args.lab_ipc:
            from babycam.common.protocol import DEFAULT_SOCKET

            LOG.info("IPC-Labormedienprozess; H.264 wird verworfen")
            return run_monitor(
                config, stop, args.duration, ipc_socket=args.ipc_socket or DEFAULT_SOCKET
            )
        return run_monitor(config, stop, args.duration, event_encoding=args.lab_events)
    except Exception:
        LOG.exception("Medienprozess fehlgeschlagen")
        return 1
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


if __name__ == "__main__":
    raise SystemExit(main())
