"""D8c.1: striktes IPC-v5-Schema, Freigaben, Core und Unix-Socket."""

import asyncio
from copy import deepcopy
from time import monotonic
from types import SimpleNamespace

import pytest

from babycam.common.protocol_v5 import (
    ANALYSES,
    ENCODERS,
    NAMES,
    StatusHistory,
    request,
    validate_request,
    validate_status,
)
from babycam.core.ipc_v4 import RecoveryClient
from babycam.core.ipc_v5 import ComponentClient, ComponentState
from babycam.media.ipc_server import IpcServer
from babycam.media.ipc_v5_bridge import ComponentBridge

PAIR = (1, 1)


def record(name, now, state=None, gen=PAIR, *, active=False, reason=None):
    if state is None:
        state = "OFF" if name in ENCODERS else "HEALTHY"
    progressed = state in ("HEALTHY", "ACTIVE")
    event = active if name in ANALYSES and state == "HEALTHY" else None
    return {
        "generation": list(gen) if gen is not None else None,
        "state": state,
        "reason": reason,
        "observed_at": now,
        "state_since": now,
        "progress_at": now if progressed else None,
        "count": int(progressed),
        "active": event,
        "last_event_at": now if event else None,
    }


def publication(now=10.0):
    return {"published_at": now, "components": {name: record(name, now) for name in NAMES}}


def refreshed(status, now, *, skip=()):
    result = deepcopy(status)
    result["published_at"] = now
    for name, value in result["components"].items():
        value["observed_at"] = now
        if name not in skip and value["state"] in ("HEALTHY", "ACTIVE"):
            value["count"] += 1
            value["progress_at"] = now
    return result


def gate_status(status, epoch=1, *, ready=True):
    result = deepcopy(status)
    result.update(
        epoch=epoch,
        granted={"video": None, "audio": None},
        off_ready={
            "video": result["components"]["h264"]["generation"] if ready else None,
            "audio": result["components"]["opus"]["generation"] if ready else None,
        },
    )
    return result


def setup_gate(status=None):
    clock = SimpleNamespace(now=10.0)
    bridge = ComponentBridge(lambda: clock.now)
    bridge.publish(publication() if status is None else status)
    epoch = bridge.connect()
    bridge.exchange(epoch, (None, None))
    return bridge, clock, epoch


def grant_both(bridge, epoch):
    assert bridge.ack_off(epoch, "video", PAIR)
    assert bridge.ack_off(epoch, "audio", PAIR)
    result = bridge.exchange(epoch, (None, None))
    assert result["off_ready"] == {"video": [1, 1], "audio": [1, 1]}
    result = bridge.exchange(epoch, (PAIR, PAIR))
    assert result["granted"] == {"video": [1, 1], "audio": [1, 1]}
    return result


@pytest.mark.parametrize(
    "change",
    [
        {"version": 4},
        {"request_id": True},
        {"request_id": 3},
        {"video": [1, True]},
        {"video": [0, 1]},
        {"video": [1, 2**53]},
        {"video": [1, 1, 1]},
        {"audio": "true"},
        {"extra": False},
    ],
)
def test_schema_rejects_malformed_requests(change):
    with pytest.raises(ValueError):
        validate_request(request(2) | change, 2)


def test_first_request_and_exact_sequence():
    assert validate_request(request(1), 1) == (None, None)
    with pytest.raises(ValueError):
        validate_request(request(1, PAIR), 1)
    assert validate_request(request(2, PAIR), 2) == (PAIR, None)


@pytest.mark.parametrize(
    "name, change",
    [
        ("motion", {"generation": [2, 1]}),
        ("camera", {"generation": [1, 2]}),
        ("capture", {"progress_at": 11.0}),
        ("motion", {"active": True, "last_event_at": None}),
        ("vox", {"active": 0}),
        ("h264", {"state": "ACTIVE"}),
        ("opus", {"generation": None}),
        ("camera", {"count": True}),
        ("motion", {"state": "FAILED", "reason": None}),
    ],
)
def test_schema_rejects_invalid_component(name, change):
    status = publication()
    status["components"][name].update(change)
    with pytest.raises(ValueError):
        validate_status(status, 10.0)


