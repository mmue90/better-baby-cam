"""Gemeinsame Ereignisentscheidung bei getrennten Medienfehlern."""

from dataclasses import dataclass

from babycam.core.event_manager import EventManager


@dataclass(frozen=True)
class DomainDecision:
    state: str
    event: str
    video_requested: bool
    audio_requested: bool
    hold_remaining: float = 0.0


def decide_domains(video, audio, *, now, hold_seconds, permitted):
    video_ok = video.state == "MONITORING"
    audio_ok = audio.state == "MONITORING"
    failed = video.state == "FAILED" or audio.state == "FAILED"
    if video.state == audio.state == "FAILED":
        return DomainDecision("FAILED", "UNAVAILABLE", False, False)
    if failed and (video_ok or audio_ok):
        return DomainDecision(
            "DEGRADED", "FALLBACK", permitted and video_ok, permitted and audio_ok
        )
    if not (video_ok and audio_ok):
        return DomainDecision("STARTING", "UNAVAILABLE", False, False)
    events = (video.last_motion_at, audio.last_event)
    last = max((value for value in events if value is not None), default=None)
    decision = EventManager(hold_seconds).decide(
        now=now,
        last_event_at=last,
        event_active=video.motion_active is True or audio.active is True,
        healthy=True,
        permitted=permitted,
    )
    return DomainDecision(
        "MONITORING",
        decision.state,
        decision.encoding_requested,
        decision.encoding_requested,
        decision.hold_remaining,
    )
