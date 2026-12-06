"""Unabhängige Recovery im lokalen IPC-v4-Labor, ohne Medienübertragung."""

import logging
from dataclasses import replace
from functools import partial
from time import monotonic

from babycam.common.protocol_v3 import effective_paths
from babycam.common.protocol_v4 import pack_status
from babycam.media.audio import AlsaCapture
from babycam.media.audio_domain import AudioDomain
from babycam.media.audio_worker import AudioWorker
from babycam.media.diagnostics import (
    DEFAULT_START_ORDER,
    ResourceSampler,
    emit,
    path_metrics,
    start_paths,
)
from babycam.media.ipc_server import IpcServer
from babycam.media.ipc_v4_bridge import RecoveryBridge, VideoGenerationGate
from babycam.media.recovery import RecoveryPath
from babycam.media.recovery_policy import decide_recovery
from babycam.media.video_domain import VideoDomain

LOG = logging.getLogger(__name__)


def run_recovery(
    config,
    stop,
    duration=None,
    *,
    ipc_socket,
    fail_video_after=None,
    fail_audio_after=None,
    video_factory=VideoDomain,
    audio_factory=AudioWorker,
    diagnostics=False,
    start_order=DEFAULT_START_ORDER,
    audio_buffer_ms=80,
):
    if audio_buffer_ms != 80 and audio_factory is not AudioWorker:
        raise ValueError("Puffervergleich erfordert die echte ALSA-Quelle")
    if audio_buffer_ms != 80:
        audio_factory = partial(
            AudioWorker, source_factory=partial(AlsaCapture, buffer_ms=audio_buffer_ms)
        )
    bridge = RecoveryBridge()
    server = IpcServer(ipc_socket, bridge)

    def make_video(generation):
        worker = video_factory(config)
        worker.bind_ipc(VideoGenerationGate(bridge, generation))
        return worker, worker.health

    def make_audio(generation):
        health = AudioDomain(startup_timeout=config.startup_timeout)
        return audio_factory(config.sound, health), health

    callback = path_metrics if diagnostics else None
    video = RecoveryPath("video", make_video, on_generation_end=callback)
    audio = RecoveryPath("audio", make_audio, on_generation_end=callback)
    paths = (video, audio)
    started = monotonic()
    deadline = None if duration is None else started + duration
    injections = [
        (path, started + delay)
        for path, delay in ((video, fail_video_after), (audio, fail_audio_after))
        if delay is not None
    ]

    def inject_due(now, *, video_only=False):
        for path, at in injections[:]:
            if now >= at and (not video_only or path is video):
                LOG.warning("LABOR-FEHLERINJEKTION path=%s", path.name)
                path.inject_fault(f"lab_injected_{path.name}_fault")
                injections.remove((path, at))

    failed = False
    result = 1
    previous = None
    next_report = 0.0
    next_diagnostics = 0.0
    sampler = ResourceSampler() if diagnostics else None
    try:
        if sampler is not None:
            emit(
                "settings",
                start_order=start_order,
                audio_buffer_ms=audio_buffer_ms,
                audio_start_timeout_s=config.audio_start_timeout,
                period_ms=20,
                sample_rate=48000,
                threshold_dbfs=config.sound.absolute_dbfs,
                hold_seconds=config.hold_seconds,
                duration_s=duration,
            )
            sampler.start()
        if not start_paths(
            audio,
            video,
            stop,
            start_order,
            timeout=config.audio_start_timeout,
            deadline=deadline,
            before_video_poll=lambda now: inject_due(now, video_only=True),
        ):
            return 1
        bridge.publish(video.poll(), audio.poll())
        server.start()
        while not stop.is_set():
            now = monotonic()
            inject_due(now)
            v, a = video.poll(), audio.poll()
            failed |= video.failure_seen or audio.failure_seen
            if server.failed.is_set():
                raise RuntimeError("IPC-v4-Server ausgefallen")
            bridge.publish(v, a)
            epoch, vg, ag, link = bridge.desired()
            # Statusentscheidung im Media dient nur der Diagnose, niemals der Freigabe.
            now = monotonic()
            vs, aa = effective_paths(pack_status(v, a, now), now)
            decision = decide_recovery(
                vs, aa, now=now, hold_seconds=config.hold_seconds, permitted=False
            )
            decision = replace(
                decision,
                event="IPC_GRANTED" if vg or ag else "IPC_IDLE",
                video_requested=vg,
                audio_requested=ag,
            )
            current = (
                decision.state,
                link,
                epoch,
                vs.state,
                vs.reason,
                v.generation,
                v.recovery_phase,
                aa.state,
                aa.reason,
                a.generation,
                a.recovery_phase,
                vs.encoder_state,
                vs.encoder_cycles,
                vs.motion_active,
                aa.active,
                vg,
                ag,
            )
            if current != previous or now >= next_report:
                LOG.info(
                    "media=%s ipc=%s epoch=%d video=%s video_reason=%s video_generation=%d "
                    "video_recovery=%s audio=%s audio_reason=%s audio_generation=%d "
                    "audio_recovery=%s encoder=%s cycle=%d motion=%s sound=%s "
                    "video_requested=%s audio_requested=%s samples=%d frames=%d audio_blocks=%d "
                    "video_retry_in=%s audio_retry_in=%s",
                    *current,
                    vs.samples,
                    vs.encoder_frames,
                    aa.blocks,
                    v.retry_in,
                    a.retry_in,
                )
                previous = current
                next_report = now + 5
            if diagnostics and now >= next_diagnostics:
                for path in paths:
                    path_metrics(path, "periodic")
                next_diagnostics = now + 1
            result = (
                0 if decision.state == "MONITORING" and link == "CONNECTED" and not failed else 1
            )
            if deadline is not None and now >= deadline:
                break
            stop.wait(0.05)
    finally:
        server.revoke()
        for path in paths:
            path.request_stop()
        try:
            server.close()
        except Exception:
            failed = True
            LOG.exception("IPC-v4-Cleanup fehlgeschlagen")
        for path in paths:
            try:
                path.close()
            except Exception:
                failed = True
                LOG.exception("Recovery-Cleanup fehlgeschlagen: %s", path.name)
            if path.health is not None:
                failed |= path.failure_seen or path.health.fault_reason is not None
                if diagnostics:
                    path_metrics(path, "final")
        if sampler is not None:
            sampler.close()
        if video.health is not None and audio.health is not None:
            v, a = video.health.snapshot(), audio.health.snapshot()
            LOG.info(
                "recovery_final video_generation=%d audio_generation=%d encoder=%s "
                "cycles=%d frames=%d samples=%d audio_blocks=%d failure_seen=%s",
                video.generation,
                audio.generation,
                v.encoder_state,
                v.encoder_cycles,
                v.encoder_frames,
                v.samples,
                a.blocks,
                failed,
            )
    return 1 if failed else result
