"""Eigenständiger Opus-Worker mit einmaligen IPC-v5-Freigaben."""

import json
import logging
from threading import Event, Thread
from time import monotonic, monotonic_ns

from babycam.media.component_health import ComponentGeneration, ComponentHealth
from babycam.media.encoded_handoff import MAX_AGE_NS
from babycam.media.gst_opus import FRAME_NS, GstOpusPipeline, OpusPipelineError
from babycam.media.pcm_handoff import PcmHandoff
from babycam.media.recovery import BACKOFF, CLEANUP_TIMEOUT, STABLE_SECONDS

LOG = logging.getLogger(__name__)


class OpusWorker:
    def __init__(self, source, token, factory, permitted, *, output=None, epoch=None):
        self.source = source
        self.token = token
        audio = getattr(output, "native_audio", None)
        self.handoff = PcmHandoff(token) if audio is None else audio.handoff(token)
        self.health = ComponentHealth(token, startup_timeout=1.0, max_gap=1.0)
        self.factory = factory
        self.permitted = permitted
        self.output = output
        self.epoch = epoch
        self.generation = (token.source, token.component)
        if output is not None and (type(epoch) is not int or epoch < 1):
            raise ValueError("IPC-Epoch für kodierte Ausgabe erforderlich")
        self.stop = Event()
        self.cleanup_safe = Event()
        self.thread = Thread(target=self._run, name="babycam-opus", daemon=True)

    def start(self):
        self.thread.start()

    @property
    def finished(self):
        return not self.thread.is_alive()

    def _retire_output(self):
        if self.output is not None:
            self.output.retire("audio", self.epoch, self.generation)

    def request_stop(self):
        self.stop.set()
        self._retire_output()
        self.source.detach(self.handoff)

    def allowed(self):
        return (
            not self.stop.is_set()
            and self.permitted()
            and self.source.snapshot().state == "HEALTHY"
        )

    def _run(self):
        pipeline = None
        previous = None
        sequence = 0
        first_capture_ns = first_pcm_origin = last_pcm_received = None
        stage = "authorization"
        reason = None
        details = {}
        last_packet_at = None
        last_push_at = None
        metrics = {
            "push_calls": 0,
            "pull_calls": 0,
            "push_ok": 0,
            "packets_received": 0,
            "accepted_packets": 0,
            "push_max_ms": None,
            "pull_max_ms": None,
            "push_gap_max_ms": None,
            "packet_gap_max_ms": None,
            "packet_pts_gap_max_ns": None,
        }

        def maximum(key, value):
            metrics[key] = max(metrics[key] or 0, value)

        try:
            if not self.allowed():
                return
            stage = "factory"
            pipeline = self.factory()
            stage = "start"
            started = monotonic()
            trace = getattr(self.output, "fragment_trace", None)
            if trace is not None:
                trace.mark("opus_start")
            try:
                pipeline.start()
                if trace is not None:
                    trace.mark("opus_ready")
            finally:
                LOG.info(
                    "opus_native_start generation=%s elapsed_ms=%.3f",
                    self.token,
                    (monotonic() - started) * 1000,
                )
            if not self.allowed():
                return
            native_feed = getattr(pipeline, "start_feed", None)
            if native_feed is not None and hasattr(self.handoff, "queue"):
                native_feed(self.handoff)
            else:
                native_feed = None
            stage = "attach"
            if not self.source.attach(self.handoff, consumer="opus"):
                if self.allowed():
                    reason = "opus_attach_error"
                    self.health.fail(self.token, reason)
                return
            while self.allowed():
                stage = "pcm"
                if self.handoff.fault:
                    reason = self.handoff.fault
                    self.health.fail(self.token, reason)
                    break
                if self.handoff.closed or self.health.snapshot().state == "FAILED":
                    break
                block = None if native_feed else self.handoff.take(self.token, timeout=0.01)
                if not self.allowed():
                    break
                if block is not None:
                    stage = "push"
                    now = monotonic()
                    if last_push_at is not None:
                        maximum("push_gap_max_ms", (now - last_push_at) * 1000)
                    last_push_at = now
                    metrics["push_calls"] += 1
                    try:
                        pipeline.push(block)
                        metrics["push_ok"] += 1
                        if first_pcm_origin is None:
                            first_pcm_origin = block.pts_ns
                            first_capture_ns = block.capture_ns
                        last_pcm_received = block.received_ns
                    finally:
                        maximum("push_max_ms", (monotonic() - now) * 1000)
                # Auch verzögerte Pakete abholen; kein 1:1-Verhältnis beim Preroll voraussetzen.
                for attempt in range(4):
                    if not self.allowed():
                        break
                    stage = "pull"
                    now = monotonic()
                    metrics["pull_calls"] += 1
                    try:
                        encoded = None
                        if self.output is None:
                            packet = pipeline.pull()
                        else:
                            if native_feed:
                                encoded = pipeline.pull_encoded(0 if attempt else 10_000_000)
                                first_pcm_origin, first_capture_ns, last_pcm_received = (
                                    pipeline.stats[:3]
                                )
                                pushes, _, duration, gap = pipeline.stats[3:]
                                metrics.update(
                                    native_feed=True,
                                    push_ok=pushes,
                                    push_calls=pushes,
                                    push_max_ms=duration / 1000,
                                    push_gap_max_ms=gap / 1000,
                                )
                            else:
                                encoded = pipeline.pull_encoded()
                            packet = None if encoded is None else encoded.info
                    finally:
                        maximum("pull_max_ms", (monotonic() - now) * 1000)
                    if packet is None:
                        break
                    metrics["packets_received"] += 1
                    if not self.allowed():
                        break
                    if self.handoff.fault:
                        reason = self.handoff.fault
                        self.health.fail(self.token, reason)
                        break
                    if (
                        not 0 <= packet.pts < 2**63
                        or not 0 < packet.duration <= FRAME_NS
                        or packet.size <= 0
                        or (previous is not None and not 0 < packet.pts - previous <= 2 * FRAME_NS)
                    ):
                        reason = "opus_packet_invalid"
                        details = {
                            "previous_pts_ns": previous,
                            "packet_pts_ns": packet.pts,
                            "packet_duration_ns": packet.duration,
                            "packet_size": packet.size,
                        }
                        self.health.fail(self.token, reason)
                        break
                    now = monotonic()
                    if not self.health.observe(self.token, now, initialized=True):
                        break
                    if previous is not None:
                        maximum("packet_pts_gap_max_ns", packet.pts - previous)
                    if last_packet_at is not None:
                        maximum("packet_gap_max_ms", (now - last_packet_at) * 1000)
                    previous = packet.pts
                    last_packet_at = now
                    metrics["accepted_packets"] += 1
                    if encoded is not None:
                        # D10c: erster realer PCM-Ringzeitpunkt + 960 Samples/Paket.
                        # Der PCM-Ursprung kann bei laufender VOX-Aufnahme ungleich 0 sein.
                        observed_ns = monotonic_ns()
                        session = self.output.producer_session("audio", self.epoch, self.generation)
                        if session is not None and self.allowed():
                            if (
                                first_capture_ns is None
                                or first_pcm_origin is None
                                or encoded.pcm_origin_ns != first_pcm_origin
                                or last_pcm_received is None
                                or not 0 <= observed_ns - last_pcm_received <= MAX_AGE_NS
                            ):
                                self.output.fail(
                                    session,
                                    "audio",
                                    self.epoch,
                                    self.generation,
                                    "runtime_audio_pcm_clock",
                                )
                            else:
                                self.output.publish_audio(
                                    session,
                                    self.epoch,
                                    self.generation,
                                    encoded,
                                    sequence,
                                    first_capture_ns,
                                    observed_ns,
                                )
                    sequence += 1
        except Exception as exc:
            reason = exc.code if isinstance(exc, OpusPipelineError) else "opus_pipeline_error"
            details = exc.details if isinstance(exc, OpusPipelineError) else {}
            self.health.fail(self.token, reason)
            LOG.warning(
                "opus_fault generation=%s code=%s stage=%s exception=%s",
                self.token,
                reason,
                stage,
                type(exc).__name__,
            )
        finally:
            self._retire_output()
            self.source.detach(self.handoff)
            # Einmal je Zyklus, vor potenziell blockierendem NULL-Cleanup.
            # Nur skalare Metadaten; keine PCM-/Opus-Nutzdaten oder Fehlertexte.
            try:
                diagnostics = self.handoff.diagnostics()
                if isinstance(pipeline, GstOpusPipeline):
                    diagnostics.update(pipeline.diagnostics())
                diagnostics.update(metrics)
                diagnostics.update(
                    reason=reason,
                    stage=stage,
                    details=details,
                    last_packet_age_ms=(
                        None if last_packet_at is None else (monotonic() - last_packet_at) * 1000
                    ),
                )
                LOG.info(
                    "opus_diagnostics generation=%s data=%s",
                    self.token,
                    json.dumps(diagnostics, separators=(",", ":"), allow_nan=False),
                )
            except Exception:
                # Die Diagnose darf die nachfolgende Freigabe nicht verhindern.
                LOG.warning("opus_diagnostics_failed generation=%s", self.token)
            try:
                if pipeline is not None:
                    started = monotonic()
                    try:
                        pipeline.close()
                    finally:
                        LOG.info(
                            "opus_native_stop generation=%s elapsed_ms=%.3f",
                            self.token,
                            (monotonic() - started) * 1000,
                        )
                self.cleanup_safe.set()
            except Exception as exc:
                self.health.fail(self.token, "opus_cleanup_unverified")
                LOG.error(
                    "Opus-Cleanup nicht bestätigt generation=%s code=%s exception=%s",
                    self.token,
                    exc.code if isinstance(exc, OpusPipelineError) else "opus_cleanup_unverified",
                    type(exc).__name__,
                )