def test_off_ack_and_generation_survive_start_but_not_revocation():
    status = publication()
    bridge, clock, epoch = setup_gate(status)
    assert bridge.exchange(epoch, (PAIR, PAIR))["granted"] == {
        "video": None,
        "audio": None,
    }
    grant_both(bridge, epoch)
    clock.now += 0.1
    status = refreshed(status, clock.now)
    status["components"]["h264"] = record("h264", clock.now, "STARTING")
    bridge.publish(status)
    assert bridge.desired()[1:3] == (PAIR, PAIR)
    clock.now += 0.1
    status = refreshed(status, clock.now)
    status["components"]["h264"] = record("h264", clock.now, "ACTIVE")
    bridge.publish(status)
    assert bridge.exchange(epoch, (PAIR, PAIR))["granted"]["video"] == [1, 1]
    bridge.exchange(epoch, (None, PAIR))
    assert bridge.desired()[1:3] == (None, PAIR)
    assert not bridge.ack_off(epoch, "video", PAIR)
    assert bridge.exchange(epoch, (PAIR, PAIR))["granted"]["video"] is None
    clock.now += 0.1
    status = refreshed(status, clock.now)
    status["components"]["h264"] = record("h264", clock.now, gen=(1, 2))
    bridge.publish(status)
    assert not bridge.ack_off(epoch, "video", PAIR)
    assert bridge.ack_off(epoch, "video", (1, 2))
    assert bridge.exchange(epoch, ((1, 2), PAIR))["granted"]["video"] == [1, 2]


def test_reconnect_invalidates_old_epoch_and_spent_token():
    status = publication()
    bridge, clock, first = setup_gate(status)
    grant_both(bridge, first)
    bridge.disconnect(first)
    second = bridge.connect()
    assert second != first
    with pytest.raises(ValueError):
        bridge.exchange(second, (PAIR, PAIR))
    bridge.exchange(second, (None, None))
    assert not bridge.ack_off(second, "video", PAIR)
    clock.now += 0.1
    status = refreshed(status, clock.now)
    status["components"]["h264"] = record("h264", clock.now, gen=(1, 2))
    bridge.publish(status)
    assert not bridge.ack_off(first, "video", (1, 2))
    bridge.disconnect(first)
    with pytest.raises(ValueError):
        bridge.exchange(first, ((1, 2), None))
    assert bridge.ack_off(second, "video", (1, 2))
    assert bridge.exchange(second, ((1, 2), None))["granted"]["video"] == [1, 2]


def test_expired_lease_cannot_be_renewed_in_same_epoch():
    bridge, clock, epoch = setup_gate()
    grant_both(bridge, epoch)
    clock.now = 13.0
    bridge.publish(refreshed(publication(), clock.now))
    assert bridge.desired()[1:] == (None, None, "EXPIRED")
    with pytest.raises(ValueError):
        bridge.exchange(epoch, (None, None))
    assert not bridge.ack_off(epoch, "audio", PAIR)


@pytest.mark.parametrize("name", ["motion", "vox"])
def test_stale_analysis_preserves_both_encoder_grants(name):
    status = publication()
    bridge, clock, epoch = setup_gate(status)
    grant_both(bridge, epoch)
    clock.now += 0.4 if name == "motion" else 1.1
    if name == "vox":
        # Publikationsfortschritt der anderen Komponenten während VOX stillsteht.
        clock.now = 10.6
        status = refreshed(status, clock.now, skip=(name,))
        bridge.publish(status)
        clock.now = 11.1
    status = refreshed(status, clock.now, skip=(name,))
    bridge.publish(status)
    response = bridge.exchange(epoch, (PAIR, PAIR))
    assert response["granted"] == {"video": [1, 1], "audio": [1, 1]}
    core = ComponentState(30)
    core.update(response, clock.now)
    assert core.decision(clock.now, permitted=True).event == "FALLBACK"
    assert core.requests(clock.now, permitted=True) == (PAIR, PAIR)
    assert core.requests(clock.now, permitted=False) == (None, None)


