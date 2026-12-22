"""Core-Entscheidung für IPC v5; kein Netzwerk-READY und keine Hardwarezugriffe."""

import asyncio
import logging
from copy import deepcopy
from time import monotonic

from babycam.common.ipc import encode_message, read_message
from babycam.common.protocol import POLL_INTERVAL, STATUS_MAX_AGE, TIMEOUT
from babycam.common.protocol_v5 import (
    ANALYSES,
    CHANNELS,
    ENCODERS,
    FAULTS,
    VERSION,
    StatusHistory,
    available,
    current,
    encoder_token,
    fresh,
    request,
    token,
    validate_exchange_status,
    validate_response,
)
from babycam.core.event_manager import EventManager
from babycam.core.integration import IntegrationWindow
from babycam.core.ipc_client import IpcClient
from babycam.media.domain_policy import DomainDecision


class ComponentClient(IpcClient):
    def __init__(self, path):
        super().__init__(path, version=VERSION)

    async def exchange(self, video=None, audio=None):
        if self.writer is None:
            raise RuntimeError("IPC-v5 nicht verbunden")
        self.sequence += 1
        async with asyncio.timeout(TIMEOUT):
            self.writer.write(encode_message(request(self.sequence, video, audio)))
            await self.writer.drain()
            message = await read_message(self.reader, TIMEOUT)
        return validate_response(message, self.sequence, monotonic())


