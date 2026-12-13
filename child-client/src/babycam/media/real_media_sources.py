"""D10c: echte Quellen, begrenzte Übergabe; kein Decoder im Kinderclient."""

import json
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
from babycam.media.gst_opus import FRAME_NS
from babycam.media.pcm_handoff import BLOCK_SAMPLES
from babycam.media.real_lab_profile import LEASE_SECONDS
from babycam.media.real_media_profile import opus_packet_samples, sps_profile
from babycam.media.real_rtp_gate import PRIME_PTS_NS, prime_diagnostics
from babycam.media.webrtc_lab import LabError

LIMITS = {"video": (4, 4 * 1024**2), "audio": (8, 32 * 1024)}


def check_capacity(items, size, incoming, max_items, max_bytes):
    if items >= max_items or size + incoming > max_bytes:
        raise LabError("REAL_APPSRC_FULL")


def probe_video_prime():
    # Genau eine begrenzte IDR-AU für den gesperrten RTP-CAPS-Vorlauf.
    from babycam.media.camera import Camera
    from babycam.media.video_encoder import VideoEncoder

    with Camera() as camera:
        encoder = VideoEncoder(camera, profile="constrained baseline")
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
        if src.emit("push-buffer", buffer) != peer.gst.FlowReturn.OK:
            raise LabError("REAL_PRIME_PUSH")

    def drained():
        return gate.primed() and all(
            peer.pipeline.get_by_name(kind + "_encoded").get_property("current-level-buffers") == 0
            for kind in ("video", "audio")
        )

    try:
        peer.wait(drained, 5, "REAL_PRIME_RTP_TIMEOUT")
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


class RealSources:
    def __init__(self, peer, profile, device, channel, buffer_ms, network_open, pts_offset_ns):
        self.peer = peer
        self.profile = profile
        self.device = device
        self.channel = channel
        self.buffer_ms = buffer_ms
        self.network_open = network_open
        self.pts_offset_ns = pts_offset_ns
        self.stop = Event()
        self.lock = Lock()
        self.errors = {}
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
            }
            for kind in LIMITS
        }
        self.last = {}
        self.cleaned = set()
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

    def _run(self, kind, action):
        try:
            action()
            with self.lock:
                self.cleaned.add(kind)
        except Exception as exc:
            with self.lock:
                self.errors[kind] = (
                    str(exc) if isinstance(exc, (LabError, TimingError)) else type(exc).__name__
                )
                print("D10c source failure: " + kind + " " + self.errors[kind], flush=True)
            self.network_open.clear()
            self.stop.set()

    def start(self):
        for worker in self.workers:
            worker.start()

    def check(self):
        with self.lock:
            if self.errors:
                raise LabError("REAL_SOURCE_FAILED")
            now = monotonic_ns()
            if now - self.started > 7 * SECOND and len(self.last) != 2:
                raise LabError("REAL_SOURCE_START_TIMEOUT")
            if any(now - timestamp > 500_000_000 for timestamp in self.last.values()):
                raise LabError("REAL_SOURCE_STALE")

    def renew(self):
        if not self.gate.renew(LEASE_SECONDS * SECOND):
            self.network_open.clear()
            raise LabError("REAL_LEASE_RENEW_FAILED")

    def diagnostics(self):
        with self.lock:
            result = {
                kind: {"pushes": self.counts[kind], **values}
                for kind, values in self.measurements.items()
            }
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
        queued = src.get_property("current-level-buffers")
        queued_bytes = src.get_property("current-level-bytes")
        check_capacity(queued, queued_bytes, len(unit.data), items, size)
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
        if src.emit("push-buffer", buffer) != gst.FlowReturn.OK:
            raise LabError("REAL_PUSH")
        with self.lock:
            now = monotonic_ns()
            self.counts[kind] += 1
            self.last[kind] = now
            m = self.measurements[kind]
            m["bytes"] += len(unit.data)
            m["keyframes"] += int(unit.keyframe)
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
            m["appsrc_peak_items_upper_bound"] = max(
                m["appsrc_peak_items_upper_bound"], queued + 1
            )
            m["appsrc_peak_bytes_upper_bound"] = max(
                m["appsrc_peak_bytes_upper_bound"], queued_bytes + len(unit.data)
            )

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
        with Camera() as camera:
            encoder = VideoEncoder(
                camera, trace_sensor_timestamps=True, profile="constrained baseline"
            )
            try:
                encoder.start()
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
            finally:
                encoder.stop()
        if not camera.cleanup_safe:
            raise LabError("REAL_CAMERA_CLEANUP")

    def _audio(self):
        from babycam.media.audio_health import AudioHealth
        from babycam.media.d10b_alsa_clock import AlsaClockCapture
        from babycam.media.gst_opus import GstOpusPipeline
        from babycam.media.pcm_handoff import PcmBlock

        pipeline = GstOpusPipeline()
        sequence = sample_index = 0
        first_capture = None
        try:
            pipeline.start()
            with AlsaClockCapture(self.device, self.channel, buffer_ms=self.buffer_ms) as source:
                health = AudioHealth()
                while not self.stop.is_set():
                    samples, timing = source.read()
                    if self.stop.is_set():
                        break
                    health.observe(samples)
                    health.check()
                    if first_capture is None:
                        first_capture = timing.estimated_start_ns
                    pipeline.push(PcmBlock(1, sample_index, samples.tobytes()))
                    sample_index += BLOCK_SAMPLES
                    del samples
                    for _ in range(4):
                        if self.stop.is_set():
                            break
                        packet = pipeline.pull_encoded()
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
                        self._offer("audio", unit, timing.received_ns)
                        sequence += 1
        finally:
            pipeline.close()

    def close(self):
        self.stop.set()
        self.network_open.clear()
        self.gate.revoke()
        deadline = monotonic_ns() + 3 * SECOND
        for worker in self.workers:
            if worker.ident is not None:
                worker.join(max(0, (deadline - monotonic_ns()) / SECOND))
        if any(worker.is_alive() for worker in self.workers):
            raise LabError("REAL_SOURCE_CLEANUP_TIMEOUT")
        with self.lock:
            print(
                f"D10c source pushes: video={self.counts['video']} audio={self.counts['audio']}",
                flush=True,
            )
            if self.errors or self.cleaned != {"video", "audio"}:
                raise LabError("REAL_SOURCE_CLEANUP_UNVERIFIED")
        print("D10c source cleanup confirmed", flush=True)
