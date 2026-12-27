"""D8b.3: getrennte Kamera-, Motion- und H.264-Lebenszyklen.

Lokaler Laborbaustein ohne IPC, Netzwerk oder Aufzeichnung.
Im Bereitschaftsprofil startet der Encoder im eigenen Ausgabethread.
"""

import logging
from dataclasses import asdict, dataclass, replace
from queue import Empty, Full, Queue
from threading import Event, Lock, Thread, get_ident
from time import monotonic, monotonic_ns

from babycam.media.analysis_timing import AnalysisTiming
from babycam.media.camera import Camera, copy_luma
from babycam.media.component_health import ComponentGeneration, ComponentHealth
from babycam.media.event_trace import DetectorTrace, trace_enabled
from babycam.media.motion_detector import MotionDetector
from babycam.media.recovery import (
    BACKOFF,
    CLEANUP_TIMEOUT,
    STABLE_SECONDS,
    PathReport,
    RecoveryPath,
)
from babycam.media.video_encoder import VideoEncoder

LOG = logging.getLogger(__name__)


class _RecoveryHealth:
    def __init__(self, worker):
        self.worker = worker

    def snapshot(self):
        value = self.worker.health.snapshot()
        return replace(value, state="MONITORING") if value.state == "HEALTHY" else value

    def fail(self, reason):
        self.worker.health.fail(self.worker.token, reason)


class MotionWorker:
    def __init__(self, source, generation, config, detector_factory):
        self.token = ComponentGeneration(source.token.source, generation)
        self.health = ComponentHealth(
            self.token, startup_timeout=config.startup_timeout, max_gap=config.motion.max_gap
        )
        self._source = source
        self._config = config
        self._factory = detector_factory
        self._queue = Queue(maxsize=2)
        self.timing = AnalysisTiming()
        self._stop = Event()
        self.cleanup_safe = Event()
        self._thread = None
        self._attempted = False
        self._result_lock = Lock()
        self._active = self._last_event = None

    @property
    def finished(self):
        return self._attempted and (self._thread is None or not self._thread.is_alive())

    def offer(self, received, pixels):
        # Aufruf nur aus dem Kamera-Callback; kein Warten auf freien Platz.
        if self._stop.is_set():
            return
        try:
            self._queue.put_nowait((received, pixels))
        except Full:
            self.health.fail(self.token, "motion_queue_overflow")
            self._stop.set()

    def start(self):
        if self._attempted:
            raise RuntimeError("Motion nicht erneut startbar")
        self._attempted = True
        self._source.attach_motion(self)
        try:
            self._thread = Thread(target=self._run, name="babycam-motion-d8", daemon=True)
            self._thread.start()
        except BaseException:
            self.request_stop()
            raise

    def request_stop(self):
        self._stop.set()
        self._source.detach_motion(self)

    def close(self):
        self.request_stop()
        if self._thread is not None:
            self._thread.join(timeout=CLEANUP_TIMEOUT)
        if not self.finished or not self.cleanup_safe.is_set():
            raise RuntimeError("Motion-Cleanup nicht bestätigt")
        while True:
            try:
                self._queue.get_nowait()
            except Empty:
                break

    def event(self):
        with self._result_lock:
            if (
                self._stop.is_set()
                or self.health.snapshot().state != "HEALTHY"
                or self._source.health.snapshot().state != "HEALTHY"
            ):
                return None, None
            return self._active, self._last_event

    def event_snapshot(self):
        with self._result_lock:
            snapshot = self.health.snapshot()
            if self._stop.is_set() or self._source.health.snapshot().state != "HEALTHY":
                self.health.fail(self.token, "motion_source_unavailable")
                snapshot = self.health.snapshot()
            if snapshot.state != "HEALTHY":
                return snapshot, None, None
            return snapshot, self._active, self._last_event

    def _run(self):
        try:
            self.timing.begin()
            detector = self._factory(**asdict(self._config.motion))
            trace = DetectorTrace("motion", detector, monotonic()) if trace_enabled() else None
            self.timing.initialized()
            while not self._stop.is_set():
                try:
                    received, pixels = self._queue.get(timeout=0.05)
                except Empty:
                    continue
                depth = min(self._queue.maxsize, self._queue.qsize() + 1)
                self.timing.measure(received, depth)
                result = detector.update(pixels, received)
                self.timing.finish(result.initialized)
                with self._result_lock:
                    if self._stop.is_set():
                        break
                    now = monotonic()
                    if now - received > self._config.motion.max_gap:
                        self.health.fail(self.token, "motion_latency")
                        break
                    if not self.health.observe(self.token, now, initialized=result.initialized):
                        break
                    self._active = bool(result.active) if result.initialized else None
                    if self._active:
                        self._last_event = now
                if trace is not None:
                    trace.observe(result, now)
                del pixels
        except Exception:
            self.health.fail(self.token, "motion_analysis_error")
            LOG.exception("Motion-Analyse fehlgeschlagen")
        finally:
            self.request_stop()
            while True:
                try:
                    self._queue.get_nowait()
                except Empty:
                    break
            self.cleanup_safe.set()
            self.timing.report(LOG, "motion", self.token)


