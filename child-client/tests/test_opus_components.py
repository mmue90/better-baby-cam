"""D8d: reale PCM- und IPC-Worker mit simuliertem Codec."""

import json
from collections import deque
from threading import Event
from time import monotonic
from types import SimpleNamespace

import pytest
from test_component_runtime import connect, poll, setup_runtime, wait

from babycam.core.ipc_v5 import ComponentState
from babycam.media.gst_opus import FRAME_NS, OpusPipelineError, PacketInfo


class Codec:
    def __init__(self, owner):
        self.owner = owner
        self.pending = deque()
        self.origin = None

    def start(self):
        self.owner.started += 1
        self.owner.live += 1
        assert self.owner.live == 1

    def push(self, block):
        if self.owner.fail:
            raise RuntimeError("simulierter Codecfehler")
        if self.owner.block:
            self.owner.entered.set()
            assert self.owner.release.wait(5)
        if self.origin is None:
            self.origin = block.pts_ns
        self.pending.append(PacketInfo(block.pts_ns - self.origin, FRAME_NS, 80))

    def pull(self):
        return self.pending.popleft() if self.pending else None

    def close(self):
        if self.owner.cleanup_fail:
            raise RuntimeError("simulierter NULL-Fehler")
        self.pending.clear()
        self.owner.live -= 1
        self.owner.closed += 1


class Codecs:
    def __init__(self):
        self.started = self.closed = self.live = 0
        self.fail = self.block = self.cleanup_fail = False
        self.entered, self.release = Event(), Event()

    def __call__(self):
        return Codec(self)


def ready_both(runtime, devices, epoch):
    def ready(records):
        if records["h264"]["state"] != "OFF" or records["opus"]["state"] != "OFF":
            return False
        response = runtime.bridge.exchange(epoch, (None, None))
        return all(value is not None for value in response["off_ready"].values())

    records = wait(runtime, devices, ready)
    return tuple(tuple(records[name]["generation"]) for name in ("h264", "opus"))


def both_active(runtime, devices, epoch, tokens):
    response = runtime.bridge.exchange(epoch, tokens)
    assert response["granted"] == {"video": list(tokens[0]), "audio": list(tokens[1])}
    return wait(runtime, devices, lambda r: r["h264"]["state"] == r["opus"]["state"] == "ACTIVE")


def test_d8d_both_encoders_and_fresh_tokens_after_reconnect():
    codecs = Codecs()
    runtime, devices, captures, _, _, _ = setup_runtime(opus_factory=codecs)
    try:
        poll(runtime, devices)
        epoch = connect(runtime)
        tokens = ready_both(runtime, devices, epoch)
        assert tokens == ((1, 1), (1, 1))
        assert codecs.started == 0
        first = both_active(runtime, devices, epoch, tokens)
        assert first["opus"]["count"] > 0
        runtime.bridge.disconnect(epoch)
        second = connect(runtime)
        new = ready_both(runtime, devices, second)
        assert new == ((1, 2), (1, 2))
        assert codecs.live == devices.encoder_live == 0
        assert runtime.bridge.exchange(second, tokens)["granted"] == {
            "video": None,
            "audio": None,
        }
        new = ready_both(runtime, devices, second)
        both_active(runtime, devices, second, new)
        assert codecs.started == 2 and captures.opened == devices.opened == 1
    finally:
        runtime.close()
    assert codecs.live == captures.live == devices.live == 0
    assert codecs.closed == 2


def test_d8d_initial_warmup_and_idle_without_events():
    codecs = Codecs()
    runtime, devices, _, motion, vox, _ = setup_runtime(opus_factory=codecs)
    # Der Motion-Double liefert normalerweise True; nur hier Ruhe simulieren.
    motion.update = lambda pixels, received: SimpleNamespace(initialized=True, active=False)
    vox.active = False
    state = ComponentState(30)
    try:
        poll(runtime, devices, frames=False)
        epoch = connect(runtime)
        state.update(runtime.bridge.exchange(epoch, (None, None)), monotonic())
        assert state.decision(monotonic(), permitted=True).state == "STARTING"
        ready_both(runtime, devices, epoch)
        state.update(runtime.bridge.exchange(epoch, (None, None)), monotonic())
        assert state.decision(monotonic(), permitted=True).event == "IDLE"
        assert state.requests(monotonic(), permitted=True) == (None, None)
        assert codecs.started == devices.encoder_started == 0
    finally:
        runtime.close()


