"""D8b.2: eigenständige Audioquelle und VOX mit selektiver Recovery.

Lokale Quelle mit getrennten PCM-Verbrauchern; keine Netzwerkübertragung.
Start, Poll und Close des Supervisors gehören in denselben Steuerthread.
"""

import logging
from dataclasses import dataclass, replace
from threading import Event, Lock, Thread
from time import monotonic

import numpy as np

from babycam.media.analysis_timing import AnalysisTiming
from babycam.media.audio import AlsaCapture
from babycam.media.audio_health import AudioHealth
from babycam.media.component_health import ComponentGeneration, ComponentHealth
from babycam.media.event_trace import DetectorTrace, trace_enabled
from babycam.media.pcm_handoff import BLOCK_SAMPLES, PcmBlock, PcmHandoff
from babycam.media.recovery import CLEANUP_TIMEOUT, PathReport, RecoveryPath
from babycam.media.sound_detector import SoundDetector

LOG = logging.getLogger(__name__)


class _Worker:
    def __init__(self, token, startup_timeout):
        self.token = token
        self.health = ComponentHealth(token, startup_timeout=startup_timeout, max_gap=1.0)
        self._stop = Event()
        self.cleanup_safe = Event()
        self._thread = None
        self._attempted = False

    @property
    def finished(self):
        return self._attempted and (self._thread is None or not self._thread.is_alive())

    def _start_thread(self, name):
        self._thread = Thread(target=self._run, name=name, daemon=True)
        self._thread.start()

    def request_stop(self):
        self._stop.set()

    def close(self):
        self.request_stop()
        if self._thread is not None:
            self._thread.join(timeout=CLEANUP_TIMEOUT)
        if not self.finished or not self.cleanup_safe.is_set():
            raise RuntimeError("Komponenten-Cleanup nicht bestätigt")

    def snapshot(self):
        return self.health.snapshot()

    def fail(self, reason):
        self.health.fail(self.token, reason)


class _RecoveryHealth:
    """Adapter für den vorhandenen Recovery-Supervisor, keine IPC-Semantik."""

    def __init__(self, worker):
        self.worker = worker

    def snapshot(self):
        snapshot = self.worker.snapshot()
        return replace(snapshot, state="MONITORING") if snapshot.state == "HEALTHY" else snapshot

    def fail(self, reason):
        self.worker.fail(reason)


class AudioSourceWorker(_Worker):
    """Einziger Besitzer der ALSA-Quelle; kein Aufruf eines Detektors im Capture-Thread."""

    def __init__(
        self,
        config,
        generation,
        startup_timeout,
        *,
        source_factory=AlsaCapture,
        timed_capture=False,
        fragment_trace=None,
    ):
        super().__init__(ComponentGeneration(generation, 1), startup_timeout)
        self._fragment_trace = fragment_trace
        self._config = config
        self._factory = source_factory
        self._timed_capture = timed_capture
        self._consumer_lock = Lock()
        self._consumers = {}

    def attach(self, handoff, *, consumer="vox"):
        if consumer not in ("vox", "opus"):
            raise ValueError("Unbekannter PCM-Verbraucher")
        with self._consumer_lock:
            if (
                self._stop.is_set()
                or self.health.snapshot().state != "HEALTHY"
                or handoff.generation.source != self.token.source
                or handoff.closed
                or consumer in self._consumers
            ):
                return False
            self._consumers[consumer] = handoff
            return True

    def detach(self, handoff):
        with self._consumer_lock:
            for name, value in tuple(self._consumers.items()):
                if value is handoff:
                    del self._consumers[name]
            handoff.close()

    def _invalidate(self):
        with self._consumer_lock:
            for handoff in self._consumers.values():
                handoff.close()
            self._consumers.clear()

    def request_stop(self):
        super().request_stop()
        self._invalidate()

    def start(self):
        if self._attempted or self._stop.is_set():
            raise RuntimeError("Audioquelle nicht erneut startbar")
        self._attempted = True
        self._start_thread("babycam-audio-source")

    def _run(self):
        entered = False
        capture = None
        try:
            with self._factory(self._config.device, self._config.channel) as source:
                entered = True
                if self._fragment_trace is not None:
                    self._fragment_trace.mark("capture_open")
                capture = AudioHealth()
                sample_index = 0
                try:
                    while not self._stop.is_set():
                        timing = capture_ns = received_ns = None
                        if self._timed_capture:
                            samples, timing = source.read()
                            capture_ns = timing.estimated_start_ns
                            received_ns = timing.received_ns
                            if (
                                type(capture_ns) is not int
                                or type(received_ns) is not int
                                or not 0 < capture_ns <= received_ns < 2**63
                            ):
                                raise ValueError("Ungültige ALSA-Aufnahmezeit")
                        else:
                            samples = source.read()
                        if self._stop.is_set():
                            break
                        if samples.shape != (BLOCK_SAMPLES,) or samples.dtype != np.dtype("<i4"):
                            raise ValueError("Ungültiger PCM-Quellblock")
                        capture.observe(samples)
                        capture.check()
                        if not self.health.observe(self.token, capture.last, initialized=True):
                            break
                        with self._consumer_lock:
                            if self._consumers and not self._stop.is_set():
                                block = None
                                for name, consumer in self._consumers.items():
                                    if name == "opus" and hasattr(consumer, "offer_frame"):
                                        consumer.offer_frame(
                                            self.token.source, sample_index, timing
                                        )
                                        continue
                                    # Eigene unveränderliche Kopie für VOX und Referenz.
                                    if block is None:
                                        block = PcmBlock(
                                            self.token.source,
                                            sample_index,
                                            samples.tobytes(),
                                            capture_ns,
                                            received_ns,
                                        )
                                    consumer.offer(consumer.generation, block)
                                del block
                        sample_index += BLOCK_SAMPLES
                        del samples
                except Exception:
                    self.fail(capture.reason or "audio_source_error")
                    LOG.exception("Audioquelle fehlgeschlagen")
                finally:
                    self._invalidate()
            # Erst der erfolgreiche Kontextabschluss bestätigt die Hardwarefreigabe.
            self.cleanup_safe.set()
        except Exception:
            self.fail("audio_source_cleanup_error" if entered else "audio_source_open_error")
            LOG.exception("Audioquelle oder Cleanup fehlgeschlagen")
        finally:
            self._invalidate()


