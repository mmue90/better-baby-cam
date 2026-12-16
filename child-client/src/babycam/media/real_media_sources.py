"""D10c: echte Quellen, begrenzte Übergabe; kein Decoder im Kinderclient."""

import json
import re
from contextlib import contextmanager
from queue import Empty
from threading import Event, Lock, Thread
from time import monotonic_ns

from babycam.media.component_health import ComponentGeneration
from babycam.media.d10b_clock import SECOND, TimingError, sample_clocks
from babycam.media.d10b_sources import validate_video_au
from babycam.media.encoded_handoff import (
    AUDIO_CLOCK,
    VIDEO_CLOCK,
    EncodedUnit,
    LocalEncodedHandoff,
)
from babycam.media.gst_opus import FRAME_NS, OpusPipelineError
from babycam.media.pcm_handoff import BLOCK_SAMPLES
from babycam.media.real_audio_diagnostics import (
    START_TIMEOUT_NS,
    AudioDiagnostics,
    wait_video_start,
)
from babycam.media.real_backpressure import MAX_RETRY_AGE_NS, CapacityError, wait_capacity
from babycam.media.real_lab_profile import LEASE_SECONDS
from babycam.media.real_media_profile import opus_packet_samples, sps_profile
from babycam.media.real_opus_diagnostics import OpusDiagnostics, opus_error_code
from babycam.media.real_rtp_gate import PRIME_PTS_NS, prime_diagnostics
from babycam.media.webrtc_lab import LabError

LIMITS = {"video": (4, 4 * 1024**2), "audio": (8, 32 * 1024)}
LAB_KEYFRAME_INTERVAL = 12


def check_capacity(items, size, incoming, max_items, max_bytes):
    if items >= max_items or size + incoming > max_bytes:
        raise LabError("REAL_APPSRC_FULL")


def probe_video_prime():
    # Genau eine begrenzte IDR-AU für den gesperrten RTP-CAPS-Vorlauf.
    from babycam.media.camera import Camera
    from babycam.media.video_encoder import VideoEncoder

    with Camera() as camera:
        encoder = VideoEncoder(
            camera, profile="constrained baseline", keyframe_interval=LAB_KEYFRAME_INTERVAL
        )
        try:
            encoder.start()
            end = monotonic_ns() + 3 * SECOND
            while monotonic_ns() < end:
                try:
                    frame = encoder.read(timeout=0.2)
                except Empty:
                    continue
                profile = sps_profile(frame)
                if encoder.failed.is_set():
                    raise LabError("REAL_PRIME_VIDEO_ENCODER")
                break
            else:
                raise LabError("REAL_PROFILE_TIMEOUT")
        finally:
            encoder.stop()
    if not camera.cleanup_safe:
        raise LabError("REAL_PROFILE_CLEANUP")
    return profile, frame.data


def probe_audio_prime():
    # Gleicher Opus-Encoder wie live, aber ausschließlich künstliche PCM-Nullwerte.
    # Vor READY kein Zugriff auf das Mikrofon.
    from babycam.media.gst_opus import GstOpusPipeline
    from babycam.media.pcm_handoff import BLOCK_BYTES, PcmBlock

    pipeline = GstOpusPipeline()
    try:
        pipeline.start()
        for index in range(4):
            pipeline.push(PcmBlock(1, index * BLOCK_SAMPLES, bytes(BLOCK_BYTES)))
            packet = pipeline.pull_encoded(timeout_ns=100_000_000)
            if packet is not None:
                opus_packet_samples(packet.data)
                return packet.data
        raise LabError("REAL_PRIME_OPUS_TIMEOUT")
    finally:
        pipeline.close()