class ComponentState:
    def __init__(self, hold_seconds, *, video_first=False, independent=False):
        self.independent = independent
        self.video_first = video_first
        self._events = EventManager(hold_seconds)
        self.reset()

    def reset(self):
        self.status = None
        self._history = StatusHistory()
        self._degraded = False
        self._initial = True
        self._invalid = False
        self._recovered_at = None
        self._stop_until = None
        self._stop_generations = None

    def update(self, status, now):
        try:
            if self._invalid:
                raise ValueError("IPC-v5-Reconnect erforderlich")
            validate_exchange_status(status, now)
            if self.status is not None and status["epoch"] != self.status["epoch"]:
                raise ValueError("IPC-v5-Epochwechsel ohne Reconnect")
            self._history.update(status)
        except ValueError:
            self.status = None
            self._invalid = True
            raise
        self.status = deepcopy(status)
        self._track(now)

    def _health(self, now):
        status = self.status
        usable = tuple(available(status, channel, now) for channel in CHANNELS)
        records = status["components"]
        analyses = all(fresh(records[name], name, now) for name in ANALYSES)
        return usable, analyses

    def _starting(self, now):
        if not self._initial:
            return False
        if self.video_first and available(self.status, "video", now):
            # Geplanter später Audiostart darf den gesunden Videopfad nicht sperren.
            return False
        records = self.status["components"]

        def waiting(record):
            return record["state"] == "UNAVAILABLE" and record["reason"] in (
                "not_started",
                "wait_source",
                "camera_unavailable",
                "opus_preparing",
            )

        return any(
            n not in ENCODERS and (r["state"] == "STARTING" or waiting(r))
            for n, r in records.items()
        ) and all(
            0 <= now - r["observed_at"] <= 1.0
            and (r["state"] == "STARTING" or waiting(r) or fresh(r, n, now))
            for n, r in records.items()
        )

    def _normal_stop(self, now):
        """Nur eigener IDLE-Widerruf; keine Frische- oder Freigabeausnahme."""
        if self._stop_until is None:
            return False
        records = self.status["components"]
        valid = (
            now < self._stop_until
            and all(item["state"] not in (*FAULTS, "RECOVERING") for item in records.values())
            and all(
                records[name]["generation"] == generation
                for name, generation in self._stop_generations.items()
            )
        )
        complete = all(records[name]["state"] == "OFF" for name in ENCODERS)
        if not valid or (complete and all(fresh(r, n, now) for n, r in records.items())):
            self._stop_until = self._stop_generations = None
            return False
        return True

    def _preparing(self, now, usable, analyses):
        records = self.status["components"]
        opus = records["opus"]
        return (
            usable[0]
            and analyses
            and fresh(records["capture"], "capture", now)
            and opus["state"] == "UNAVAILABLE"
            and opus["reason"] == "opus_preparing"
            and 0 <= now - opus["observed_at"] <= STATUS_MAX_AGE
        )

    def _track(self, now):
        if not current(self.status, now):
            return
        if self._starting(now) or self._normal_stop(now):
            return
        self._initial = False
        usable, analyses = self._health(now)
        # Geplante Vorbereitung allein ist kein Recovery-Ereignis.
        if self._preparing(now, usable, analyses):
            return
        degraded = not all(usable) or not analyses
        if degraded:
            self._degraded = True
            self._recovered_at = None
        elif self._degraded:
            self._degraded = False
            self._recovered_at = now

    def decision(self, now, *, permitted, continuous=False, trigger=None):
        if not current(self.status, now):
            return DomainDecision("UNKNOWN", "UNAVAILABLE", False, False)
        if self._starting(now):
            return DomainDecision("STARTING", "UNAVAILABLE", False, False)
        if self._normal_stop(now):
            records = self.status["components"]
            healthy = all(fresh(r, n, now) for n, r in records.items() if n not in ENCODERS)
            # Stale Quellen/Analysen bleiben sichtbar; kein automatischer Neustart.
            return DomainDecision("MONITORING" if healthy else "DEGRADED", "STOPPING", False, False)
        usable, analyses = self._health(now)
        self._track(now)
        if not any(usable):
            return DomainDecision("FAILED", "UNAVAILABLE", False, False)
        preparing = self._preparing(now, usable, analyses)
        if (not all(usable) or not analyses) and not preparing:
            return DomainDecision("DEGRADED", "FALLBACK", *(permitted and ok for ok in usable))
        if continuous:
            # Expliziter lokaler Vergleichstest, keine Netzwerkautorisierung.
            return DomainDecision(
                "DEGRADED" if preparing else "MONITORING",
                "LAB_CONTINUOUS",
                permitted and usable[0],
                permitted and usable[1] and not preparing,
            )
        records = self.status["components"]
        last = max(
            (
                records[name]["last_event_at"]
                for name in ANALYSES
                if records[name]["last_event_at"] is not None
            ),
            default=None,
        )
        event = self._events.decide(
            now=now,
            last_event_at=last if trigger is None else max(last or 0, trigger),
            event_active=any(records[name]["active"] for name in ANALYSES),
            healthy=True,
            permitted=permitted,
        )
        remaining = (
            0
            if self._recovered_at is None
            else max(0, self._events.hold_seconds - (now - self._recovered_at))
        )
        state = "DEGRADED" if preparing else "MONITORING"
        if permitted and remaining > event.hold_remaining:
            return DomainDecision(state, "RECOVERY_HOLD", True, not preparing, remaining)
        return DomainDecision(
            state,
            event.state,
            event.encoding_requested,
            event.encoding_requested and not preparing,
            event.hold_remaining,
        )

    def isolation_lab_pass(self, now, *, no_motion=False, no_vox=False):
        # Nur Abschlusskriterium, keine Änderung von Grants oder DEGRADED-Status.
        if not (no_motion or no_vox) or not current(self.status, now):
            return False
        records = self.status["components"]
        for name, disabled in (("motion", no_motion), ("vox", no_vox)):
            record = records[name]
            if disabled:
                if not (
                    record["state"] == "UNAVAILABLE"
                    and record["reason"] == f"lab_{name}_disabled"
                    and 0 <= now - record["observed_at"] <= STATUS_MAX_AGE
                ):
                    return False
            elif not fresh(record, name, now):
                return False
        return all(available(self.status, channel, now) for channel in CHANNELS) and all(
            records[name]["state"] == "ACTIVE" for name in ENCODERS
        )

    def motionless_lab_pass(self, now):
        return self.isolation_lab_pass(now, no_motion=True)

    def requests(self, now, *, permitted, continuous=False, trigger=None):
        decision = self.decision(now, permitted=permitted, continuous=continuous, trigger=trigger)
        wanted = (decision.video_requested, decision.audio_requested)
        if not current(self.status, now):
            return None, None
        result = []
        for channel, enabled in zip(CHANNELS, wanted, strict=True):
            gen = encoder_token(self.status, channel)
            # Ein gesunder Status allein stellt keine OFF-Quittierung dar.
            ready = self.status["granted"][channel] or self.status["off_ready"][channel]
            result.append(gen if enabled and ready is not None and token(ready) == gen else None)
        records = self.status["components"]
        if decision.event == "IDLE" and any(self.status["granted"].values()):
            self._stop_until = now + STATUS_MAX_AGE
            self._stop_generations = {
                name: item["generation"] for name, item in records.items() if name not in ENCODERS
            }

        # Neue gemeinsame Zyklen beginnen mit Video. Audio wartet nur auf einen
        # verfügbaren Videopfad, nicht auf dessen Recovery. Bestehende Grants bleiben.
        video, audio = result
        if self.independent:
            return video, audio
        if (
            audio is not None
            and self.status["granted"]["audio"] is None
            and records["opus"]["state"] == "OFF"
            and wanted[0]
            and available(self.status, "video", now)
            and records["h264"]["state"] in ("OFF", "STARTING")
        ):
            audio = None
        # Bereits angelaufenes Audio nicht stoppen, wenn Video später verfügbar wird.
        # Ein neuer Videostart wartet aber auf einen laufenden Audio-STARTING-Zyklus.
        if (
            video is not None
            and self.status["granted"]["video"] is None
            and records["h264"]["state"] == "OFF"
            and audio is not None
            and records["opus"]["state"] == "STARTING"
        ):
            video = None
        return video, audio


