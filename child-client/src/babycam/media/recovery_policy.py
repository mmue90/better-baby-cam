"""Rückfall bleibt während des Wiederanlaufs und der anschließenden Haltezeit aktiv."""

from babycam.media.domain_policy import DomainDecision, decide_domains


def decide_recovery(video, audio, *, now, hold_seconds, permitted):
    v_ok, a_ok = video.state == "MONITORING", audio.state == "MONITORING"
    unavailable = {"FAILED", "RECOVERING"}
    if video.state in unavailable or audio.state in unavailable:
        if v_ok or a_ok:
            return DomainDecision("DEGRADED", "FALLBACK", permitted and v_ok, permitted and a_ok)
        if "STARTING" not in (video.state, audio.state):
            return DomainDecision("FAILED", "UNAVAILABLE", False, False)
    decision = decide_domains(
        video, audio, now=now, hold_seconds=hold_seconds, permitted=permitted
    )
    if v_ok and a_ok and permitted:
        latest = max(
            (p.recovered_at for p in (video, audio) if p.recovered_at is not None),
            default=None,
        )
        remaining = 0 if latest is None else max(0, hold_seconds - (now - latest))
        if remaining > decision.hold_remaining:
            return DomainDecision("MONITORING", "RECOVERY_HOLD", True, True, remaining)
    return decision