def test_d8d_opus_failure_preserves_video_capture_and_vox():
    codecs = Codecs()
    runtime, devices, captures, _, _, clock = setup_runtime(opus_factory=codecs)
    try:
        poll(runtime, devices)
        epoch = connect(runtime)
        video, audio = ready_both(runtime, devices, epoch)
        both_active(runtime, devices, epoch, (video, audio))
        codecs.fail = True
        failed = wait(runtime, devices, lambda r: r["opus"]["state"] == "BACKOFF")
        assert failed["h264"]["state"] == "ACTIVE"
        assert failed["capture"]["state"] == failed["vox"]["state"] == "HEALTHY"
        assert runtime.bridge.desired()[1:3] == (video, None)
        codecs.fail = False
        clock.now += 1.01
        ready = wait(runtime, devices, lambda r: r["opus"]["state"] == "OFF")
        assert ready["opus"]["generation"] == [1, 2]
        assert codecs.started == 1
        runtime.bridge.exchange(epoch, (video, (1, 2)))
        recovered = wait(runtime, devices, lambda r: r["opus"]["state"] == "ACTIVE")
        assert recovered["h264"]["generation"] == list(video)
        assert captures.opened == devices.encoder_started == 1
        assert codecs.started == 2
    finally:
        runtime.close()


def test_d8d_blocked_opus_queue_keeps_other_workers_and_latches():
    codecs = Codecs()
    runtime, devices, captures, _, _, clock = setup_runtime(opus_factory=codecs)
    try:
        poll(runtime, devices)
        epoch = connect(runtime)
        tokens = ready_both(runtime, devices, epoch)
        both_active(runtime, devices, epoch, tokens)
        codecs.block = True
        wait(runtime, devices, lambda r: codecs.entered.is_set())
        # Der Opus-Worker ist in push blockiert, Supervisor erkennt den Fortschrittsausfall.
        failed = wait(runtime, devices, lambda r: r["opus"]["state"] == "BACKOFF")
        assert failed["h264"]["state"] == "ACTIVE"
        assert failed["capture"]["state"] == failed["vox"]["state"] == "HEALTHY"
        clock.now += 6.1
        blocked = wait(runtime, devices, lambda r: r["opus"]["state"] == "BLOCKED")
        codecs.block = False
        codecs.release.set()
        wait(runtime, devices, lambda r: r["capture"]["count"] > blocked["capture"]["count"] + 4)
        assert poll(runtime, devices)["components"]["opus"]["state"] == "BLOCKED"
        assert captures.opened == devices.encoder_started == codecs.started == 1
    finally:
        codecs.release.set()
        runtime.close()


def test_d8d_audio_grant_consumed_before_worker_start():
    codecs = Codecs()
    runtime, devices, _, _, _, _ = setup_runtime(opus_factory=codecs)
    try:
        poll(runtime, devices)
        epoch = connect(runtime)
        _, audio = ready_both(runtime, devices, epoch)
        runtime.bridge.exchange(epoch, (None, audio))
        runtime.bridge.exchange(epoch, (None, None))
        new = ready_both(runtime, devices, epoch)
        assert new[1] == (1, 2)
        assert codecs.started == 0
    finally:
        runtime.close()


def test_d8d_native_cleanup_failure_is_not_safe():
    codecs = Codecs()
    runtime, devices, _, _, _, _ = setup_runtime(opus_factory=codecs)
    try:
        poll(runtime, devices)
        epoch = connect(runtime)
        tokens = ready_both(runtime, devices, epoch)
        both_active(runtime, devices, epoch, tokens)
        codecs.cleanup_fail = True
        runtime.bridge.exchange(epoch, (tokens[0], None))
        blocked = wait(runtime, devices, lambda r: r["opus"]["state"] == "BLOCKED")
        assert blocked["capture"]["state"] == "HEALTHY"
        assert blocked["h264"]["state"] == "ACTIVE"
        assert codecs.started == 1
    finally:
        with pytest.raises(RuntimeError, match="Cleanup"):
            runtime.close()


def test_d8d_exhaustion_waits_for_confirmed_cleanup():
    codecs = Codecs()
    runtime, devices, _, _, _, _ = setup_runtime(opus_factory=codecs)
    try:
        poll(runtime, devices)
        epoch = connect(runtime)
        tokens = ready_both(runtime, devices, epoch)
        both_active(runtime, devices, epoch, tokens)
        runtime.opus.retries = 5
        codecs.fail = codecs.cleanup_fail = True
        wait(runtime, devices, lambda r: r["opus"]["state"] == "BACKOFF")
        blocked = wait(runtime, devices, lambda r: r["opus"]["state"] == "BLOCKED")
        assert blocked["h264"]["state"] == "ACTIVE"
        assert codecs.started == 1
    finally:
        with pytest.raises(RuntimeError, match="Cleanup"):
            runtime.close()