async def run_core_v5(
    config,
    path,
    stop,
    duration=None,
    *,
    continuous=False,
    lab_no_motion=False,
    lab_no_vox=False,
    lab_reference_start=False,
):
    if continuous and (duration is None or not 0 < duration <= 205):
        raise ValueError("Kontinuierliches IPC-Labor benötigt eine begrenzte Laufzeit")
    if (lab_no_motion or lab_no_vox or lab_reference_start) and not continuous:
        raise ValueError("Analyse-Isolation nur im kontinuierlichen IPC-Labor")
    log = logging.getLogger("babycam.core")
    if lab_no_motion:
        log.warning("v5_core lab_no_motion=true; DEGRADED bleibt sichtbar")
    if lab_no_vox:
        log.warning("v5_core lab_no_vox=true; DEGRADED bleibt sichtbar")
    state = ComponentState(config.hold_seconds, video_first=lab_reference_start)
    window = IntegrationWindow() if continuous and not (lab_no_motion or lab_no_vox) else None
    client = ComponentClient(path)
    deadline = None if duration is None else monotonic() + duration
    previous = None
    next_report = 0.0
    retry = 0.5
    try:
        while not stop.is_set() and (deadline is None or monotonic() < deadline):
            try:
                if client.writer is None:
                    await client.connect()
                    state.reset()
                status = await client.exchange(
                    *state.requests(monotonic(), permitted=True, continuous=continuous)
                )
                now = monotonic()
                state.update(status, now)
                if window is not None:
                    window.observe(status, now)
                decision = state.decision(now, permitted=True, continuous=continuous)
                signature = (
                    status["epoch"],
                    decision.state,
                    decision.event,
                    status["granted"],
                    tuple(
                        (name, item["state"], item["generation"], item["reason"])
                        for name, item in status["components"].items()
                    ),
                )
                if signature != previous or now >= next_report:
                    log.info(
                        "v5_core ipc=CONNECTED epoch=%d media=%s event=%s "
                        "granted=%s hold_remaining=%.2f components=%s",
                        status["epoch"],
                        decision.state,
                        decision.event,
                        status["granted"],
                        decision.hold_remaining,
                        signature[-1],
                    )
                    previous = signature
                    next_report = now + 5.0
                retry = 0.5
                await asyncio.sleep(POLL_INTERVAL)
            except (OSError, EOFError, ValueError, TimeoutError, RecursionError):
                if window is not None:
                    window.interrupt("ipc")
                state.reset()
                await client.close()
                if previous != ("DISCONNECTED",):
                    log.warning("v5_core ipc=DISCONNECTED media=UNKNOWN; keine Freigabe")
                    previous = ("DISCONNECTED",)
                until = monotonic() + retry
                while not stop.is_set() and monotonic() < until:
                    if deadline is not None and monotonic() >= deadline:
                        break
                    await asyncio.sleep(0.05)
                retry = min(2.0, retry * 2)
        if window is not None:
            log.info(
                "I1 best_ms=%d breaks=%d last_reason=%s",
                window.best_ms,
                window.breaks,
                window.reason,
            )
        # DEGRADED bleibt ein sichtbarer Teilausfall. Nur der explizite
        # Vergleich darf bei exakt erwarteter Analyse-Abschaltung erfolgreich enden.
        if lab_no_motion or lab_no_vox:
            passed = state.isolation_lab_pass(
                monotonic(), no_motion=lab_no_motion, no_vox=lab_no_vox
            )
            if lab_no_motion:
                log.info("v5_core lab_no_motion_pass=%s", passed)
            if lab_no_vox:
                log.info("v5_core lab_no_vox_pass=%s", passed)
            return int(not passed)
        return int(
            state.decision(monotonic(), permitted=False, continuous=continuous).state
            != "MONITORING"
        )
    finally:
        state.reset()
        await client.close()