@pytest.mark.parametrize("name, channel", [("camera", "video"), ("capture", "audio")])
def test_source_generation_change_only_revokes_affected_channel(name, channel):
    status = publication()
    bridge, clock, epoch = setup_gate(status)
    grant_both(bridge, epoch)
    clock.now += 0.1
    status = refreshed(status, clock.now)
    children = ("motion", "h264") if name == "camera" else ("vox", "opus")
    for component in (name, *children):
        status["components"][component] = record(component, clock.now, gen=(2, 1))
    bridge.publish(status)
    other = "audio" if channel == "video" else "video"
    response = bridge.exchange(epoch, (PAIR, PAIR))
    assert response["granted"][channel] is None
    assert response["granted"][other] == [1, 1]
    assert not bridge.ack_off(epoch, channel, PAIR)


def test_active_encoder_stale_and_fresh_data_cannot_restore_old_grant():
    status = publication()
    bridge, clock, epoch = setup_gate(status)
    grant_both(bridge, epoch)
    clock.now = 10.1
    status = refreshed(status, clock.now)
    status["components"]["h264"] = record("h264", clock.now, "ACTIVE")
    bridge.publish(status)
    clock.now = 10.7
    status = refreshed(status, clock.now, skip=("h264",))
    bridge.publish(status)
    clock.now = 11.2
    status = refreshed(status, clock.now, skip=("h264",))
    bridge.publish(status)
    assert bridge.desired()[1:3] == (None, PAIR)
    clock.now = 11.3
    status = refreshed(status, clock.now)
    bridge.publish(status)
    assert bridge.exchange(epoch, (PAIR, PAIR))["granted"]["video"] is None


def test_stale_global_status_revokes_grants_without_revival():
    status = publication()
    bridge, clock, epoch = setup_gate(status)
    grant_both(bridge, epoch)
    clock.now = 11.1
    assert bridge.desired()[1:3] == (None, None)
    with pytest.raises(ValueError):
        bridge.exchange(epoch, (PAIR, PAIR))
    bridge.publish(refreshed(status, clock.now))
    assert bridge.exchange(epoch, (PAIR, PAIR))["granted"] == {
        "video": None,
        "audio": None,
    }


def test_history_rejects_fake_progress_and_missing_generation_revival():
    status = publication()
    history = StatusHistory()
    history.update(status)
    fake = refreshed(status, 10.1)
    fake["components"]["motion"]["count"] = 1
    with pytest.raises(ValueError):
        history.update(fake)
    missing = refreshed(status, 10.1)
    missing["components"]["motion"] = record(
        "motion", 10.1, "UNAVAILABLE", None, reason="not_running"
    )
    history.update(missing)
    with pytest.raises(ValueError):
        history.update(refreshed(status, 10.2))


def test_invalid_publication_revokes_both_and_disconnects():
    status = publication()
    bridge, clock, epoch = setup_gate(status)
    grant_both(bridge, epoch)
    clock.now += 0.1
    invalid = refreshed(status, clock.now)
    invalid["components"]["camera"]["count"] = 0
    with pytest.raises(ValueError):
        bridge.publish(invalid)
    assert bridge.desired()[1:] == (None, None, "DISCONNECTED")


def test_initial_warmup_does_not_trigger_recovery_hold():
    core = ComponentState(30)
    status = publication()
    status["components"]["motion"] = record("motion", 10.0, "STARTING")
    core.update(gate_status(status), 10.0)
    assert core.decision(10.0, permitted=True).state == "STARTING"
    assert core.requests(10.0, permitted=True) == (None, None)
    status = refreshed(status, 10.1)
    status["components"]["motion"] = record("motion", 10.1)
    core.update(gate_status(status), 10.1)
    assert core.decision(10.1, permitted=True).event == "IDLE"