def test_diagnostic_error_code_and_cycle_summary_without_private_text(caplog):
    class FaultCodec(Codec):
        def push(self, block):
            if self.owner.fail:
                raise OpusPipelineError(
                    "opus_appsrc_full", "private diagnostic text", appsrc_level=2
                )
            super().push(block)

    class FaultCodecs(Codecs):
        def __call__(self):
            return FaultCodec(self)

    codecs = FaultCodecs()
    runtime, devices, _, _, _, _ = setup_runtime(opus_factory=codecs)
    caplog.set_level("INFO", logger="babycam.media.opus_components")
    try:
        poll(runtime, devices)
        epoch = connect(runtime)
        tokens = ready_both(runtime, devices, epoch)
        both_active(runtime, devices, epoch, tokens)
        codecs.fail = True
        failed = wait(runtime, devices, lambda r: r["opus"]["state"] == "BACKOFF")
        assert failed["opus"]["reason"] == "opus_appsrc_full"
        assert failed["h264"]["state"] == "ACTIVE"
    finally:
        runtime.close()
    summaries = [
        json.loads(item.message.split(" data=", 1)[1])
        for item in caplog.records
        if item.message.startswith("opus_diagnostics generation=")
    ]
    assert len(summaries) == 1
    summary = summaries[0]
    assert summary["reason"] == "opus_appsrc_full"
    assert summary["stage"] == "push"
    assert summary["details"] == {"appsrc_level": 2}
    assert summary["push_calls"] == summary["push_ok"] + 1
    assert summary["accepted_packets"] > 0
    assert summary["pcm_peak_blocks"] >= 1
    assert summary["push_max_ms"] >= 0
    assert "private diagnostic text" not in caplog.text


def test_preparation_pending_allows_video_event_before_opus():
    codecs = Codecs()
    entered, release = Event(), Event()

    def prepare():
        entered.set()
        release.wait(5)

    runtime, devices, captures, _, _, _ = setup_runtime(opus_factory=codecs, opus_prepare=prepare)
    core = ComponentState(30)
    try:
        poll(runtime, devices)
        epoch = connect(runtime)
        pending = wait(
            runtime, devices, lambda r: entered.is_set() and r["vox"]["state"] == "HEALTHY"
        )
        assert pending["opus"]["state"] == "UNAVAILABLE"
        assert pending["opus"]["reason"] == "opus_preparing"
        response = runtime.bridge.exchange(epoch, (None, None))
        core.update(response, monotonic())
        # Der Motion-Double meldet ein Ereignis, während die Vorbereitung noch läuft.
        assert core.requests(monotonic(), permitted=True) == ((1, 1), None)
        response = runtime.bridge.exchange(epoch, ((1, 1), None))
        core.update(response, monotonic())
        active = wait(runtime, devices, lambda r: r["h264"]["state"] == "ACTIVE")
        assert active["opus"]["reason"] == "opus_preparing"
        assert codecs.started == 0
        assert captures.opened == 1
        release.set()
        wait(runtime, devices, lambda r: r["opus"]["state"] == "OFF")
        response = runtime.bridge.exchange(epoch, ((1, 1), None))
        core.update(response, monotonic())
        assert core.requests(monotonic(), permitted=True) == ((1, 1), (1, 1))
        both_active(runtime, devices, epoch, ((1, 1), (1, 1)))
        assert devices.encoder_started == codecs.started == 1
    finally:
        release.set()
        runtime.close()


def test_preparation_error_keeps_video_available_without_audio_grant():
    codecs = Codecs()

    def prepare():
        raise RuntimeError("private")

    runtime, devices, _, _, _, _ = setup_runtime(opus_factory=codecs, opus_prepare=prepare)
    try:
        poll(runtime, devices)
        epoch = connect(runtime)
        failed = wait(runtime, devices, lambda r: r["opus"]["reason"] == "opus_prepare_failed")
        assert failed["vox"]["state"] == failed["capture"]["state"] == "HEALTHY"
        assert failed["opus"]["generation"] is None
        response = runtime.bridge.exchange(epoch, (None, None))
        core = ComponentState(30)
        core.update(response, monotonic())
        assert core.decision(monotonic(), permitted=True).event == "FALLBACK"
        assert core.requests(monotonic(), permitted=True) == ((1, 1), None)
        response = runtime.bridge.exchange(epoch, ((1, 1), (1, 1)))
        assert response["granted"]["audio"] is None
        wait(runtime, devices, lambda r: r["h264"]["state"] == "ACTIVE")
        assert codecs.started == 0 and runtime.failure_seen
    finally:
        runtime.close()
