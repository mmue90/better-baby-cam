"""Lokale D8c.2-Laufzeit mit echten Komponentenstatus und IPC-v5-Gate."""

import json
import logging
from functools import partial
from time import monotonic

from babycam.media.audio_components import AudioComponents
from babycam.media.d10b_alsa_clock import AlsaClockCapture
from babycam.media.gst_opus import GstOpusPipeline, GstPreparation, prepare_gstreamer
from babycam.media.ipc_server import IpcServer
from babycam.media.ipc_v5_bridge import ComponentBridge
from babycam.media.opus_components import OpusSlot
from babycam.media.real_audio_diagnostics import DEFAULT_BUFFER_MS
from babycam.media.real_media_sources import LAB_KEYFRAME_INTERVAL
from babycam.media.runtime_encoded import RuntimeEncodedOutput
from babycam.media.runtime_encoded_lab import LocalRuntimeSink
from babycam.media.runtime_webrtc_lab import RuntimeWebRtcLab
from babycam.media.v5_encoder import V5EncoderSlot
from babycam.media.video_components import VideoComponents
from babycam.media.video_encoder import VideoEncoder

LOG = logging.getLogger(__name__)


def _token(generation):
    return [generation.source, generation.component]


class StatusPublisher:
    """Zustandswechselzeit getrennt vom tatsächlichen Worker-Fortschritt."""

    def __init__(self):
        self._states = {}

    def record(
        self, name, generation, state, reason, observed, *, snapshot=None, active=None, last=None
    ):
        previous = self._states.get(name)
        key = (generation, state)
        since = previous[1] if previous is not None and previous[0] == key else observed
        self._states[name] = (key, since)
        return {
            "generation": generation,
            "state": state,
            "reason": reason,
            "observed_at": observed,
            "state_since": since,
            "progress_at": None if snapshot is None else snapshot.progress_at,
            "count": 0 if snapshot is None else snapshot.count,
            "active": active,
            "last_event_at": last,
        }

    def missing(self, name, reason):
        return self.record(name, None, "UNAVAILABLE", reason, monotonic())

    def path(self, name, report, *, worker=None):
        snapshot = report.snapshot
        active = last = None
        if worker is not None and snapshot.state == "MONITORING":
            # Health und Ereignis aus demselben Ergebnis-Lock, nicht aus zwei Polls.
            snapshot, active, last = worker.event_snapshot()
        state = snapshot.state
        reason = snapshot.reason
        if state in ("MONITORING", "HEALTHY"):
            state = "HEALTHY"
        elif state == "FAILED" and report.recovery_phase in ("BACKOFF", "BLOCKED", "EXHAUSTED"):
            state = report.recovery_phase
        if state != "HEALTHY":
            active = last = None
        return self.record(
            name,
            _token(snapshot.generation),
            state,
            reason,
            snapshot.observed_at,
            snapshot=snapshot,
            active=active,
            last=last,
        )

    def video(self, report, worker):
        source = self.path("camera", report.source)
        motion = (
            self.path("motion", report.motion, worker=worker.motion.worker)
            if report.motion is not None and source["state"] == "HEALTHY"
            else self.missing("motion", "camera_unavailable")
        )
        encoder = report.encoder
        if source["state"] != "HEALTHY" and encoder.state != "BLOCKED":
            h264 = self.missing("h264", "camera_unavailable")
        else:
            snapshot = worker.encoder.last_snapshot
            if encoder.state == "OFF":
                snapshot = None
            h264 = self.record(
                "h264",
                _token(encoder.generation),
                encoder.state,
                encoder.reason,
                monotonic(),
                snapshot=snapshot,
            )
        return {"camera": source, "motion": motion, "h264": h264}

    def audio(self, report, supervisor):
        if report is None:
            return {
                "capture": self.missing("capture", "not_started"),
                "vox": self.missing("vox", "not_started"),
            }
        source = self.path("capture", report.source)
        vox = (
            self.path("vox", report.vox, worker=supervisor._vox.worker)
            if report.vox is not None and source["state"] == "HEALTHY"
            else self.missing(
                "vox", "vox_blocked" if report.vox_phase == "BLOCKED" else "wait_source"
            )
        )
        return {"capture": source, "vox": vox}


