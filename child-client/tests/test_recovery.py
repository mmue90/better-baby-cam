"""Recovery-Backoff, Cleanup-Barriere und generationsgebundene IPC-Freigaben."""

from dataclasses import replace
from threading import Event
from types import SimpleNamespace

import pytest

from babycam.common.protocol_v4 import pack_status, request, validate_request, validate_status
from babycam.core.ipc_v4 import RecoveryState
from babycam.media.audio_domain import AudioSnapshot
from babycam.media.ipc_v4_bridge import RecoveryBridge, VideoGenerationGate
from babycam.media.media_health import HealthSnapshot
from babycam.media.recovery import BACKOFF, PathReport, RecoveryPath


class FakeHealth:
    def __init__(self):
        self.current = AudioSnapshot("STARTING", None, None, None, None, 0, 0, 0)

    def snapshot(self):
        return self.current

    def fail(self, reason):
        self.current = replace(self.current, state="FAILED", reason=reason, active=None)

    def healthy(self):
        self.current = AudioSnapshot("MONITORING", None, False, None, 0, 101, 0.02, 0)


class FakeWorker:
    def __init__(self, *, auto_finish=True, safe=True):
        self.finished = False
        self.cleanup_safe = Event()
        self.auto_finish = auto_finish
        self.safe = safe
        self.stopped = False

    def start(self):
        pass

    def request_stop(self):
        self.stopped = True
        if self.auto_finish:
            self.finished = True
            if self.safe:
                self.cleanup_safe.set()

    def close(self, **kwargs):
        self.request_stop()


def make_path(*, auto_finish=True, safe=True):
    clock = SimpleNamespace(now=10.0)
    instances = []

    def factory(generation):
        worker, health = FakeWorker(auto_finish=auto_finish, safe=safe), FakeHealth()
        instances.append((generation, worker, health))
        return worker, health

    path = RecoveryPath("audio", factory, clock=lambda: clock.now)
    path.start()
    return path, clock, instances


def test_recovery_waits_for_cleanup_and_fresh_initialization():
    path, clock, instances = make_path(auto_finish=False)
    path.health.healthy()
    assert path.poll().recovery_phase == "HEALTHY"
    path.inject_fault("alsa_eof")
    assert path.poll().recovery_phase == "BACKOFF"
    clock.now += 2
    assert path.poll().generation == 1
    assert instances[0][1].stopped
    path.worker.cleanup_safe.set()
    path.worker.finished = True
    restarted = path.poll()
    assert restarted.generation == 2
    assert restarted.snapshot.state == "RECOVERING"
    assert restarted.snapshot.reason == "alsa_eof"
    assert restarted.snapshot.blocks == 0
    assert restarted.recovered_at is None
    clock.now += 1
    path.health.healthy()
    recovered = path.poll()
    assert recovered.recovery_phase == "HEALTHY"
    assert recovered.recovered_at == clock.now
    assert recovered.retry_count == 1
    clock.now += 60
    assert path.poll().retry_count == 0
    assert path.failure_seen


@pytest.mark.parametrize("auto_finish", [False, True])
def test_unconfirmed_cleanup_blocks_reopen(auto_finish):
    path, clock, instances = make_path(auto_finish=auto_finish, safe=False)
    path.inject_fault("source_error")
    path.poll()
    clock.now += 6
    assert path.poll().recovery_phase == "BLOCKED"
    path.worker.finished = True
    path.worker.cleanup_safe.set()
    clock.now += 100
    assert path.poll().generation == 1
    assert len(instances) == 1


def test_backoff_budget_exhausted_without_busy_loop():
    path, clock, instances = make_path()
    for attempt, delay in enumerate(BACKOFF):
        path.inject_fault("persistent_fault")
        report = path.poll()
        assert report.retry_in == pytest.approx(delay, abs=1e-9)
        clock.now += delay - 0.01
        assert path.poll().generation == attempt + 1
        clock.now += 0.02
        assert path.poll().generation == attempt + 2
    path.inject_fault("persistent_fault")
    assert path.poll().recovery_phase == "EXHAUSTED"
    clock.now += 100
    assert path.poll().generation == 6
    assert len(instances) == 6