def prime_rtp(peer, gate, video, audio):
    # Kein EOS, kein künstliches Caps-Event. Parser/Payloader erzeugen reale Caps.
    # Das Gate vor webrtcbin verwirft sämtliche RTP-Buffer dieses Vorlaufs.
    for kind, data, duration in (("video", video, 40_000_000), ("audio", audio, FRAME_NS)):
        src = peer.pipeline.get_by_name(kind + "_encoded")
        items, size = LIMITS[kind]
        check_capacity(
            src.get_property("current-level-buffers"),
            src.get_property("current-level-bytes"),
            len(data),
            items,
            size,
        )
        buffer = peer.gst.Buffer.new_allocate(None, len(data), None)
        if buffer.fill(0, data) != len(data):
            raise LabError("REAL_PRIME_COPY")
        buffer.pts = buffer.dts = PRIME_PTS_NS
        buffer.duration = duration
        trace = getattr(gate, "fragments", None)
        if kind == "video" and trace is not None:
            trace.submit(PRIME_PTS_NS, data)
        if src.emit("push-buffer", buffer) != peer.gst.FlowReturn.OK:
            raise LabError("REAL_PRIME_PUSH")
        if kind == "video" and trace is not None:
            trace.pushed(PRIME_PTS_NS)

    def drained():
        return gate.primed() and all(
            peer.pipeline.get_by_name(kind + "_encoded").get_property("current-level-buffers") == 0
            for kind in ("video", "audio")
        )

    try:
        peer.wait(drained, 5, "REAL_PRIME_RTP_TIMEOUT")
        if trace is not None:
            trace.mark("prime_complete")
    except LabError:
        print("D10c RTP-Vorlaufdiagnose: " + json.dumps(prime_diagnostics(peer, gate)), flush=True)
        raise


def pipeline_running_time(peer):
    clock = peer.pipeline.get_clock()
    if clock is None:
        raise LabError("REAL_RUNNING_TIME_CLOCK")
    now = int(clock.get_time())
    base = int(peer.pipeline.get_base_time())
    if not 0 <= base < now < 2**63:
        raise LabError("REAL_RUNNING_TIME_INVALID")
    return now - base


class SourceCleanupError(LabError):
    """Native Freigabe nicht bestätigt; nicht mit einem Quellfehler verwechseln."""


def source_error_code(exc):
    if isinstance(exc, OpusPipelineError):
        return opus_error_code(exc)
    if isinstance(exc, (LabError, TimingError)):
        code = str(exc)
        if re.fullmatch(r"[A-Za-z0-9_]{1,100}", code):
            return code
    return type(exc).__name__