class ComponentRuntime:
    """Besitzerthread für Kamera und Supervisor; Audioaufnahme in eigenem Thread."""

    def __init__(
        self,
        config,
        *,
        bridge=None,
        video_factory=VideoComponents,
        audio_factory=AudioComponents,
        opus_factory=GstOpusPipeline,
        opus_prepare=None,
        preparation_factory=GstPreparation,
        encoded_output=False,
        encoder_factory=None,
        capture_factory=None,
        lab_no_motion=False,
        lab_no_vox=False,
        audio_start_event=None,
        fragment_trace=None,
    ):
        if (lab_no_motion or lab_no_vox or audio_start_event is not None) and not encoded_output:
            raise ValueError("Analyse-Isolation nur im kodierten Labor")
        self.lab_no_motion = lab_no_motion
        self.lab_no_vox = lab_no_vox
        self.audio_start_event = audio_start_event
        self.fragment_trace = fragment_trace
        self.config = config
        self.bridge = ComponentBridge() if bridge is None else bridge
        self.output = RuntimeEncodedOutput(self.bridge) if encoded_output else None
        video_options = {}
        audio_options = {}
        if self.output is not None:
            # Gleiche native Quellen wie D10c, aber je nur ein Besitzer für Analyse und Medien.
            video_options["encoder_factory"] = encoder_factory or partial(
                VideoEncoder,
                trace_sensor_timestamps=True,
                profile="constrained baseline",
                keyframe_interval=LAB_KEYFRAME_INTERVAL,
            )
            audio_options = {
                "source_factory": capture_factory
                or partial(AlsaClockCapture, buffer_ms=DEFAULT_BUFFER_MS),
                "timed_capture": True,
            }
        elif encoder_factory is not None or capture_factory is not None:
            raise ValueError("Kodierte Ausgabe für diese Quellen erforderlich")
        if fragment_trace is not None:
            if self.output is None:
                raise ValueError("Fragmentdiagnose nur im kodierten Labor")
            self.output.fragment_trace = fragment_trace
            self.bridge.fragment_trace = fragment_trace
            audio_options["fragment_trace"] = fragment_trace
        if lab_no_motion:
            video_options["motion_enabled"] = False
        self.video = video_factory(
            config,
            slot_factory=lambda source, factory, clock: V5EncoderSlot(
                source, factory, clock, self.bridge, output=self.output
            ),
            **video_options,
        )
        if lab_no_vox:
            audio_options["vox_enabled"] = False
        self.audio = audio_factory(
            config.sound, startup_timeout=config.startup_timeout, **audio_options
        )
        self.opus = (
            None
            if opus_factory is None
            else OpusSlot(self.bridge, opus_factory, output=self.output)
        )
        if opus_prepare is None and opus_factory is GstOpusPipeline:
            opus_prepare = prepare_gstreamer
        self.preparation = (
            preparation_factory(opus_prepare)
            if self.opus is not None and opus_prepare
            else None
        )
        self.publisher = StatusPublisher()
        self.audio_started = False
        self.startup_finished = False
        self.started_at = None
        self.audio_start_reason = None
        self.failure_seen = False

    def start(self):
        self.started_at = monotonic()
        if self.fragment_trace is not None:
            self.fragment_trace.mark("runtime_start")
        if self.lab_no_motion or self.lab_no_vox:
            LOG.warning(
                "v5_lab motion=%s vox=%s; keine Babyfon-Überwachung",
                "disabled" if self.lab_no_motion else "enabled",
                "disabled" if self.lab_no_vox else "enabled",
            )
        self.video.start()

    def poll(self):
        video = self.video.poll()
        records = self.publisher.video(video, self.video._source.worker)
        if self.lab_no_motion:
            records["motion"] = self.publisher.missing("motion", "lab_motion_disabled")
        now = monotonic()
        if not self.audio_started:
            motion = records["motion"]
            if self.audio_start_event is not None:
                # Referenzreihenfolge: kein Timeout-Fallback vor erfolgreichem Video-Push.
                reason = "first_video_push" if self.audio_start_event.is_set() else None
            elif records["camera"]["state"] in ("FAILED", "BACKOFF", "BLOCKED", "EXHAUSTED"):
                reason = "video_failed"
            elif motion["state"] in ("FAILED", "BACKOFF", "BLOCKED", "EXHAUSTED"):
                reason = "motion_failed"
            elif motion["state"] == "HEALTHY" and 0 <= now - motion["progress_at"] <= 0.35:
                reason = "motion_healthy"
            elif now - self.started_at >= self.config.audio_start_timeout:
                reason = "timeout"
            else:
                reason = None
            if reason is not None:
                self.audio_start_reason = reason
                LOG.info(
                    "v5_startup audio_start_reason=%s video_wait_ms=%.3f",
                    reason,
                    (now - self.started_at) * 1000,
                )
                if self.fragment_trace is not None:
                    self.fragment_trace.mark("capture_start_request")
                self.audio.start()
                self.audio_started = True
        audio = self.audio.poll() if self.audio_started else None
        records.update(self.publisher.audio(audio, self.audio))
        if self.lab_no_vox:
            records["vox"] = self.publisher.missing("vox", "lab_vox_disabled")
        # Aufnahme und Analyse zuerst; Vorbereitung ist keine Encoderfreigabe.
        if audio is not None and (
            audio.source.recovery_phase not in ("INITIAL", "HEALTHY")
            or audio.vox_phase in ("HEALTHY", "BACKOFF", "BLOCKED", "EXHAUSTED", "RESTARTING")
            or (self.lab_no_vox and records["capture"]["state"] == "HEALTHY")
        ):
            self.startup_finished = True
        source = self.audio._source.worker if records["capture"]["state"] == "HEALTHY" else None
        preparation = (
            "READY"
            if self.preparation is None
            else self.preparation.poll(start_allowed=self.startup_finished and source is not None)
        )
        if self.opus is None:
            records["opus"] = self.publisher.missing("opus", "not_implemented")
        elif preparation != "READY":
            reason = self.preparation.reason or "opus_preparing"
            records["opus"] = self.publisher.missing("opus", reason)
            self.failure_seen |= preparation == "FAILED"
        else:
            self.opus.poll(source)
            if source is None or self.opus.source is not source:
                reason = "opus_blocked" if self.opus.state == "BLOCKED" else "wait_source"
                records["opus"] = self.publisher.missing("opus", reason)
            else:
                records["opus"] = self.publisher.record(
                    "opus",
                    list(self.opus.token),
                    self.opus.state,
                    self.opus.reason,
                    monotonic(),
                    snapshot=self.opus.snapshot,
                )
            self.failure_seen |= self.opus.failure_seen
        if self.fragment_trace is not None:
            if records["capture"]["state"] == "HEALTHY":
                self.fragment_trace.mark("capture_healthy")
            if records["opus"]["state"] == "ACTIVE":
                self.fragment_trace.mark("opus_active")
        status = {"published_at": monotonic(), "components": records}
        self.bridge.publish(status)
        # Video zuerst quittieren, damit der Core den ersten Bildpfad bevorzugt.
        video_start_allowed = self.startup_finished or self.audio_start_event is not None
        if video_start_allowed and records["h264"]["state"] == "OFF":
            self.video._source.worker.encoder.ack_off()
        if self.startup_finished and self.opus is not None and records["opus"]["state"] == "OFF":
            self.opus.ack_off()
        self.failure_seen |= (
            any(
                records[name]["state"]
                in ("FAILED", "BACKOFF", "BLOCKED", "EXHAUSTED", "RECOVERING")
                for name in ("camera", "motion", "capture", "vox", "h264")
            )
            or records["vox"]["reason"] == "vox_blocked"
        )
        return status

    def close(self):
        # Widerruf vor allen möglicherweise blockierenden nativen Operationen.
        if self.output is not None:
            self.output.close()
        self.bridge.disconnect()
        try:
            try:
                self.audio.request_stop()
            finally:
                self.video.close()
        finally:
            try:
                if self.opus is not None:
                    self.opus.close()
            finally:
                try:
                    self.audio.close()
                finally:
                    if self.preparation is not None:
                        self.preparation.close()


