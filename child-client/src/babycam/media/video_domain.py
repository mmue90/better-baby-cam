"""Eigener Steuerthread für Kamera und H.264; kein Zugriff aus der Audio-Domäne."""

import logging
from dataclasses import asdict
from threading import Event, Lock, Thread
from time import monotonic

from babycam.media.analysis_worker import AnalysisWorker
from babycam.media.camera import Camera
from babycam.media.media_health import MediaHealth
from babycam.media.motion_detector import MotionDetector
from babycam.media.stream_controller import StreamController
from babycam.media.video_encoder import VideoEncoder

LOG = logging.getLogger(__name__)


class VideoDomain:
    def __init__(
        self,
        config,
        *,
        camera_factory=Camera,
        worker_factory=AnalysisWorker,
        controller_factory=StreamController,
        encoder_factory=VideoEncoder,
    ):
        self._config = config
        self.health = MediaHealth(
            startup_timeout=config.startup_timeout,
            camera_timeout=config.camera_timeout,
            analysis_timeout=config.motion.max_gap,
        )
        self._camera_factory = camera_factory
        self._worker_factory = worker_factory
        self._controller_factory = controller_factory
        self._encoder_factory = encoder_factory
        self._stop = Event()
        self.failed = Event()
        self.cleanup_safe = Event()
        self._gate_lock = Lock()
        self._expires = 0.0
        self._thread = None
        self._ipc_bridge = None

    def bind_ipc(self, bridge):
        if self._thread is not None or self._ipc_bridge is not None:
            raise RuntimeError("IPC-Gate muss vor Videostart gebunden werden")
        self._ipc_bridge = bridge

    def request(self, requested):
        # Kurze lokale Laborfreigabe; keine Netzwerkautorisierung.
        with self._gate_lock:
            self._expires = monotonic() + 0.5 if requested and not self._stop.is_set() else 0.0

    def _permitted(self):
        with self._gate_lock:
            return not self._stop.is_set() and monotonic() < self._expires

    @property
    def finished(self):
        return self._thread is not None and not self._thread.is_alive()

    def _run(self):
        camera = None
        entered = False
        controller = None
        try:
            camera = self._camera_factory()
            with camera:
                entered = True
                if not self._stop.is_set() and self.health.snapshot().state != "FAILED":
                    detector = MotionDetector(**asdict(self._config.motion))
                    worker = self._worker_factory(camera, detector, self.health)
                    controller = self._controller_factory(
                        self._encoder_factory(camera), self.health
                    )
                    try:
                        try:
                            worker.start()
                            last_epoch = None
                            while not self._stop.is_set():
                                snapshot = self.health.snapshot()
                                if snapshot.state == "FAILED":
                                    break
                                if self._ipc_bridge is None:
                                    controller.reconcile(
                                        snapshot.state == "MONITORING" and self._permitted()
                                    )
                                else:
                                    epoch, requested, _, _ = self._ipc_bridge.desired()
                                    if epoch != last_epoch:
                                        controller.reconcile(False)
                                        if self.health.snapshot().encoder_state == "OFF":
                                            self._ipc_bridge.ack_video_off(epoch)
                                            last_epoch = epoch
                                    else:
                                        controller.reconcile(
                                            snapshot.state == "MONITORING" and requested
                                        )
                                self._stop.wait(0.05)
                        except Exception:
                            self.health.fail("video_worker_error")
                            self.failed.set()
                            LOG.exception("Video-Domäne fehlgeschlagen")
                    finally:
                        try:
                            controller.close()
                        finally:
                            worker.close()
            if controller is None or controller.cleanup_safe:
                self.cleanup_safe.set()
        except Exception:
            self.health.fail("video_worker_error")
            self.failed.set()
            # Ein nachweislich freigegebenes Gerät darf nach Startfehler neu öffnen.
            if not entered and getattr(camera, "cleanup_safe", False):
                self.cleanup_safe.set()
            LOG.exception("Video-Domäne oder Cleanup fehlgeschlagen")
        finally:
            if not self._stop.is_set():
                self.health.fail("video_worker_ended")

    def start(self):
        if self._thread is not None:
            raise RuntimeError("Video-Domäne nicht erneut startbar")
        self._thread = Thread(target=self._run, name="babycam-video", daemon=True)
        self._thread.start()

    def request_stop(self):
        self._stop.set()
        self.request(False)

    def close(self):
        self.request_stop()
        if self._thread is not None:
            self._thread.join(timeout=6)
            if self._thread.is_alive():
                self.health.fail("video_shutdown_timeout")
                raise RuntimeError("Video-Domäne konnte nicht beendet werden")