class RealSources:
    def __init__(self, peer, profile, device, channel, buffer_ms, network_open, pts_offset_ns):
        self.peer = peer
        self.profile = profile
        self.device = device
        self.channel = channel
        self.buffer_ms = buffer_ms
        self.network_open = network_open
        self.fragments = getattr(network_open, "fragments", None)
        self.pts_offset_ns = pts_offset_ns
        self.stop = Event()
        self.video_ready = Event()
        self.audio_diagnostics = AudioDiagnostics(buffer_ms)
        self.opus_diagnostics = OpusDiagnostics()
        self.lock = Lock()
        self.errors = {}
        self.cleanup_errors = {}
        self.resources = {
            "camera": "not_started",
            "encoder": "not_started",
            "alsa": "not_started",
            "opus": "not_started",
        }
        self.rejected = {}
        self.counts = {"video": 0, "audio": 0}
        self.measurements = {
            kind: {
                "bytes": 0,
                "keyframes": 0,
                "first_capture_ns": None,
                "last_capture_ns": None,
                "first_codec_pts_ns": None,
                "last_codec_pts_ns": None,
                "max_capture_gap_ns": 0,
                "max_capture_to_submit_ns": 0,
                "appsrc_peak_items_upper_bound": 0,
                "appsrc_peak_bytes_upper_bound": 0,
                "appsrc_retry_recovered": 0,
                "appsrc_retry_max_ns": 0,
            }
            for kind in LIMITS
        }
        self.last = {}
        self.finished = set()
        self.gate = LocalEncodedHandoff(
            epoch=1,
            video_generation=ComponentGeneration(1, 1),
            audio_generation=ComponentGeneration(1, 1),
            lease_ns=LEASE_SECONDS * SECOND,
            renewable=True,
        )
        self.started = monotonic_ns()
        self.workers = [
            Thread(target=self._run, args=(kind, action), daemon=True, name="real-" + kind)
            for kind, action in (("video", self._video), ("audio", self._audio))
        ]

    def _source_failure(self, kind, exc):
        # Widerruf vor Diagnose und nativer Bereinigung; erster Quellfehler bleibt erhalten.
        self.network_open.clear()
        self.stop.set()
        if self.fragments is not None:
            self.fragments.fail(kind, source_error_code(exc))
        with self.lock:
            if kind not in self.errors:
                self.errors[kind] = source_error_code(exc)
                print("D10c source failure: " + kind + " " + self.errors[kind], flush=True)

    def _cleanup_failure(self, resource, exc):
        self.network_open.clear()
        self.stop.set()
        with self.lock:
            self.resources[resource] = "unverified"
            self.cleanup_errors[resource] = source_error_code(exc)
            print(
                "D10c resource cleanup failure: " + resource + " " + self.cleanup_errors[resource],
                flush=True,
            )

    @contextmanager
    def _resource(
        self, kind, name, start, close, *, verify=lambda: True, close_on_start_error=False
    ):
        with self.lock:
            self.resources[name] = "pending"
        started = False
        try:
            stage = name + "_start"
            if self.fragments is not None and name in ("alsa", "opus"):
                self.fragments.mark("capture_start_request" if name == "alsa" else "opus_start")
            with self.audio_diagnostics.measure(stage):
                start()
            started = True
            if self.fragments is not None and name in ("alsa", "opus"):
                self.fragments.mark("capture_open" if name == "alsa" else "opus_ready")
            yield
        except SourceCleanupError:
            raise
        except Exception as exc:
            self._source_failure(kind, exc)
            raise
        finally:
            # Kamera/ALSA bereinigen einen fehlgeschlagenen Start intern. Ein
            # zweiter no-op-Close wäre kein Nachweis; Startfehler konservativ behandeln.
            if not started and not close_on_start_error:
                self._cleanup_failure(name, SourceCleanupError("REAL_START_CLEANUP_UNVERIFIED"))
            else:
                try:
                    close()
                    if not verify():
                        raise SourceCleanupError("REAL_RESOURCE_CLEANUP_UNVERIFIED")
                except Exception as exc:
                    self._cleanup_failure(name, exc)
                    raise SourceCleanupError("REAL_RESOURCE_CLEANUP_UNVERIFIED") from None
                else:
                    if not started:
                        # Ein Close nach Teilinitialisierung allein beweist nicht,
                        # dass der fehlgeschlagene Start alle nativen Ressourcen erfasst hat.
                        self._cleanup_failure(
                            name, SourceCleanupError("REAL_START_CLEANUP_UNVERIFIED")
                        )
                    else:
                        with self.lock:
                            self.resources[name] = "confirmed"

    def _run(self, kind, action):
        try:
            action()
        except SourceCleanupError:
            # Ressourcenfehler wurde bereits separat erfasst.
            pass
        except Exception as exc:
            self._source_failure(kind, exc)
        finally:
            with self.lock:
                self.finished.add(kind)

    def raise_if_failed(self):
        with self.lock:
            if self.cleanup_errors:
                raise SourceCleanupError("REAL_SOURCE_CLEANUP_UNVERIFIED")
            if self.errors:
                if "REAL_APPSRC_FULL" in self.errors.values():
                    raise LabError("REAL_APPSRC_FULL")
                raise LabError("REAL_SOURCE_FAILED")

    def start(self):
        for worker in self.workers:
            worker.start()

    def check(self):
        self.raise_if_failed()
        with self.lock:
            now = monotonic_ns()
            if now - self.started > START_TIMEOUT_NS and len(self.last) != 2:
                raise LabError("REAL_SOURCE_START_TIMEOUT")
            if any(now - timestamp > 500_000_000 for timestamp in self.last.values()):
                raise LabError("REAL_SOURCE_STALE")

    def renew(self):
        if not self.gate.renew(LEASE_SECONDS * SECOND):
            self.network_open.clear()
            raise LabError("REAL_LEASE_RENEW_FAILED")

    def cleanup_report(self):
        with self.lock:
            return {
                "resources": self.resources.copy(),
                "source_errors": self.errors.copy(),
                "cleanup_errors": self.cleanup_errors.copy(),
                "workers_finished": sorted(self.finished),
                "workers_alive": [worker.name for worker in self.workers if worker.is_alive()],
            }

    def diagnostics(self):
        with self.lock:
            result = {
                kind: {
                    "pushes": self.counts[kind],
                    **values,
                    "last_push_monotonic_ns": self.last.get(kind),
                    "appsrc_rejected": self.rejected.get(kind),
                    "source_error": self.errors.get(kind),
                }
                for kind, values in self.measurements.items()
            }
        result["audio"]["capture_diagnostics"] = self.audio_diagnostics.report()
        result["audio"]["opus_diagnostics"] = self.opus_diagnostics.report()
        # Nicht unter dem Quellschloss: Übergabe hat eigenes Schloss.
        handoff = self.gate.report()
        for kind in result:
            result[kind]["handoff"] = handoff[kind]
        return result

    def _submit(self, kind, unit, receipt):
        if self.stop.is_set():
            return
        if not self.network_open.is_set():
            raise LabError("REAL_REVOKED")
        gst = self.peer.gst
        src = self.peer.pipeline.get_by_name(kind + "_encoded")
        items, size = LIMITS[kind]
        # Abgetastete Belegung plus neuer Buffer ist eine obere Schranke.

        def sample():
            return (
                src.get_property("current-level-buffers"),
                src.get_property("current-level-bytes"),
            )

        earliest = unit.clock_low_ns if unit.clock_low_ns is not None else unit.capture_ns

        def on_wait(queued, queued_bytes, start, now):
            self.fragments.capacity(
                kind,
                unit,
                self.pts_offset_ns + receipt.session_pts_ns,
                items=queued,
                size=queued_bytes,
                started=start,
                attempt_index=self.counts[kind] + 1,
                now=now,
            )

        try:
            capacity = wait_capacity(
                kind,
                len(unit.data),
                (items, size),
                earliest,
                sample,
                lambda: not self.stop.is_set() and self.network_open.is_set(),
                self.stop.wait,
                on_wait=on_wait if self.fragments is not None else None,
            )
        except CapacityError as exc:
            queued, queued_bytes = exc.items, exc.size
            rejected_at = monotonic_ns()
            self.network_open.clear()
            self.stop.set()
            if self.fragments is not None:
                self.fragments.fail(kind, "REAL_APPSRC_FULL")
                self.fragments.capacity(
                    kind,
                    unit,
                    self.pts_offset_ns + receipt.session_pts_ns,
                    items=queued,
                    size=queued_bytes,
                    started=rejected_at - exc.waited_ns,
                    attempt_index=self.counts[kind] + 1,
                    failed=True,
                    now=rejected_at,
                )
            # Zwei abgetastete native Properties, kein atomarer Queue-Snapshot.
            with self.lock:
                self.rejected[kind] = {
                    "elapsed_ns": rejected_at - self.started,
                    "queued_items": queued,
                    "queued_bytes": queued_bytes,
                    "limit_items": items,
                    "limit_bytes": size,
                    "incoming_bytes": len(unit.data),
                    "incoming_age_ns": rejected_at - unit.capture_ns,
                    "sequence": unit.sequence,
                    "keyframe": unit.keyframe,
                    "last_push_age_ns": (
                        rejected_at - self.last[kind] if kind in self.last else None
                    ),
                    "reason": (
                        "items"
                        if queued >= items
                        else "bytes"
                        if queued_bytes + len(unit.data) > size
                        else "retry_deadline"
                    ),
                    "retry_wait_ns": exc.waited_ns,
                }
                diagnostic = self.rejected[kind].copy()
            print(
                "D10c APPSRC_REJECT " + json.dumps({"kind": kind, **diagnostic}),
                flush=True,
            )
            raise
        if capacity is None:
            if self.stop.is_set():
                return
            raise LabError("REAL_REVOKED")
        queued, queued_bytes, waited = capacity
        if waited and (
            monotonic_ns() - earliest >= MAX_RETRY_AGE_NS
            or not self.gate.dispatch_current(self.gate.token(kind), unit)
        ):
            self.network_open.clear()
            raise LabError("REAL_RETRY_GRANT_EXPIRED")
        buffer = gst.Buffer.new_allocate(None, len(unit.data), None)
        if buffer.fill(0, unit.data) != len(unit.data):
            raise LabError("REAL_BUFFER_COPY")
        # Neuer Sitzungsursprung auf der schon laufenden Pipeline-Zeitachse.
        # Vorlauf PTS=0 bleibt dauerhaft unterhalb der Freigabegrenze.
        buffer.pts = buffer.dts = self.pts_offset_ns + receipt.session_pts_ns
        buffer.duration = unit.duration_ns
        if kind == "video" and not unit.keyframe:
            buffer.set_flags(gst.BufferFlags.DELTA_UNIT)
        if self.stop.is_set():
            return
        if not self.network_open.is_set():
            raise LabError("REAL_REVOKED")
        if waited and (
            monotonic_ns() - earliest >= MAX_RETRY_AGE_NS
            or not self.gate.dispatch_current(self.gate.token(kind), unit)
        ):
            self.network_open.clear()
            raise LabError("REAL_RETRY_GRANT_EXPIRED")
        if kind == "audio":
            if self.fragments is not None:
                self.fragments.mark("first_audio_submit")
            with self.audio_diagnostics.measure("audio_appsrc"):
                flow = src.emit("push-buffer", buffer)
        else:
            if self.fragments is not None:
                self.fragments.submit(
                    buffer.pts, unit.data, keyframe=unit.keyframe, capture_ns=earliest
                )
            flow = src.emit("push-buffer", buffer)
        if flow != gst.FlowReturn.OK:
            raise LabError("REAL_PUSH")
        if self.fragments is not None:
            if kind == "video":
                self.fragments.pushed(buffer.pts)
            else:
                self.fragments.mark("first_audio_push")
        with self.lock:
            now = monotonic_ns()
            self.counts[kind] += 1
            self.last[kind] = now
            m = self.measurements[kind]
            m["bytes"] += len(unit.data)
            m["keyframes"] += int(unit.keyframe)
            if waited:
                m["appsrc_retry_recovered"] += 1
                m["appsrc_retry_max_ns"] = max(m["appsrc_retry_max_ns"], waited)
            if m["first_capture_ns"] is None:
                m["first_capture_ns"] = unit.capture_ns
                m["first_codec_pts_ns"] = unit.codec_pts_ns
            else:
                m["max_capture_gap_ns"] = max(
                    m["max_capture_gap_ns"], unit.capture_ns - m["last_capture_ns"]
                )
            m["last_capture_ns"] = unit.capture_ns
            m["last_codec_pts_ns"] = unit.codec_pts_ns
            m["max_capture_to_submit_ns"] = max(
                m["max_capture_to_submit_ns"], now - unit.capture_ns
            )
            m["appsrc_peak_items_upper_bound"] = max(m["appsrc_peak_items_upper_bound"], queued + 1)
            m["appsrc_peak_bytes_upper_bound"] = max(
                m["appsrc_peak_bytes_upper_bound"], queued_bytes + len(unit.data)
            )
        if kind == "video":
            self.video_ready.set()

    def _offer(self, kind, unit, observed):
        if self.stop.is_set():
            return
        token = self.gate.token(kind)
        if not self.gate.offer(token, unit, source_observed_ns=observed):
            if not self.stop.is_set():
                fault = self.gate.report()[kind]["fault"]
                raise LabError(fault or "REAL_HANDOFF_REJECTED")
            return
        claim = self.gate.claim(token)
        if claim is None:
            if not self.stop.is_set():
                raise LabError("REAL_CLAIM")
            return
        # Der zusätzliche RTP-Pad-Gate bleibt unabhängig vom Übergabevertrag.
        if self.gate.dispatch_local(claim, lambda u, r: self._submit(kind, u, r)) is None:
            if not self.stop.is_set():
                raise LabError("REAL_DISPATCH")

    def _video(self):
        from babycam.media.camera import Camera
        from babycam.media.video_encoder import VideoEncoder

        sequence = 0
        camera = Camera()
        with self._resource(
            "video", "camera", camera.start, camera.close, verify=lambda: camera.cleanup_safe
        ):
            encoder = VideoEncoder(
                camera,
                trace_sensor_timestamps=True,
                profile="constrained baseline",
                keyframe_interval=LAB_KEYFRAME_INTERVAL,
            )
            with self._resource(
                "video", "encoder", encoder.start, encoder.stop, close_on_start_error=True
            ):
                while not self.stop.is_set():
                    try:
                        frame = encoder.read(timeout=0.2)
                    except Empty:
                        continue
                    if self.stop.is_set():
                        break
                    idr = validate_video_au(frame, first=sequence == 0)
                    if idr and sps_profile(frame) != self.profile:
                        raise LabError("REAL_PROFILE_CHANGED")
                    clock = sample_clocks()
                    low, high = clock.map_sensor(frame.sensor_timestamp_ns)
                    unit = EncodedUnit(
                        sequence,
                        frame.timestamp_us * 1000,
                        40_000_000,
                        (low + high) // 2,
                        clock.after_ns,
                        VIDEO_CLOCK,
                        frame.data,
                        frame.keyframe,
                        low,
                        high,
                    )
                    self._offer("video", unit, clock.after_ns)
                    sequence += 1

    def _audio(self):
        from babycam.media.audio_health import AudioHealth
        from babycam.media.d10b_alsa_clock import AlsaClockCapture
        from babycam.media.gst_opus import GstOpusPipeline
        from babycam.media.pcm_handoff import PcmBlock

        pipeline = GstOpusPipeline()
        sequence = sample_index = 0
        first_capture = None

        def revoke():
            self.network_open.clear()
            self.stop.set()

        def invoke(stage, action):
            return self.opus_diagnostics.invoke(stage, pipeline, action, revoke)

        with self._resource(
            "audio",
            "opus",
            lambda: invoke("start", pipeline.start),
            lambda: invoke("close", pipeline.close),
            close_on_start_error=True,
        ):
            # Opus darf parallel zur Kamera initialisieren, ALSA erst nach
            # der ersten erfolgreichen Video-Übergabe. Kein Mikrofon vor READY.
            with self.audio_diagnostics.measure("video_start_wait"):
                if not wait_video_start(
                    self.video_ready,
                    self.stop,
                    self.network_open.is_set,
                    self.started + START_TIMEOUT_NS,
                ):
                    return
            if self.stop.is_set():
                return
            source = AlsaClockCapture(self.device, self.channel, buffer_ms=self.buffer_ms)
            with self._resource("audio", "alsa", source.__enter__, source.close):
                self.audio_diagnostics.confirmed_geometry(source.buffer_frames)
                health = AudioHealth()
                while not self.stop.is_set():
                    samples, timing = self.audio_diagnostics.read(source)
                    if self.stop.is_set():
                        break
                    with self.audio_diagnostics.measure("audio_health"):
                        health.observe(samples)
                        health.check()
                    if first_capture is None:
                        if self.fragments is not None:
                            self.fragments.mark("capture_healthy")
                        first_capture = timing.estimated_start_ns
                    with self.audio_diagnostics.measure("opus_push"):
                        block = PcmBlock(1, sample_index, samples.tobytes())
                        invoke("push", lambda block=block: pipeline.push(block))
                        del block
                    sample_index += BLOCK_SAMPLES
                    del samples
                    for _ in range(4):
                        if self.stop.is_set():
                            break
                        with self.audio_diagnostics.measure("opus_pull"):
                            packet = invoke("pull", pipeline.pull_encoded)
                        if packet is None:
                            break
                        opus_packet_samples(packet.data)
                        if packet.pcm_origin_ns != 0:
                            raise LabError("REAL_OPUS_ORIGIN")
                        # 960 kodierte Samples pro Paket; RTP-Abstand 20 ms.
                        # Gemeinsamer Start aus ALSA-Schätzung, nicht kalibrierte ADC-Zeit.
                        received = monotonic_ns()
                        unit = EncodedUnit(
                            sequence,
                            packet.info.pts,
                            FRAME_NS,
                            first_capture + sequence * FRAME_NS,
                            received,
                            AUDIO_CLOCK,
                            packet.data,
                        )
                        with self.audio_diagnostics.measure("audio_handoff"):
                            self._offer("audio", unit, timing.received_ns)
                        sequence += 1

    def close(self):
        self.stop.set()
        self.network_open.clear()
        self.gate.revoke()
        deadline = monotonic_ns() + 3 * SECOND
        for worker in self.workers:
            if worker.ident is not None:
                worker.join(max(0, (deadline - monotonic_ns()) / SECOND))
        status = self.cleanup_report()
        print("D10c SOURCE_CLEANUP " + json.dumps(status, sort_keys=True), flush=True)
        if status["workers_alive"]:
            raise SourceCleanupError("REAL_SOURCE_CLEANUP_TIMEOUT")
        with self.lock:
            print(
                f"D10c source pushes: video={self.counts['video']} audio={self.counts['audio']}",
                flush=True,
            )
            expected = {
                kind
                for kind, worker in zip(("video", "audio"), self.workers, strict=True)
                if worker.ident is not None
            }
            if (
                self.finished != expected
                or self.cleanup_errors
                or any(
                    state not in ("confirmed", "not_started") for state in self.resources.values()
                )
            ):
                raise SourceCleanupError("REAL_SOURCE_CLEANUP_UNVERIFIED")
        print("D10c source cleanup confirmed", flush=True)