def test_core_event_hold_and_recovery_hold():
    status = publication()
    core = ComponentState(30)
    core.update(gate_status(status), 10.0)
    assert core.decision(10.0, permitted=True).event == "IDLE"
    status = refreshed(status, 10.1)
    status["components"]["motion"].update(active=True, last_event_at=10.1)
    core.update(gate_status(status), 10.1)
    assert core.decision(10.1, permitted=True).event == "ACTIVE"
    assert core.requests(10.1, permitted=True) == (PAIR, None)
    status = refreshed(status, 10.2)
    status["components"]["motion"]["active"] = False
    core.update(gate_status(status), 10.2)
    assert core.decision(10.2, permitted=True).event == "HOLD"
    status = refreshed(status, 10.3)
    status["components"]["motion"].update(
        state="FAILED", reason="analysis_error", state_since=10.3, active=None, last_event_at=None
    )
    core.update(gate_status(status), 10.3)
    assert core.decision(10.3, permitted=True).event == "FALLBACK"
    status = refreshed(status, 10.4)
    status["components"]["motion"] = record("motion", 10.4, gen=(1, 2))
    core.update(gate_status(status), 10.4)
    assert core.decision(10.4, permitted=True).event == "RECOVERY_HOLD"
    status = refreshed(status, 40.41)
    core.update(gate_status(status), 40.41)
    assert core.decision(40.41, permitted=True).event == "IDLE"


def test_unimplemented_opus_is_never_an_audio_grant():
    status = publication()
    status["components"]["opus"] = record(
        "opus", 10.0, "UNAVAILABLE", None, reason="not_implemented"
    )
    bridge, _, epoch = setup_gate(status)
    assert bridge.ack_off(epoch, "video", PAIR)
    assert not bridge.ack_off(epoch, "audio", PAIR)
    core = ComponentState(30)
    core.update(bridge.exchange(epoch, (None, None)), 10.0)
    assert core.decision(10.0, permitted=True).state == "DEGRADED"
    assert core.requests(10.0, permitted=True) == (PAIR, None)
    assert bridge.exchange(epoch, (PAIR, PAIR))["granted"]["audio"] is None


def test_core_invalid_response_requires_reset():
    core = ComponentState(30)
    status = publication()
    core.update(gate_status(status), 10.0)
    with pytest.raises(ValueError):
        core.update(gate_status(status, epoch=2), 10.0)
    assert core.requests(10.0, permitted=True) == (None, None)
    with pytest.raises(ValueError):
        core.update(gate_status(status), 10.0)
    core.reset()
    core.update(gate_status(status, epoch=2), 10.0)
    assert core.decision(11.1, permitted=True).state == "UNKNOWN"


def test_real_unix_socket_v5_and_no_v4_downgrade(tmp_path):
    async def run(path, bridge):
        old = RecoveryClient(path)
        await old.connect()
        try:
            with pytest.raises((EOFError, OSError)):
                await old.exchange()
        finally:
            await old.close()
        client = ComponentClient(path)
        await client.connect()
        try:
            first = await client.exchange()
            assert first["granted"] == {"video": None, "audio": None}
            epoch = first["epoch"]
            assert bridge.ack_off(epoch, "video", PAIR)
            second = await client.exchange()
            assert second["off_ready"]["video"] == [1, 1]
            third = await client.exchange(PAIR)
            assert third["granted"]["video"] == [1, 1]
            assert third["granted"]["audio"] is None
            fourth = await client.exchange()
            assert fourth["granted"]["video"] is None
        finally:
            await client.close()

    tmp_path.chmod(0o700)
    path = tmp_path / "v5.sock"
    bridge = ComponentBridge()
    bridge.publish(publication(monotonic()))
    server = IpcServer(path, bridge)
    server.start()
    try:
        asyncio.run(run(path, bridge))
    finally:
        server.close()
    assert not path.exists()
    assert bridge.desired()[1:3] == (None, None)


