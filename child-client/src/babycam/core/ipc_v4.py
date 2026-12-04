"""Core-Logik für Recovery mit frischer, generationsgebundener Freigabe."""

import asyncio
from time import monotonic

from babycam.common.ipc import encode_message, read_message
from babycam.common.protocol import STATUS_MAX_AGE, TIMEOUT
from babycam.common.protocol_v3 import effective_paths
from babycam.common.protocol_v4 import VERSION, request, validate_response
from babycam.core.ipc_client import IpcClient
from babycam.media.domain_policy import DomainDecision
from babycam.media.recovery_policy import decide_recovery


class RecoveryClient(IpcClient):
    def __init__(self, path):
        super().__init__(path, version=VERSION)

    async def exchange(
        self, video=False, audio=False, video_generation=None, audio_generation=None
    ):
        if self.writer is None:
            raise RuntimeError("IPC-v4 nicht verbunden")
        self.sequence += 1
        async with asyncio.timeout(TIMEOUT):
            self.writer.write(
                encode_message(
                    request(self.sequence, video, audio, video_generation, audio_generation)
                )
            )
            await self.writer.drain()
            message = await read_message(self.reader, TIMEOUT)
        return validate_response(message, self.sequence, monotonic())


class RecoveryState:
    def __init__(self, hold_seconds):
        self.hold_seconds = hold_seconds
        self.status = None

    def reset(self):
        self.status = None

    def update(self, status):
        old = self.status
        if old is not None:
            if status["published_at"] < old["published_at"]:
                raise ValueError("IPC-v4-Status rückläufig")
            for name, count, event in (
                ("video", "samples", "last_motion_at"),
                ("audio", "blocks", "last_event"),
            ):
                a, b = old[name], status[name]
                if b["generation"] < a["generation"] or b["observed_at"] < a["observed_at"]:
                    raise ValueError("IPC-v4-Generation rückläufig")
                if b["generation"] != a["generation"]:
                    continue
                if (
                    b[count] < a[count]
                    or (a["state"] == "FAILED" and b["state"] != "FAILED")
                    or (a["state"] == "MONITORING" and b["state"] in ("STARTING", "RECOVERING"))
                    or (a["recovered_at"] is not None and b["recovered_at"] != a["recovered_at"])
                    or (
                        a[event] is not None
                        and b["state"] == "MONITORING"
                        and (b[event] is None or b[event] < a[event])
                    )
                ):
                    raise ValueError("IPC-v4-Fortschritt rückläufig")
                if name == "video" and (
                    b["encoder_cycles"] < a["encoder_cycles"]
                    or (
                        b["encoder_cycles"] == a["encoder_cycles"]
                        and b["encoder_frames"] < a["encoder_frames"]
                    )
                ):
                    raise ValueError("IPC-v4-Encoderfortschritt rückläufig")
        self.status = status

    def decision(self, now):
        if self.status is None or not 0 <= now - self.status["published_at"] <= STATUS_MAX_AGE:
            return DomainDecision("UNKNOWN", "UNAVAILABLE", False, False)
        video, audio = effective_paths(self.status, now)
        return decide_recovery(
            video, audio, now=now, hold_seconds=self.hold_seconds, permitted=True
        )

    def generations(self):
        if self.status is None:
            return None, None
        return self.status["video"]["generation"], self.status["audio"]["generation"]
