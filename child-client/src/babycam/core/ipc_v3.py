"""IPC-v3-Core: getrennte Freigaben, Zustandsabgleich und Rückfallbetrieb."""

import asyncio
import logging
from time import monotonic

from babycam.common.ipc import encode_message, read_message
from babycam.common.protocol import POLL_INTERVAL, TIMEOUT
from babycam.common.protocol_v3 import VERSION, effective_paths, request, validate_response
from babycam.core.ipc_client import IpcClient
from babycam.media.domain_policy import DomainDecision, decide_domains

LOG = logging.getLogger(__name__)


class ResilientClient(IpcClient):
    def __init__(self, path):
        super().__init__(path, version=VERSION)

    async def exchange(self, video=False, audio=False):
        if self.writer is None:
            raise RuntimeError("IPC-v3 nicht verbunden")
        self.sequence += 1
        async with asyncio.timeout(TIMEOUT):
            self.writer.write(encode_message(request(self.sequence, video, audio)))
            await self.writer.drain()
            message = await read_message(self.reader, TIMEOUT)
        return validate_response(message, self.sequence, monotonic())


class ResilientState:
    def __init__(self, hold_seconds):
        self.hold_seconds = hold_seconds
        self.status = None

    def reset(self):
        self.status = None

    def update(self, status):
        old = self.status
        if old is not None:
            if status["published_at"] < old["published_at"]:
                raise ValueError("IPC-v3-Status rückläufig")
            for name, count, event in (
                ("video", "samples", "last_motion_at"),
                ("audio", "blocks", "last_event"),
            ):
                a, b = old[name], status[name]
                if (
                    a["generation"] != b["generation"]
                    or b["observed_at"] < a["observed_at"]
                    or b[count] < a[count]
                    or (a["state"] == "FAILED" and b["state"] != "FAILED")
                    or (a["state"] == "MONITORING" and b["state"] == "STARTING")
                    or (
                        a[event] is not None
                        and b["state"] == "MONITORING"
                        and (b[event] is None or b[event] < a[event])
                    )
                ):
                    raise ValueError("IPC-v3-Medienfortschritt rückläufig")
            v, w = old["video"], status["video"]
            if w["encoder_cycles"] < v["encoder_cycles"] or (
                w["encoder_cycles"] == v["encoder_cycles"]
                and w["encoder_frames"] < v["encoder_frames"]
            ):
                raise ValueError("IPC-v3-Encoderfortschritt rückläufig")
        self.status = status

    def decision(self, now):
        if self.status is None or not 0 <= now - self.status["published_at"] <= 1:
            return DomainDecision("UNKNOWN", "UNAVAILABLE", False, False)
        video, audio = effective_paths(self.status, now)
        return decide_domains(video, audio, now=now, hold_seconds=self.hold_seconds, permitted=True)


async def run_core_v3(config, path, stop, duration=None, *, recovery=False):
    if recovery:
        from babycam.core.ipc_v4 import RecoveryClient, RecoveryState

        state = RecoveryState(config.hold_seconds)
        client = RecoveryClient(path)
    else:
        state = ResilientState(config.hold_seconds)
        client = ResilientClient(path)
    deadline = None if duration is None else monotonic() + duration
    previous = None
    next_report = 0.0
    retry = 0.5
    failed = False
    try:
        while not stop.is_set() and (deadline is None or monotonic() < deadline):
            try:
                if client.writer is None:
                    await client.connect()
                    state.reset()
                decision = state.decision(monotonic())
                if recovery:
                    status = await client.exchange(
                        decision.video_requested, decision.audio_requested, *state.generations()
                    )
                else:
                    status = await client.exchange(
                        decision.video_requested, decision.audio_requested
                    )
                state.update(status)
                retry = 0.5
                now = monotonic()
                decision = state.decision(now)
                v, a = effective_paths(status, now)
                failed |= v.state == "FAILED" or a.state == "FAILED"
                if recovery:
                    failed |= v.generation > 1 or a.generation > 1
                current = (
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
                    decision.video_requested,
                    decision.audio_requested,
                )
                if recovery:
                    current += (v.generation, a.generation, v.recovery_phase, a.recovery_phase)
                if current != previous or now >= next_report:
                    LOG.info(
                        "ipc=CONNECTED media=%s event=%s video=%s video_reason=%s "
                        "audio=%s audio_reason=%s encoder=%s cycle=%d motion=%s sound=%s "
                        "video_requested=%s audio_requested=%s hold_remaining=%.2f "
                        "samples=%d frames=%d audio_blocks=%d",
                        *current[:12],
                        decision.hold_remaining,
                        v.samples,
                        v.encoder_frames,
                        a.blocks,
                    )
                    if recovery:
                        LOG.info(
                            "video_generation=%d audio_generation=%d video_recovery=%s "
                            "audio_recovery=%s video_retry_in=%s audio_retry_in=%s",
                            v.generation,
                            a.generation,
                            v.recovery_phase,
                            a.recovery_phase,
                            v.retry_in,
                            a.retry_in,
                        )
                    previous = current
                    next_report = now + 5
                await asyncio.sleep(POLL_INTERVAL)
            except (OSError, EOFError, ValueError, TimeoutError, RecursionError):
                state.reset()
                await client.close()
                if previous != ("DISCONNECTED",):
                    LOG.warning(
                        "ipc=DISCONNECTED media=UNKNOWN video=UNKNOWN audio=UNKNOWN; keine Freigabe"
                    )
                previous = ("DISCONNECTED",)
                until = monotonic() + retry
                while not stop.is_set() and monotonic() < until:
                    if deadline is not None and monotonic() >= deadline:
                        break
                    await asyncio.sleep(0.05)
                retry = min(2.0, retry * 2)
        return 0 if state.decision(monotonic()).state == "MONITORING" and not failed else 1
    finally:
        state.reset()
        await client.close()