def active_status(now):
    status = publication(now)
    for name in ENCODERS:
        status["components"][name] = record(name, now, "ACTIVE")
    result = gate_status(status, ready=False)
    result["granted"] = {"video": [1, 1], "audio": [1, 1]}
    return result


def stop_status(status, now, *, stale=False, done=False):
    result = refreshed(status, now, skip=("motion",) if stale else ())
    result["granted"] = {"video": None, "audio": None}
    for name in ENCODERS:
        if done:
            result["components"][name] = record(name, now, gen=(1, 2))
        elif result["components"][name]["state"] != "STOPPING":
            result["components"][name].update(state="STOPPING", state_since=now)
    return result


def test_normal_stop_stale_motion_does_not_create_recovery_hold():
    core = ComponentState(30)
    status = active_status(10.0)
    core.update(status, 10.0)
    assert core.requests(10.0, permitted=True) == (None, None)
    # Noch dieselbe Publikation nach 400 ms: Motion-Frische verletzt.
    assert core.decision(10.4, permitted=True).state == "DEGRADED"
    assert core.requests(10.4, permitted=True) == (None, None)
    stopped = stop_status(status, 10.5, stale=True)
    core.update(stopped, 10.5)
    assert core.decision(10.5, permitted=True).event == "STOPPING"
    fresh_off = stop_status(stopped, 10.6, done=True)
    core.update(fresh_off, 10.6)
    assert core.decision(10.6, permitted=True).event == "IDLE"
    assert core.requests(10.6, permitted=True) == (None, None)


def test_real_fault_during_normal_stop_is_not_suppressed():
    core = ComponentState(30)
    status = active_status(10.0)
    core.update(status, 10.0)
    core.requests(10.0, permitted=True)
    stopped = stop_status(status, 10.1)
    stopped["components"]["motion"].update(
        state="FAILED",
        state_since=10.1,
        reason="motion_analysis_error",
        active=None,
        last_event_at=None,
    )
    core.update(stopped, 10.1)
    assert core.decision(10.1, permitted=True).state == "FAILED"
    recovered = stop_status(stopped, 10.2, done=True)
    recovered["components"]["motion"] = record("motion", 10.2, gen=(1, 2))
    core.update(recovered, 10.2)
    assert core.decision(10.2, permitted=True).event == "RECOVERY_HOLD"


def test_stop_window_is_bounded_and_stale_status_never_authorizes():
    core = ComponentState(30)
    status = active_status(10.0)
    core.update(status, 10.0)
    core.requests(10.0, permitted=True)
    stopped = stop_status(status, 10.5)
    core.update(stopped, 10.5)
    assert core.requests(10.5, permitted=True) == (None, None)
    delayed = refreshed(stopped, 11.01)
    core.update(delayed, 11.01)
    assert core.decision(11.01, permitted=True).state == "FAILED"
    assert core.requests(11.01, permitted=True) == (None, None)
    assert core.decision(12.1, permitted=True).state == "UNKNOWN"


def test_new_event_during_stop_is_retained_after_off():
    core = ComponentState(30)
    status = active_status(10.0)
    core.update(status, 10.0)
    core.requests(10.0, permitted=True)
    stopped = stop_status(status, 10.1)
    stopped["components"]["motion"].update(active=True, last_event_at=10.1)
    core.update(stopped, 10.1)
    assert core.requests(10.1, permitted=True) == (None, None)
    done = stop_status(stopped, 10.2, done=True)
    done["off_ready"] = {"video": [1, 2], "audio": [1, 2]}
    done["components"]["motion"]["active"] = False
    core.update(done, 10.2)
    assert core.decision(10.2, permitted=True).event == "HOLD"
    assert core.requests(10.2, permitted=True) == ((1, 2), None)