def test_stop_prevents_new_attempt():
    path, clock, instances = make_path()
    path.inject_fault("source_error")
    path.poll()
    path.request_stop()
    clock.now += 30
    assert path.poll().generation == 1
    assert len(instances) == 1


def report(name, now=10.0, *, generation=1, state="MONITORING", recovered_at=None):
    if name == "video":
        snapshot = HealthSnapshot("MONITORING", None, 0.01, 0.02, True, False, 120, 0.1)
        if state != "MONITORING":
            snapshot = replace(snapshot, state=state, reason="fault", motion_active=None)
    else:
        snapshot = AudioSnapshot("MONITORING", None, False, None, 0.01, 600, 0.02, 0)
        if state != "MONITORING":
            snapshot = replace(snapshot, state=state, reason="fault", active=None)
    phase = {"MONITORING": "HEALTHY", "RECOVERING": "RESTARTING", "FAILED": "BACKOFF"}[state]
    return PathReport(
        snapshot,
        now,
        generation,
        phase,
        generation - 1,
        1 if state == "FAILED" else None,
        recovered_at,
    )


@pytest.mark.parametrize(
    "change",
    [
        {"version": 3},
        {"video_generation": 1},
        {"audio_generation": True},
        {"video_requested": True},
        {"audio_requested": 0},
        {"extra": 0},
    ],
)
def test_first_request_strict(change):
    with pytest.raises(ValueError):
        validate_request({**request(1), **change}, 1)


def test_requests_require_generation_for_enabled_path():
    assert validate_request(request(1), 1) == ((None, False), (None, False))
    assert validate_request(request(2, True, False, 3, 1), 2) == ((3, True), (1, False))
    with pytest.raises(ValueError):
        validate_request(request(2, True), 2)


@pytest.mark.parametrize(
    "change",
    [
        {"generation": True},
        {"generation": 2},
        {"retry_count": 1},
        {"retry_in": 3},
        {"recovery_phase": "BACKOFF"},
        {"recovered_at": 11},
    ],
)
def test_invalid_recovery_metadata(change):
    status = pack_status(report("video"), report("audio"), 10)
    status["audio"].update(change)
    with pytest.raises(ValueError):
        validate_status(status, 10)


def test_recovering_path_does_not_block_healthy_and_hold_after_recovery():
    state = RecoveryState(30)
    v = report("video")
    a = report("audio", generation=2, state="RECOVERING")
    state.update(validate_status(pack_status(v, a, 10), 10))
    decision = state.decision(10)
    assert decision.state == "DEGRADED"
    assert (decision.video_requested, decision.audio_requested) == (True, False)
    a = report("audio", generation=2, recovered_at=10)
    state.update(validate_status(pack_status(v, a, 10), 10))
    assert state.decision(10).event == "RECOVERY_HOLD"
    assert state.decision(10).hold_remaining == 30
    v = report("video", 40.1)
    a = report("audio", 40.1, generation=2, recovered_at=10)
    state.update(validate_status(pack_status(v, a, 40.1), 40.1))
    assert state.decision(40.1).event == "IDLE"


def test_core_allows_new_generation_but_not_rollback_or_same_generation_revival():
    state = RecoveryState(30)
    v, a = report("video"), report("audio", state="FAILED")
    state.update(pack_status(v, a, 10))
    with pytest.raises(ValueError):
        state.update(pack_status(v, report("audio"), 10))
    fresh = report("audio", generation=2, recovered_at=10)
    state.update(pack_status(v, replace(fresh, snapshot=replace(fresh.snapshot, blocks=101)), 10))
    with pytest.raises(ValueError):
        state.update(pack_status(v, a, 10))