class EncoderSession:
    """Ein H.264-Zyklus; Start und Ausgabe werden vor dem Stopp synchronisiert."""

    def __init__(
        self, camera, token, factory, *, permitted=lambda: True, on_frame=None, on_retire=None
    ):
        self.token = token
        self.health = ComponentHealth(token, startup_timeout=1.0, max_gap=1.0)
        self._encoder = factory(camera)
        self._permitted = permitted
        self._on_frame = on_frame
        self._on_retire = on_retire
        self._stop = Event()
        self._thread = None
        self._attempted = False
        self._stop_attempted = False
        self.native_ready = Event()
        self.cleanup_safe = False

    def start(self, *, background=False):
        if not self._permitted():
            return
        if not background:
            self._start_native()
        self._thread = Thread(
            target=self._start_and_run if background else self._run,
            name="babycam-h264-d8",
            daemon=True,
        )
        self._thread.start()

    def _start_and_run(self):
        try:
            if self._stop.is_set() or not self._permitted():
                return
            self._start_native()
        except Exception:
            self.health.fail(self.token, "encoder_start_error")
            LOG.exception("H.264-Start fehlgeschlagen")
            if self._on_retire is not None:
                self._on_retire()
            return
        self._run()

    def _start_native(self):
        self._attempted = True
        started = monotonic_ns()
        try:
            self._encoder.start()
            self.native_ready.set()
        finally:
            LOG.info(
                "h264_native_start generation=%s mono_ns=%d elapsed_ms=%.3f",
                self.token,
                started,
                (monotonic_ns() - started) / 1e6,
            )

    def _run(self):
        previous = None
        sequence = 0
        try:
            while not self._stop.is_set() and self._permitted():
                try:
                    frame = self._encoder.read(timeout=0.05)
                except Empty:
                    continue
                if self._stop.is_set() or not self._permitted():
                    break
                pts = frame.timestamp_us
                if type(pts) is not int or pts < 0 or not frame.data:
                    self.health.fail(self.token, "encoder_frame_invalid")
                    break
                if previous is None and not frame.keyframe:
                    self.health.fail(self.token, "encoder_first_keyframe")
                    break
                if previous is not None and not 0 < pts - previous <= 120_000:
                    LOG.warning(
                        "h264_pts_gap generation=%s previous_us=%d current_us=%d delta_us=%d",
                        self.token,
                        previous,
                        pts,
                        pts - previous,
                    )
                    self.health.fail(self.token, "encoder_pts_gap")
                    break
                previous = pts
                if not self.health.observe(self.token, monotonic(), initialized=True):
                    break
                if self._on_frame is not None and not self._stop.is_set() and self._permitted():
                    self._on_frame(frame, sequence)
                sequence += 1
                del frame
        except Exception:
            if not self._stop.is_set():
                self.health.fail(self.token, "encoder_output_error")
                LOG.exception("Encoder-Ausgabe fehlgeschlagen")
        finally:
            if self._on_retire is not None:
                self._on_retire()

    def snapshot(self):
        if self._encoder.failed.is_set():
            self.health.fail(self.token, "encoder_output_error")
        return self.health.snapshot()

    def detach_for_cleanup(self):
        detach = getattr(self._encoder, "detach", None)
        if not self._attempted or self._stop_attempted or not callable(detach):
            return False
        self._stop.set()
        if self._thread is not None and self._thread.ident is not None:
            self._thread.join(timeout=1)
            if self._thread.is_alive():
                return False
        return detach()

    def close(self):
        if self._stop_attempted:
            if not self.cleanup_safe:
                raise RuntimeError("Encoder-Cleanup nicht bestätigt")
            return
        self._stop_attempted = True
        self._stop.set()
        if self._on_retire is not None:
            self._on_retire()
        if self._thread is not None and self._thread.ident is not None:
            self._thread.join(timeout=1)
            if self._thread.is_alive():
                raise RuntimeError("Encoder-Verbraucher blockiert")
        if self._attempted:
            started = monotonic()
            try:
                self._encoder.stop()
            finally:
                LOG.info(
                    "h264_native_stop generation=%s elapsed_ms=%.3f",
                    self.token,
                    (monotonic() - started) * 1000,
                )
        self.cleanup_safe = True