def test_h264_first_then_opus_and_fallback_if_h264_fails():
    for fail in (False, True):
        status = publication()
        status["components"]["motion"].update(active=True, last_event_at=10.0)
        core = ComponentState(30)
        initial = gate_status(status)
        core.update(initial, 10.0)
        assert core.requests(10.0, permitted=True) == (PAIR, None)
        starting = refreshed(initial, 10.1)
        starting["off_ready"]["video"] = None
        starting["granted"]["video"] = [1, 1]
        starting["components"]["h264"] = record("h264", 10.1, "STARTING")
        core.update(starting, 10.1)
        assert core.requests(10.1, permitted=True) == (PAIR, None)
        result = refreshed(starting, 10.2)
        if fail:
            result["components"]["h264"] = record("h264", 10.2, "BACKOFF", reason="encoder")
            result["granted"]["video"] = None
        else:
            result["components"]["h264"] = record("h264", 10.2, "ACTIVE")
        core.update(result, 10.2)
        assert core.requests(10.2, permitted=True) == (None if fail else PAIR, PAIR)


def test_h264_priority_even_before_off_ack_and_no_wait_on_video_fault():
    status = publication()
    status["components"]["motion"].update(active=True, last_event_at=10.0)
    core = ComponentState(30)
    initial = gate_status(status)
    initial["off_ready"]["video"] = None
    core.update(initial, 10.0)
    assert core.requests(10.0, permitted=True) == (None, None)
    failed = refreshed(initial, 10.1)
    failed["components"]["h264"] = record("h264", 10.1, "BACKOFF", reason="encoder")
    core.update(failed, 10.1)
    assert core.requests(10.1, permitted=True) == (None, PAIR)


def test_h264_grant_retained_during_slow_opus_start():
    core = ComponentState(30)
    status = active_status(10.0)
    status["components"]["motion"].update(active=True, last_event_at=10.0)
    status["components"]["opus"] = record("opus", 10.0, "STARTING")
    core.update(status, 10.0)
    assert core.requests(10.0, permitted=True) == (PAIR, PAIR)
    # Audio ist nach der bestehenden 1-s-Startgrenze nicht mehr verfügbar.
    delayed = refreshed(status, 11.01)
    delayed["granted"]["audio"] = None
    core.update(delayed, 11.01)
    assert core.requests(11.01, permitted=True) == (PAIR, None)


def test_stopping_revokes_gate_and_same_token_cannot_revive():
    status = publication()
    bridge, clock, epoch = setup_gate(status)
    grant_both(bridge, epoch)
    clock.now += 0.1
    status = refreshed(status, clock.now)
    status["components"]["h264"] = record("h264", clock.now, "STOPPING")
    bridge.publish(status)
    assert bridge.desired()[1:3] == (None, PAIR)
    assert not bridge.ack_off(epoch, "video", PAIR)
    clock.now += 0.1
    status = refreshed(status, clock.now)
    status["components"]["h264"] = record("h264", clock.now, "ACTIVE")
    with pytest.raises(ValueError):
        bridge.publish(status)
    assert bridge.desired()[1:3] == (None, None)


def test_planned_preparation_idle_does_not_trigger_fallback_or_recovery_hold():
    core = ComponentState(30)
    status = publication()
    status["components"]["opus"] = record(
        "opus", 10.0, "UNAVAILABLE", None, reason="opus_preparing"
    )
    pending = gate_status(status)
    core.update(pending, 10.0)
    assert core.decision(10.0, permitted=True).state == "DEGRADED"
    assert core.decision(10.0, permitted=True).event == "IDLE"
    assert core.requests(10.0, permitted=True) == (None, None)
    ready = refreshed(pending, 10.1)
    ready["components"]["opus"] = record("opus", 10.1)
    ready["off_ready"]["audio"] = [1, 1]
    core.update(ready, 10.1)
    assert core.decision(10.1, permitted=True).event == "IDLE"
    assert core.requests(10.1, permitted=True) == (None, None)


