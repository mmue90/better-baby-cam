"""Expliziter lokaler R20-Labortest; keine IPC- oder Netzwerkfreigabe."""

import logging
from time import monotonic

from babycam.media.audio_domain import AudioDomain
from babycam.media.audio_worker import AudioWorker
from babycam.media.domain_policy import decide_domains
from babycam.media.video_domain import VideoDomain

LOG = logging.getLogger(__name__)


def run_resilient(
    config,
    stop,
    duration=None,
    *,
    fail_video_after=None,
    video_factory=VideoDomain,
    audio_factory=AudioWorker,
):
    video = video_factory(config)
    audio_health = AudioDomain(startup_timeout=config.startup_timeout)
    audio = audio_factory(config.sound, audio_health)
    started = monotonic()
    deadline = None if duration is None else started + duration
    inject_at = None if fail_video_after is None else started + fail_video_after
    previous = None
    next_report = 0.0
    failed = False
    result = 1
    try:
        # Keine Kameraöffnung im gemeinsamen Steuerthread.
        audio.start()
        video.start()
        while not stop.is_set():
            if inject_at is not None and monotonic() >= inject_at:
                LOG.warning("LABOR-FEHLERINJEKTION: Video-Domäne wird als defekt markiert")
                video.health.fail("lab_injected_video_fault")
                inject_at = None
            v = video.health.snapshot()
            a = audio_health.snapshot()
            now = monotonic()
            decision = decide_domains(
                v, a, now=now, hold_seconds=config.hold_seconds, permitted=not stop.is_set()
            )
            if a.state == "FAILED":
                audio.request_stop()
            if v.state == "FAILED":
                video.request_stop()
            failed |= a.state == "FAILED" or v.state == "FAILED"
            video.request(decision.video_requested and not stop.is_set())
            state = (
                decision.state,
                decision.event,
                v.state,
                v.reason,
                a.state,
                a.reason,
                v.encoder_state,
                v.encoder_cycles,
                v.motion_active,
                a.active,
            )
            if state != previous or now >= next_report:
                LOG.info(
                    "state=%s event=%s video=%s video_reason=%s audio=%s audio_reason=%s "
                    "encoder=%s cycle=%d motion=%s sound=%s "
                    "video_requested=%s audio_requested=%s hold_remaining=%.2f "
                    "samples=%d frames=%d video_max_gap_ms=%.1f encoder_max_gap_ms=%.3f "
                    "audio_blocks=%d audio_age=%s audio_max_gap_ms=%.1f clipped=%d",
                    *state,
                    decision.video_requested,
                    decision.audio_requested,
                    decision.hold_remaining,
                    v.samples,
                    v.encoder_frames,
                    v.max_gap * 1000,
                    v.encoder_max_gap_ms,
                    a.blocks,
                    a.age,
                    a.max_gap * 1000,
                    a.clipped,
                )
                previous = state
                next_report = now + 5
            if decision.state == "FAILED":
                break
            if deadline is not None and now >= deadline:
                result = 0 if decision.state == "MONITORING" and not failed else 1
                break
            stop.wait(0.05)
        else:
            result = (
                0 if previous is not None and previous[0] == "MONITORING" and not failed else 1
            )
    finally:
        # Beide Stopps zuerst anfordern; Aufräumen eines Pfads darf nicht den
        # Stopp des anderen Pfads verhindern. Bekannte Fehler nicht erneut werfen.
        video.request_stop()
        audio.request_stop()
        try:
            video.close()
        except Exception:
            failed = True
            LOG.exception("Video-Cleanup fehlgeschlagen")
        try:
            audio.close(raise_on_failure=False)
        except Exception:
            failed = True
            LOG.exception("Audio-Cleanup fehlgeschlagen")
        failed |= (
            video.failed.is_set()
            or audio.failed.is_set()
            or video.health.fault_reason is not None
            or audio_health.fault_reason is not None
        )
        v = video.health.snapshot()
        a = audio_health.snapshot()
        # Zeitbedingte Stale-Meldungen nach beabsichtigtem Stopp sind keine
        # neuen Betriebsfehler; vor dem Stopp beobachtete Fehler bleiben erhalten.
        LOG.info(
            "resilience_final encoder=%s cycles=%d frames=%d samples=%d audio_blocks=%d "
            "failure_seen=%s",
            v.encoder_state,
            v.encoder_cycles,
            v.encoder_frames,
            v.samples,
            a.blocks,
            failed,
        )
    return 1 if failed else result