class VoxWorker(_Worker):
    """Unabhängiger VOX-Verbraucher; keine Hardwareöffnung und keine Ausgabe."""

    def __init__(self, config, source, generation, startup_timeout, *, detector_factory):
        super().__init__(ComponentGeneration(source.token.source, generation), startup_timeout)
        self._source = source
        self._config = config
        self._factory = detector_factory
        self.handoff = PcmHandoff(self.token, vox=True)
        self.timing = AnalysisTiming()
        self._result_lock = Lock()
        self._active = None
        self._last_event = None

    def _check_input(self):
        fault = self.handoff.fault
        if fault is not None:
            self.fail(fault)
        elif not self._stop.is_set() and (
            self.handoff.closed or self._source.snapshot().state != "HEALTHY"
        ):
            self.fail("pcm_source_unavailable")

    def snapshot(self):
        self._check_input()
        return super().snapshot()

    def event(self):
        with self._result_lock:
            if self._stop.is_set() or self.snapshot().state != "HEALTHY":
                return None, None
            return self._active, self._last_event

    def event_snapshot(self):
        with self._result_lock:
            snapshot = self.snapshot()
            if self._stop.is_set():
                self.fail("vox_stopped")
                snapshot = self.snapshot()
            if snapshot.state != "HEALTHY":
                return snapshot, None, None
            return snapshot, self._active, self._last_event

    def start(self):
        if self._attempted or self._stop.is_set():
            raise RuntimeError("VOX nicht erneut startbar")
        self._attempted = True
        try:
            self._start_thread("babycam-vox")
        except BaseException:
            self.handoff.close()
            self.cleanup_safe.set()
            raise

    def request_stop(self):
        super().request_stop()
        self._source.detach(self.handoff)

    def _run(self):
        try:
            self.timing.begin()
            detector = self._factory(absolute_dbfs=self._config.absolute_dbfs)
            trace = DetectorTrace("vox", detector, monotonic()) if trace_enabled() else None
            self.timing.initialized()
            # Erst der lauffähige Verbraucher registriert sich an der gesunden Quelle.
            if self._stop.is_set() or self.snapshot().state == "FAILED":
                return
            if not self._source.attach(self.handoff):
                if not self._stop.is_set():
                    self.fail("pcm_source_unavailable")
                return
            while not self._stop.is_set() and self.snapshot().state != "FAILED":
                block = self.handoff.take(self.token, timeout=0.05)
                if block is None:
                    continue
                received = block.received_ns
                self.timing.measure(received / 1e9 if received is not None else None)
                result = detector.update(np.frombuffer(block.data, dtype="<i4"))
                self.timing.finish(result.initialized)
                with self._result_lock:
                    # Auch ein bereits entnommener Block wird nach Widerruf nicht gültig.
                    if self._stop.is_set() or self.snapshot().state == "FAILED":
                        break
                    now = monotonic()
                    if not self.health.observe(self.token, now, initialized=result.initialized):
                        break
                    self._active = bool(result.active) if result.initialized else None
                    if self._active:
                        self._last_event = now
                if trace is not None:
                    trace.observe(result, now)
                del block
        except Exception:
            self.fail("vox_analysis_error")
            LOG.exception("VOX-Analyse fehlgeschlagen")
        finally:
            self._source.detach(self.handoff)
            self.timing.report(LOG, "vox", self.token, self.handoff.diagnostics())
            # Der Worker besitzt keine Hardware; Ende zusätzlich im Supervisor prüfen.
            self.cleanup_safe.set()