def test_real_analysis_failure_during_preparation_not_hidden():
    core = ComponentState(30)
    status = publication()
    status["components"]["opus"] = record(
        "opus", 10.0, "UNAVAILABLE", None, reason="opus_preparing"
    )
    status["components"]["motion"] = record("motion", 10.0, "FAILED", reason="analysis")
    core.update(gate_status(status), 10.0)
    assert core.decision(10.0, permitted=True).event == "FALLBACK"
    assert core.requests(10.0, permitted=True) == (PAIR, None)


def test_continuous_lab_keeps_generation_without_events_but_respects_permissions():
    core = ComponentState(30)
    status = gate_status(publication())
    core.update(status, 10.0)
    assert core.requests(10.0, permitted=True) == (None, None)
    assert core.requests(10.0, permitted=True, continuous=True) == (PAIR, None)
    assert core.requests(10.0, permitted=False, continuous=True) == (None, None)
    status = refreshed(status, 10.1)
    status["components"]["h264"] = record("h264", 10.1, "ACTIVE")
    status["granted"]["video"] = list(PAIR)
    status["off_ready"]["video"] = None
    core.update(status, 10.1)
    assert core.requests(10.1, permitted=True, continuous=True) == (PAIR, PAIR)
    assert core.decision(10.1, permitted=True, continuous=True).event == "LAB_CONTINUOUS"
    assert core.requests(12.0, permitted=True, continuous=True) == (None, None)


def test_motionless_lab_pass_requires_exact_disabled_status_and_fresh_media():
    status = publication()
    status["components"]["motion"] = record(
        "motion", 10.0, "UNAVAILABLE", gen=None, reason="lab_motion_disabled"
    )
    for name in ENCODERS:
        status["components"][name] = record(name, 10.0, "ACTIVE")
    core = ComponentState(30)
    core.update(gate_status(status, ready=False), 10.0)
    assert core.motionless_lab_pass(10.0)
    assert core.decision(10.0, permitted=True, continuous=True).state == "DEGRADED"
    assert core.requests(10.0, permitted=False, continuous=True) == (None, None)
    assert not core.motionless_lab_pass(12.0)

    for name, replacement in (
        ("motion", record("motion", 10.0, "UNAVAILABLE", gen=None, reason="camera_unavailable")),
        ("motion", record("motion", 10.0)),
        ("vox", record("vox", 10.0, "FAILED", reason="fault")),
        ("h264", record("h264", 10.0, "OFF")),
        ("opus", record("opus", 10.0, "OFF")),
    ):
        altered = deepcopy(status)
        altered["components"][name] = replacement
        other = ComponentState(30)
        other.update(gate_status(altered, ready=False), 10.0)
        assert not other.motionless_lab_pass(10.0)


@pytest.mark.parametrize("no_motion,no_vox", [(True, False), (False, True), (True, True)])
def test_isolation_lab_requires_exact_modes_and_preserves_grants(no_motion, no_vox):
    status = publication()
    for name, disabled in (("motion", no_motion), ("vox", no_vox)):
        if disabled:
            status["components"][name] = record(
                name, 10.0, "UNAVAILABLE", gen=None, reason=f"lab_{name}_disabled"
            )
    bridge, _, epoch = setup_gate(status)
    grant_both(bridge, epoch)
    active = deepcopy(status)
    for name in ENCODERS:
        active["components"][name] = record(name, 10.0, "ACTIVE")
    bridge.publish(active)
    core = ComponentState(30)
    core.update(bridge.exchange(epoch, (PAIR, PAIR)), 10.0)
    modes = {"no_motion": no_motion, "no_vox": no_vox}
    assert core.isolation_lab_pass(10.0, **modes)
    assert not core.isolation_lab_pass(10.0)
    assert not core.isolation_lab_pass(10.0, no_motion=not no_motion, no_vox=no_vox)
    assert not core.isolation_lab_pass(10.0, no_motion=no_motion, no_vox=not no_vox)
    assert not core.isolation_lab_pass(12.0, **modes)
    assert core.decision(10.0, permitted=True, continuous=True).state == "DEGRADED"
    assert core.requests(10.0, permitted=True, continuous=True) == (PAIR, PAIR)
    assert core.requests(10.0, permitted=False, continuous=True) == (None, None)
    for name in NAMES:
        altered = deepcopy(active)
        altered["components"][name] = record(
            name, 10.0, "UNAVAILABLE", gen=None, reason="unexpected_failure"
        )
        # Bei Quellausfall sind auch die abhängigen Generationen ungültig.
        if name in ("camera", "capture"):
            for child in ("motion", "h264") if name == "camera" else ("vox", "opus"):
                altered["components"][child] = record(
                    child, 10.0, "UNAVAILABLE", gen=None, reason="unexpected_failure"
                )
        other = ComponentState(30)
        other.update(gate_status(altered, ready=False), 10.0)
        assert not other.isolation_lab_pass(10.0, **modes)
    # Ein echter Capture-Fehler widerruft auch im Labor nur den Audiopfad.
    failed = deepcopy(active)
    failed["components"]["capture"].update(state="FAILED", reason="fault")
    bridge.publish(failed)
    assert bridge.authorization("audio")[1] is None
    assert bridge.authorization("video")[1] == PAIR