@dataclass(frozen=True)
class EncoderReport:
    generation: ComponentGeneration | None
    state: str
    reason: str | None
    frames: int
    retry_count: int
    retry_in: float | None


class EncoderSlot:
    """Bewusstes OFF getrennt von Fehler und Recovery; Budget je Quellgeneration."""

    def __init__(self, source, factory, clock):
        self._source = source
        self._factory = factory
        self._clock = clock
        self._session = None
        self._generation = 0
        self._phase = "OFF"
        self._reason = None
        self._frames = 0
        self.last_snapshot = None
        self._retries = 0
        self._retry_at = None
        self._healthy_since = None
        self.cleanup_safe = True

    def _stop_session(self):
        if self._session is None:
            return True
        try:
            self._session.close()
        except Exception:
            self.cleanup_safe = False
            self._phase = "BLOCKED"
            self._reason = "encoder_cleanup_unverified"
            self._source.health.fail(self._source.token, self._reason)
            LOG.exception("Encoder-Cleanup nicht bestätigt")
            return False
        self.last_snapshot = self._session.health.snapshot()
        self._frames = self.last_snapshot.count
        self._session = None
        self.cleanup_safe = True
        self._healthy_since = None
        return True

    def _fail(self, reason):
        self._reason = reason
        if not self._stop_session():
            return
        if self._retries >= len(BACKOFF):
            self._phase = "EXHAUSTED"
            self._retry_at = None
        else:
            self._phase = "BACKOFF"
            self._retry_at = self._clock() + BACKOFF[self._retries]

    def _start(self):
        self._generation += 1
        self._launch()

    def _launch(self, *, permitted=lambda: True, on_frame=None, on_retire=None, background=False):
        self._frames = 0
        self.last_snapshot = None
        token = ComponentGeneration(self._source.token.source, self._generation)
        self.cleanup_safe = False
        try:
            self._session = EncoderSession(
                self._source.camera,
                token,
                self._factory,
                permitted=permitted,
                on_frame=on_frame,
                on_retire=on_retire,
            )
            self._session.start(background=background)
        except Exception:
            # Auch ein teilweise fehlgeschlagener nativer Start muss bereinigt werden.
            LOG.exception("Encoderstart fehlgeschlagen")
            if self._session is None:
                # Eine Factory-Ausnahme ohne Instanz liefert keinen Freigabenachweis.
                self._phase = "BLOCKED"
                self._reason = "encoder_factory_unverified"
                self._source.health.fail(self._source.token, self._reason)
            else:
                self._fail("encoder_start_error")
            return
        self._phase = "STARTING"
        self._reason = None
        self._retry_at = None

    def poll(self, permitted):
        if self._phase in ("BLOCKED", "EXHAUSTED"):
            return self.report()
        if self._session is not None:
            snapshot = self._session.snapshot()
            self.last_snapshot = snapshot
            self._frames = snapshot.count
            if snapshot.state == "FAILED":
                self._fail(snapshot.reason)
                return self.report()
            if not permitted:
                if self._stop_session():
                    self._phase = "OFF"
                return self.report()
            if snapshot.state == "HEALTHY":
                self._phase = "ACTIVE"
                now = self._clock()
                if self._healthy_since is None:
                    self._healthy_since = now
                if now - self._healthy_since >= STABLE_SECONDS:
                    self._retries = 0
            return self.report()
        if not permitted:
            # Backoff/Budget bleiben auch bei widerrufener Freigabe erhalten.
            return self.report()
        if self._phase == "BACKOFF":
            if self._clock() < self._retry_at:
                return self.report()
            self._retries += 1
        self._start()
        return self.report()

    def report(self):
        return EncoderReport(
            ComponentGeneration(self._source.token.source, self._generation)
            if self._generation
            else None,
            self._phase,
            self._reason,
            self._frames,
            self._retries,
            max(0.0, self._retry_at - self._clock()) if self._phase == "BACKOFF" else None,
        )

    def close(self):
        if not self._stop_session() or not self.cleanup_safe:
            raise RuntimeError("Encoder-Cleanup nicht bestätigt")
        if self._phase not in ("BLOCKED", "EXHAUSTED"):
            self._phase = "OFF"
        self._retry_at = None