@dataclass(frozen=True)
class AudioComponentsReport:
    source: PathReport
    vox: PathReport | None
    vox_phase: str
    active: bool | None
    last_event: float | None


class AudioComponents:
    """Getrennte Recovery-Budgets; neue Quelle invalidiert die abhängige VOX-Instanz."""

    def __init__(
        self,
        config,
        *,
        startup_timeout=8.0,
        source_factory=AlsaCapture,
        timed_capture=False,
        detector_factory=SoundDetector,
        recovery_clock=monotonic,
        vox_enabled=True,
        fragment_trace=None,
    ):
        self._fragment_trace = fragment_trace
        self._vox_enabled = vox_enabled
        self._config = config
        self._startup_timeout = startup_timeout
        self._source_factory = source_factory
        self._timed_capture = timed_capture
        self._detector_factory = detector_factory
        self._clock = recovery_clock
        self._source = RecoveryPath("audio-source", self._make_source, clock=recovery_clock)
        self._vox = None
        self._vox_source = None
        self._retire_at = None
        self._vox_blocked = False
        self._started = False
        self._closed = False
        self._cleanup_complete = False

    def _make_source(self, generation):
        worker = AudioSourceWorker(
            self._config,
            generation,
            self._startup_timeout,
            source_factory=self._source_factory,
            timed_capture=self._timed_capture,
            fragment_trace=self._fragment_trace,
        )
        return worker, _RecoveryHealth(worker)

    def _start_vox(self):
        source = self._source.worker

        def factory(generation):
            worker = VoxWorker(
                self._config,
                source,
                generation,
                self._startup_timeout,
                detector_factory=self._detector_factory,
            )
            return worker, _RecoveryHealth(worker)

        self._vox_source = source.token.source
        self._vox = RecoveryPath("vox", factory, clock=self._clock)
        self._vox.start()

    def _retire_vox(self):
        if self._vox is None:
            return
        if self._retire_at is None:
            self._retire_at = self._clock()
            self._vox.request_stop()
        worker = self._vox.worker
        if self._vox.phase == "BLOCKED":
            self._vox_blocked = True
        if worker.finished and worker.cleanup_safe.is_set():
            self._vox = None
            self._vox_source = None
            self._retire_at = None
        elif worker.finished or self._clock() - self._retire_at >= CLEANUP_TIMEOUT:
            # Auch eine spätere Freigabemeldung hebt BLOCKED nicht auf.
            self._vox_blocked = True

    def start(self):
        if self._started or self._closed:
            raise RuntimeError("Audio-Komponenten nicht erneut startbar")
        self._started = True
        self._source.start()

    def poll(self):
        if not self._started or self._closed:
            raise RuntimeError("Audio-Komponenten nicht aktiv")
        source = self._source.poll()
        if not self._vox_enabled:
            # Kein Detektor, RecoveryPath oder zusätzlicher PCM-Verbraucher.
            return AudioComponentsReport(source, None, "DISABLED", None, None)
        source_healthy = source.snapshot.state == "MONITORING"
        if not source_healthy or self._vox_source != source.generation:
            self._retire_vox()
        if self._retire_at is not None:
            self._retire_vox()
        if source_healthy and self._vox is None and not self._vox_blocked:
            self._start_vox()
        vox = None
        active = last_event = None
        phase = "BLOCKED" if self._vox_blocked else "WAIT_SOURCE"
        if self._retire_at is not None and not self._vox_blocked:
            phase = "STOPPING"
        if self._vox is not None and self._retire_at is None and source_healthy:
            vox = self._vox.poll()
            phase = vox.recovery_phase
            if phase == "BLOCKED":
                self._vox_blocked = True
            if vox.snapshot.state == "MONITORING":
                active, last_event = self._vox.worker.event()
        return AudioComponentsReport(source, vox, phase, active, last_event)

    def request_stop(self):
        if self._started:
            self._source.request_stop()
            if self._vox is not None:
                self._vox.request_stop()

    def close(self):
        if self._closed:
            if not self._cleanup_complete:
                raise RuntimeError("Vorheriger Komponenten-Cleanup nicht bestätigt")
            return
        self._closed = True
        if not self._started:
            self._cleanup_complete = True
            return
        # Beide Stopps zuerst anfordern. Bei einem Fehler trotzdem beide Joins versuchen.
        self.request_stop()
        try:
            if self._vox is not None:
                self._vox.close()
        finally:
            self._source.close()
        self._cleanup_complete = True