def test_vox_isolation_requires_bounded_continuous_lab():
    from babycam.core.ipc_v5 import run_core_v5

    with pytest.raises(ValueError):
        asyncio.run(run_core_v5(None, None, None, lab_no_vox=True))
    with pytest.raises(ValueError):
        asyncio.run(run_core_v5(None, None, None, continuous=True, lab_no_vox=True))
    with pytest.raises(ValueError):
        asyncio.run(run_core_v5(None, None, None, 206, continuous=True, lab_no_vox=True))


def test_reference_start_releases_video_before_audio_without_faking_health():
    status = publication()
    for name in ("capture", "vox", "opus"):
        status["components"][name] = record(
            name, 10.0, "UNAVAILABLE", gen=None, reason="not_started"
        )
    staged = ComponentState(30, video_first=True)
    normal = ComponentState(30)
    for core in (normal, staged):
        core.update(gate_status(status), 10.0)
    assert normal.requests(10.0, permitted=True, continuous=True) == (None, None)
    assert staged.decision(10.0, permitted=True, continuous=True).state == "DEGRADED"
    assert staged.requests(10.0, permitted=True, continuous=True) == (PAIR, None)
    assert staged.requests(10.0, permitted=False, continuous=True) == (None, None)
    assert staged.requests(12.0, permitted=True, continuous=True) == (None, None)


def test_reference_start_requires_bounded_continuous_lab():
    from babycam.core.ipc_v5 import run_core_v5

    with pytest.raises(ValueError):
        asyncio.run(run_core_v5(None, None, None, lab_reference_start=True))
    with pytest.raises(ValueError):
        asyncio.run(run_core_v5(None, None, None, continuous=True, lab_reference_start=True))


def test_integration_window_requires_progress_and_both_grants():
    from babycam.core.integration import IntegrationWindow

    window = IntegrationWindow()
    status = gate_status(publication(), ready=False)
    for name in ENCODERS:
        status["components"][name] = record(name, 10.0, "ACTIVE")
    status["granted"] = {"video": [1, 1], "audio": [1, 1]}
    window.observe(status, 10.0)
    status = refreshed(status, 10.05, skip=("vox",))
    window.observe(status, 10.05)
    assert window.best_ms == 0
    status = refreshed(status, 10.1)
    window.observe(status, 10.1)
    assert 99 <= window.best_ms <= 100
    status["granted"]["audio"] = [1, 2]
    window.observe(status, 10.11)
    assert window.breaks == 1 and window.reason == "audio"
    status["granted"]["audio"] = [1, 1]
    window.observe(status, 10.12)
    status["epoch"] += 1
    window.observe(status, 10.13)
    assert window.breaks == 2
    status["components"]["motion"]["progress_at"] = 9.0
    window.observe(status, 10.14)
    assert window.reason == "motion" and window.breaks == 3
    window.observe(status, 20.0)
    assert window.reason == "stale"