class CameraGeneration:
    """Eine Kamera besitzt dauerhaft den Callback, unabhängig von Motion."""

    def __init__(
        self,
        config,
        generation,
        camera_factory,
        detector_factory,
        encoder_factory,
        clock,
        slot_factory=EncoderSlot,
        *,
        motion_enabled=True,
    ):
        self.motion_enabled = motion_enabled
        self.token = ComponentGeneration(generation, 1)
        self.health = ComponentHealth(
            self.token, startup_timeout=config.startup_timeout, max_gap=config.camera_timeout
        )
        self._config = config
        self._camera_factory = camera_factory
        self._detector_factory = detector_factory
        self._clock = clock
        self.camera = None
        self._callback_lock = Lock()
        self._callback = self._on_frame
        self._accepting = False
        self._callback_installed = False
        self._last_frame_ns = None
        self._last_sensor = self._next_sensor = None
        self._motion_worker = None
        self.motion = None
        self.encoder = slot_factory(self, encoder_factory, clock)
        self.finished = False
        self.cleanup_safe = Event()
        self._attempted = False

    def attach_motion(self, worker):
        with self._callback_lock:
            if (
                not self._accepting
                or worker.token.source != self.token.source
                or self._motion_worker is not None
            ):
                raise RuntimeError("Motion-Übergabe nicht verfügbar")
            self._motion_worker = worker
            self._next_sensor = None

    def detach_motion(self, worker):
        with self._callback_lock:
            if self._motion_worker is worker:
                self._motion_worker = None

    def _on_frame(self, request):
        with self._callback_lock:
            if not self._accepting:
                return
            try:
                self._last_frame_ns = monotonic_ns()
                sensor = int(request.get_metadata()["SensorTimestamp"])
                if sensor < 0 or (
                    self._last_sensor is not None
                    and not 0 < sensor - self._last_sensor <= self._config.camera_timeout * 1e9
                ):
                    self.health.fail(self.token, "camera_sensor_gap")
                    return
                self._last_sensor = sensor
                received = monotonic()
                if not self.health.observe(self.token, received, initialized=True):
                    return
                worker = self._motion_worker
                if worker is None:
                    return
                if self._next_sensor is None:
                    self._next_sensor = sensor
                if sensor < self._next_sensor:
                    return
                period = 100_000_000
                self._next_sensor += ((sensor - self._next_sensor) // period + 1) * period
                pixels = copy_luma(request)
                worker.offer(received, pixels)
            except Exception:
                # Native Callback-/Pufferfehler konservativ der Kamera zuordnen.
                self.health.fail(self.token, "camera_callback_error")
                LOG.exception("Kamera-Callback fehlgeschlagen")

    def start(self):
        if self._attempted:
            raise RuntimeError("Kamerageneration nicht erneut startbar")
        self._attempted = True
        try:
            self.camera = self._camera_factory()
            self.camera.start()
        except Exception:
            self.health.fail(self.token, "camera_open_error")
            self.finished = True
            if getattr(self.camera, "cleanup_safe", False):
                self.cleanup_safe.set()
            LOG.exception("Kamerastart fehlgeschlagen")
            return
        try:
            if self.camera.device.post_callback is not None:
                raise RuntimeError("Kamera-Callback bereits belegt")
            with self._callback_lock:
                self._accepting = True
            self.camera.device.post_callback = self._callback
            self._callback_installed = True
        except Exception:
            self.health.fail(self.token, "camera_callback_install_error")
            LOG.exception("Callback-Installation fehlgeschlagen")
            self.request_stop()

    def poll_children(self, permitted):
        if self.motion_enabled and self.motion is None:

            def factory(generation):
                worker = MotionWorker(self, generation, self._config, self._detector_factory)
                return worker, _RecoveryHealth(worker)

            self.motion = RecoveryPath("motion", factory, clock=self._clock)
            self.motion.start()
        motion = self.motion.poll() if self.motion is not None else None
        self.encoder.poll(permitted and self.health.snapshot().state == "HEALTHY")
        return motion

    def request_stop(self):
        if self.finished:
            return
        with self._callback_lock:
            self._accepting = False
            self._motion_worker = None
        status = self.health.snapshot()
        if status.state == "FAILED":
            LOG.warning(
                "i4612 source=camera mono_ns=%d last_frame_ns=%s reason=%s generation=%s",
                monotonic_ns(),
                self._last_frame_ns,
                status.reason,
                self.token,
            )
        safe = True
        # Erst Verbraucher stoppen, dann native Kamera schließen.
        if self.motion is not None:
            self.motion.request_stop()
        try:
            self.encoder.close()
        except Exception:
            safe = False
        try:
            if self.motion is not None:
                self.motion.close()
        except Exception:
            safe = False
            LOG.exception("Motion-Cleanup beim Quellenstopp fehlgeschlagen")
        try:
            if self._callback_installed:
                if self.camera.device.post_callback is not self._callback:
                    raise RuntimeError("Callback-Eigentum nicht bestätigt")
                self.camera.device.post_callback = None
                self._callback_installed = False
            if safe and self.camera is not None:
                self.camera.close()
                if not self.camera.cleanup_safe:
                    raise RuntimeError("Kamera-Cleanup nicht bestätigt")
        except Exception:
            safe = False
            LOG.exception("Kamera-Cleanup fehlgeschlagen")
        self.finished = True
        if safe:
            self.cleanup_safe.set()
        else:
            self.health.fail(self.token, "camera_cleanup_unverified")

    def close(self):
        self.request_stop()
        if not self.cleanup_safe.is_set():
            raise RuntimeError("Kamera-Cleanup nicht bestätigt")


@dataclass(frozen=True)
class VideoComponentsReport:
    source: PathReport
    motion: PathReport | None
    encoder: EncoderReport
    active: bool | None
    last_event: float | None


class VideoComponents:
    """Steuerthreadgebundener Labor-Supervisor, lokale kurzlebige Testfreigabe."""

    def __init__(
        self,
        config,
        *,
        camera_factory=Camera,
        detector_factory=MotionDetector,
        encoder_factory=VideoEncoder,
        recovery_clock=monotonic,
        slot_factory=EncoderSlot,
        motion_enabled=True,
    ):
        self._owner = get_ident()
        self._clock = recovery_clock
        self._grant = None
        self._started = False
        self._closed = False
        self._cleanup_complete = False

        def factory(generation):
            worker = CameraGeneration(
                config,
                generation,
                camera_factory,
                detector_factory,
                encoder_factory,
                self._clock,
                slot_factory,
                motion_enabled=motion_enabled,
            )
            return worker, _RecoveryHealth(worker)

        self._source = RecoveryPath("camera", factory, clock=self._clock)

    def _check_owner(self):
        if get_ident() != self._owner:
            raise RuntimeError("Kameraoperation außerhalb des Steuerthreads")

    def start(self):
        self._check_owner()
        if self._started or self._closed:
            raise RuntimeError("Video-Komponenten nicht erneut startbar")
        self._started = True
        self._source.start()

    def request_encoder(self, source_generation, requested):
        self._check_owner()
        if type(requested) is not bool:
            raise ValueError("Explizite boolesche Laborfreigabe erforderlich")
        if not requested:
            self._grant = None
            return True
        if (
            not self._started
            or self._closed
            or source_generation != self._source.generation
            or self._source.health.snapshot().state != "MONITORING"
        ):
            return False
        self._grant = (source_generation, monotonic() + 0.5)
        return True

    def poll(self):
        self._check_owner()
        if not self._started or self._closed:
            raise RuntimeError("Video-Komponenten nicht aktiv")
        source = self._source.poll()
        worker = self._source.worker
        motion = None
        active = last_event = None
        if source.snapshot.state == "MONITORING":
            permitted = (
                self._grant is not None
                and self._grant[0] == source.generation
                and monotonic() < self._grant[1]
            )
            motion = worker.poll_children(permitted)
            if worker.health.snapshot().state != "HEALTHY":
                self._grant = None
                source = self._source.poll()
                worker = self._source.worker
                motion = None
            else:
                # Native Start-/Stoppoperationen können den ersten Snapshot altern lassen.
                # Erneut echte Worker-Zähler lesen, niemals Fortschritt vortäuschen.
                source = replace(source, snapshot=self._source.health.snapshot())
                if motion is not None and motion.snapshot.state == "MONITORING":
                    active, last_event = worker.motion.worker.event()
        else:
            self._grant = None
        return VideoComponentsReport(source, motion, worker.encoder.report(), active, last_event)

    def close(self):
        self._check_owner()
        if self._closed:
            if not self._cleanup_complete:
                raise RuntimeError("Vorheriger Kamera-Cleanup nicht bestätigt")
            return
        self._closed = True
        self._grant = None
        if self._started:
            self._source.close()
        self._cleanup_complete = True