def run_components(
    config, stop, duration=None, *, ipc_socket, lab_fault=None, encoded_lab=False, webrtc_lab=False
):
    if encoded_lab and webrtc_lab:
        raise ValueError("Nur eine lokale Prüfsenke zulässig")
    if (encoded_lab or webrtc_lab) and lab_fault is not None:
        raise ValueError("Kodierter Labortest ohne Fehlerinjektion erforderlich")
    fault = None
    if lab_fault is not None:
        from babycam.media.lab_fault import LabFault

        fault = LabFault(lab_fault)
    runtime = ComponentRuntime(
        config,
        opus_prepare=fault.prepare if lab_fault == "preparation" else None,
        encoded_output=encoded_lab or webrtc_lab,
    )
    sink = None
    if encoded_lab:
        sink = LocalRuntimeSink(runtime.output)
    elif webrtc_lab:
        sink = RuntimeWebRtcLab(runtime.output)
    server = IpcServer(ipc_socket, runtime.bridge)
    deadline = None if duration is None else monotonic() + duration
    previous = None
    next_report = 0.0
    try:
        if stop.is_set():
            return 0
        runtime.start()
        if stop.is_set() or (deadline is not None and monotonic() >= deadline):
            return 1
        runtime.poll()
        if sink is not None:
            sink.start()
        server.start()
        while not stop.is_set() and (deadline is None or monotonic() < deadline):
            if server.failed.is_set():
                raise RuntimeError("IPC-v5-Server fehlgeschlagen")
            status = runtime.poll()
            if fault is not None:
                fault.poll(runtime, status)
            epoch, video, audio, link = runtime.bridge.desired()
            states = tuple(
                (name, value["state"], value["generation"], value["reason"])
                for name, value in status["components"].items()
            )
            signature = (epoch, video, audio, link, states)
            now = monotonic()
            if signature != previous or now >= next_report:
                LOG.info(
                    "v5_media ipc=%s epoch=%d video_grant=%s audio_grant=%s status=%s",
                    link,
                    epoch,
                    video,
                    audio,
                    json.dumps(status, separators=(",", ":"), allow_nan=False),
                )
                previous = signature
                next_report = now + 5.0
            stop.wait(0.05)
    finally:
        server.revoke()
        try:
            if sink is not None:
                sink.close()
        finally:
            try:
                runtime.close()
                LOG.info("v5_cleanup worker_finished=true cleanup_safe=true")
            finally:
                server.close()
    if fault is not None and not fault.injected:
        LOG.error("lab_v5_fault_not_injected target=%s", fault.target)
        return 2
    if sink is not None:
        LOG.info(
            "%s %s",
            "v5_webrtc_result" if webrtc_lab else "v5_encoded_result",
            json.dumps(sink.report(), separators=(",", ":")),
        )
        if not sink.passed():
            return 1
    return int(runtime.failure_seen or (fault is not None and fault.injected))