class OpusSlot:
    """Steuerthread: kein Warten auf GStreamer während Poll; BLOCKED bleibt verriegelt."""

    def __init__(self, bridge, factory, clock=monotonic, *, output=None):
        self.bridge = bridge
        self.factory = factory
        self.output = output
        self.clock = clock
        self.source = None
        self.generation = 0
        self.state = "UNAVAILABLE"
        self.reason = "wait_source"
        self.worker = None
        self.snapshot = None
        self.epoch = None
        self.retiring = None
        self.retries = 0
        self.retry_at = None
        self.retry_reserved = False
        self.healthy_since = None
        self.failure_seen = False

    @property
    def token(self):
        return self.source.token.source, self.generation

    def _reserve(self, *, retry=False):
        self.generation += 1
        self.state = "OFF"
        self.reason = None
        self.snapshot = None
        self.epoch = None
        self.retry_reserved = retry
        self.retry_at = self.healthy_since = None

    def _permitted(self, epoch, token):
        current, granted, _ = self.bridge.authorization("audio")
        return current == epoch and granted == token

    def _retire(self):
        if self.retiring is None:
            self.retiring = self.clock()
            self.worker.request_stop()

    def _collect(self):
        if self.worker.finished and self.worker.cleanup_safe.is_set():
            self.worker = None
            self.retiring = None
            return True
        if self.worker.finished or self.clock() - self.retiring >= CLEANUP_TIMEOUT:
            self.state = "BLOCKED"
            self.reason = "opus_cleanup_unverified"
            self.failure_seen = True
        return False

    def _fail(self, reason):
        LOG.warning(
            "opus_supervisor_fault generation=%s code=%s pcm=%s",
            self.token,
            reason,
            self.worker.handoff.diagnostics(),
        )
        self.failure_seen = True
        self.reason = reason
        self.healthy_since = None
        # EXHAUSTED erst nach sicherem Cleanup publizieren; andernfalls BLOCKED.
        self.state = "BACKOFF"
        self.retry_at = (
            None if self.retries >= len(BACKOFF) else self.clock() + BACKOFF[self.retries]
        )
        self._retire()

    def poll(self, source):
        # Quellwechsel darf keine alte Pipeline oder PCM-Queue wiederverwenden.
        if self.worker is not None:
            if source is not self.source:
                self._retire()
            if self.retiring is not None:
                if not self._collect():
                    return
                if self.state not in ("BACKOFF", "EXHAUSTED", "BLOCKED"):
                    self._reserve()
        if self.state == "BLOCKED":
            return
        if source is None:
            self.source = None
            self.state = "UNAVAILABLE"
            self.reason = "wait_source"
            self.snapshot = None
            return
        if source is not self.source:
            self.source = source
            self.generation = self.retries = 0
            self._reserve()
        epoch, grant, spent = self.bridge.authorization("audio")
        token = self.token
        valid = grant == token
        if self.worker is not None:
            if self.worker.handoff.fault:
                self.worker.health.fail(self.worker.token, self.worker.handoff.fault)
            self.snapshot = self.worker.health.snapshot()
            if self.snapshot.state == "FAILED":
                self._fail(self.snapshot.reason)
            elif not valid or epoch != self.epoch:
                self.state = "STOPPING"
                self._retire()
            elif self.worker.finished:
                self._fail("opus_worker_ended")
            elif self.snapshot.state == "HEALTHY":
                self.state = "ACTIVE"
                now = self.clock()
                if self.healthy_since is None:
                    self.healthy_since = now
                if now - self.healthy_since >= STABLE_SECONDS:
                    self.retries = 0
            return
        if self.state == "EXHAUSTED":
            return
        if self.state == "BACKOFF":
            if self.retry_at is None:
                self.state = "EXHAUSTED"
            elif self.clock() >= self.retry_at:
                self._reserve(retry=True)
            return
        if valid:
            self.epoch = epoch
            if self.retry_reserved:
                self.retries += 1
                self.retry_reserved = False
            self.state = "STARTING"
            self.worker = OpusWorker(
                source,
                ComponentGeneration(*token),
                self.factory,
                lambda: self._permitted(epoch, token),
                output=self.output,
                epoch=epoch,
            )
            try:
                self.worker.start()
            except Exception:
                self.worker.health.fail(self.worker.token, "opus_thread_start_error")
                self._fail("opus_thread_start_error")
        elif spent is not None and token <= spent:
            self._reserve(retry=self.retry_reserved)

    def ack_off(self):
        if self.state != "OFF" or self.worker is not None:
            return False
        epoch, _, _ = self.bridge.authorization("audio")
        return self.bridge.ack_off(epoch, "audio", self.token)

    def close(self):
        if self.worker is None:
            return
        self.worker.request_stop()
        if self.worker.thread.ident is not None:
            self.worker.thread.join(timeout=CLEANUP_TIMEOUT)
        if not self.worker.finished or not self.worker.cleanup_safe.is_set():
            raise RuntimeError("Opus-Cleanup nicht bestätigt")
        self.worker = None