@pytest.mark.parametrize("failed_name", ["video", "audio"])
def test_bridge_recovery_revokes_only_changed_generation(failed_name):
    clock = SimpleNamespace(now=10.0)
    bridge = RecoveryBridge(lambda: clock.now)
    v, a = report("video"), report("audio")
    bridge.publish(v, a)
    epoch = bridge.connect()
    bridge.exchange(epoch, ((None, False), (None, False)))
    old = VideoGenerationGate(bridge, 1)
    old.ack_video_off(old.desired()[0])
    bridge.exchange(epoch, ((1, True), (1, True)))
    assert bridge.desired()[1:3] == (True, True)
    failed = report(failed_name, state="FAILED")
    bridge.publish(failed if failed_name == "video" else v, failed if failed_name == "audio" else a)
    expected = (failed_name != "video", failed_name != "audio")
    assert bridge.desired()[1:3] == expected
    recovering = report(failed_name, generation=2, state="RECOVERING")
    bridge.publish(
        recovering if failed_name == "video" else v, recovering if failed_name == "audio" else a
    )
    bridge.exchange(epoch, ((1, True), (1, True)))
    assert bridge.desired()[1:3] == expected
    recovered = report(failed_name, generation=2, recovered_at=10)
    bridge.publish(
        recovered if failed_name == "video" else v, recovered if failed_name == "audio" else a
    )
    old.ack_video_off(old.desired()[0])
    bridge.exchange(epoch, ((1, True), (1, True)))
    assert bridge.desired()[1:3] == expected
    current = (
        (2 if failed_name == "video" else 1, True),
        (2 if failed_name == "audio" else 1, True),
    )
    bridge.exchange(epoch, current)
    if failed_name == "video":
        assert bridge.desired()[1:3] == expected
        gate = VideoGenerationGate(bridge, 2)
        gate.ack_video_off(gate.desired()[0])
        bridge.exchange(epoch, current)
    assert bridge.desired()[1:3] == (True, True)
    bridge.disconnect(epoch)
    assert bridge.desired()[1:3] == (False, False)


def test_lease_expiry_even_during_recovery():
    clock = SimpleNamespace(now=10.0)
    bridge = RecoveryBridge(lambda: clock.now)
    bridge.publish(report("video"), report("audio", state="FAILED"))
    epoch = bridge.connect()
    bridge.exchange(epoch, ((None, False), (None, False)))
    gate = VideoGenerationGate(bridge, 1)
    gate.ack_video_off(gate.desired()[0])
    bridge.exchange(epoch, ((1, True), (1, False)))
    for step in range(1, 31):
        clock.now = 10 + step / 10
        bridge.publish(
            report("video", clock.now),
            report("audio", clock.now, generation=2, state="RECOVERING"),
        )
    assert bridge.desired() == (epoch, False, False, "EXPIRED")
    with pytest.raises(ValueError):
        bridge.exchange(epoch, ((1, True), (2, False)))


def test_explicit_recovery_cli(tmp_path, monkeypatch):
    from babycam.core.main import main as core_main
    from babycam.media.main import main as media_main

    config = tmp_path / "config.yaml"
    config.write_text("config_version: 1\n", encoding="utf-8")
    calls = []

    def media(
        config,
        stop,
        duration,
        *,
        ipc_socket,
        fail_video_after,
        fail_audio_after,
        diagnostics,
        start_order,
        audio_buffer_ms,
    ):
        calls.append(("media", ipc_socket, fail_video_after, fail_audio_after))
        assert not diagnostics
        assert start_order == "dynamic"
        assert audio_buffer_ms == 80
        return 0

    async def core(config, path, stop, duration, *, recovery):
        calls.append(("core", path, recovery))
        return 0

    monkeypatch.setattr("babycam.media.recovery_runtime.run_recovery", media)
    monkeypatch.setattr("babycam.core.ipc_v3.run_core_v3", core)
    args = ["--config", str(config), "--ipc-socket", "/tmp/media.sock"]
    assert media_main(args + ["--lab-recovery", "--lab-fail-audio-after", "5"]) == 0
    assert core_main(args + ["--lab-recovery"]) == 0
    assert calls == [("media", "/tmp/media.sock", None, 5), ("core", "/tmp/media.sock", True)]
    for extra in (
        ["--lab-ipc-v3", "--lab-fail-audio-after", "5"],
        ["--lab-recovery", "--lab-fail-audio-after", "0"],
        ["--lab-recovery", "--lab-fail-audio-after", "4"],
        ["--lab-recovery", "--lab-fail-audio-after", "1.5"],
        ["--lab-recovery", "--duration", "5", "--lab-fail-audio-after", "6"],
    ):
        with pytest.raises(SystemExit) as exc:
            media_main(args + extra)
        assert exc.value.code == 2
