"""D8c.2: reale Worker-/Gate-Integration, ausschließlich Hardware-Doubles."""

import asyncio
from functools import partial
from time import monotonic, sleep
from types import SimpleNamespace

import pytest
from test_audio_components import Captures
from test_audio_components import Detectors as VoxDetectors
from test_video_components import Detectors as MotionDetectors
from test_video_components import Devices

from babycam.common.config import MediaConfig, SoundConfig
from babycam.common.protocol_v5 import validate_status
from babycam.core.ipc_v5 import ComponentClient, ComponentState
from babycam.media.audio_components import AudioComponents
from babycam.media.component_runtime import ComponentRuntime
from babycam.media.ipc_server import IpcServer
from babycam.media.video_components import VideoComponents


def setup_runtime(*, timeout=4.0, fail_audio=False, opus_factory=None, opus_prepare=None):
    devices, captures = Devices(), Captures()
    motion, vox = MotionDetectors(), VoxDetectors()
    captures.fail_open = fail_audio
    clock = SimpleNamespace(now=10.0)
    config = MediaConfig(sound=SoundConfig(absolute_dbfs=-55), audio_start_timeout=timeout)
    runtime = ComponentRuntime(
        config,
        opus_factory=opus_factory,
        opus_prepare=opus_prepare,
        video_factory=partial(
            VideoComponents,
            camera_factory=devices.camera,
            encoder_factory=devices.encoder,
            detector_factory=motion,
            recovery_clock=lambda: clock.now,
        ),
        audio_factory=partial(
            AudioComponents,
            source_factory=captures,
            detector_factory=vox,
            recovery_clock=lambda: clock.now,
        ),
    )
    if runtime.opus is not None:
        runtime.opus.clock = lambda: clock.now
    runtime.start()
    return runtime, devices, captures, motion, vox, clock


def poll(runtime, devices, *, frames=True):
    if frames:
        devices.frame()
    status = runtime.poll()
    validate_status(status, monotonic())
    return status


def wait(runtime, devices, predicate, *, frames=True):
    deadline = monotonic() + 4
    while monotonic() < deadline:
        status = poll(runtime, devices, frames=frames)
        if predicate(status["components"]):
            return status["components"]
        sleep(0.012)
    raise AssertionError("Komponentenzustand nicht erreicht")


def connect(runtime):
    epoch = runtime.bridge.connect()
    result = runtime.bridge.exchange(epoch, (None, None))
    assert result["granted"] == {"video": None, "audio": None}
    return epoch


def ready(runtime, devices, epoch):
    def synced(records):
        if not runtime.startup_finished or records["h264"]["state"] != "OFF":
            return False
        return runtime.bridge.exchange(epoch, (None, None))["off_ready"]["video"] is not None

    records = wait(runtime, devices, synced)
    return tuple(records["h264"]["generation"])


def active(runtime, devices, epoch, token):
    result = runtime.bridge.exchange(epoch, (token, None))
    assert result["granted"]["video"] == list(token)
    return wait(runtime, devices, lambda r: r["h264"]["state"] == "ACTIVE")


def test_dynamic_start_actual_progress_and_explicit_off_ack():
    runtime, devices, captures, _, _, _ = setup_runtime()
    try:
        initial = poll(runtime, devices, frames=False)
        assert not runtime.audio_started
        assert initial["components"]["capture"]["generation"] is None
        epoch = connect(runtime)
        token = ready(runtime, devices, epoch)
        assert runtime.audio_start_reason == "motion_healthy"
        assert token == (1, 1)
        assert captures.opened == 1
        assert devices.encoder_started == 0
        result = active(runtime, devices, epoch, token)
        assert result["h264"]["count"] > 0
        assert result["opus"]["state"] == "UNAVAILABLE"
        assert result["opus"]["reason"] == "not_implemented"
        assert result["opus"]["generation"] is None
        assert runtime.bridge.desired()[2] is None
        assert runtime.bridge.desired()[1] == token
        # Eine neue Publikation ohne neues Material darf keine Fortschrittszeit erfinden.
        before = result["camera"]
        after = poll(runtime, devices, frames=False)["components"]["camera"]
        assert before["progress_at"] == after["progress_at"]
        assert before["count"] == after["count"]
        assert before["state_since"] == after["state_since"]
    finally:
        runtime.close()
    assert devices.live == devices.encoder_live == captures.live == 0


def test_consumed_token_never_starts_after_revocation_before_poll():
    runtime, devices, _, _, _, _ = setup_runtime()
    try:
        poll(runtime, devices)
        epoch = connect(runtime)
        token = ready(runtime, devices, epoch)
        runtime.bridge.exchange(epoch, (token, None))
        runtime.bridge.exchange(epoch, (None, None))
        new = ready(runtime, devices, epoch)
        assert new == (1, 2)
        assert devices.encoder_started == 0
        assert runtime.bridge.exchange(epoch, (token, None))["granted"]["video"] is None
        poll(runtime, devices)
        active(runtime, devices, epoch, new)
        assert devices.encoder_started == 1
    finally:
        runtime.close()


def test_reconnect_stops_active_and_requires_new_token():
    runtime, devices, _, _, _, _ = setup_runtime()
    try:
        poll(runtime, devices)
        epoch = connect(runtime)
        token = ready(runtime, devices, epoch)
        active(runtime, devices, epoch, token)
        runtime.bridge.disconnect(epoch)
        second = connect(runtime)
        new = ready(runtime, devices, second)
        assert new == (1, 2)
        assert devices.encoder_live == 0 and devices.encoder_stopped == 1
        assert not runtime.bridge.ack_off(epoch, "video", new)
        active(runtime, devices, second, new)
        assert devices.encoder_started == 2 and devices.opened == 1
    finally:
        runtime.close()


def test_motion_and_vox_failures_keep_current_h264_cycle():
    runtime, devices, captures, motion, vox, clock = setup_runtime()
    try:
        poll(runtime, devices)
        epoch = connect(runtime)
        token = ready(runtime, devices, epoch)
        active(runtime, devices, epoch, token)
        motion.fail = vox.fail = True
        failed = wait(
            runtime,
            devices,
            lambda r: r["motion"]["state"] == r["vox"]["state"] == "BACKOFF",
        )
        assert failed["h264"]["state"] == "ACTIVE"
        assert failed["motion"]["active"] is None and failed["vox"]["active"] is None
        assert runtime.bridge.desired()[1] == token
        motion.fail = vox.fail = False
        clock.now += 1.01
        recovered = wait(
            runtime,
            devices,
            lambda r: (
                r["motion"]["generation"] == r["vox"]["generation"] == [1, 2]
                and r["motion"]["state"] == r["vox"]["state"] == "HEALTHY"
            ),
        )
        assert recovered["h264"]["generation"] == list(token)
        assert recovered["h264"]["state"] == "ACTIVE"
        assert devices.encoder_started == devices.opened == captures.opened == 1
    finally:
        runtime.close()


def test_encoder_backoff_reserves_but_does_not_autostart():
    runtime, devices, _, _, _, clock = setup_runtime()
    try:
        poll(runtime, devices)
        epoch = connect(runtime)
        token = ready(runtime, devices, epoch)
        active(runtime, devices, epoch, token)
        devices.encoder_fail = True
        failed = wait(runtime, devices, lambda r: r["h264"]["state"] == "BACKOFF")
        assert failed["camera"]["state"] == failed["motion"]["state"] == "HEALTHY"
        assert runtime.bridge.desired()[1] is None
        devices.encoder_fail = False
        clock.now += 1.01
        new = ready(runtime, devices, epoch)
        assert new == (1, 2)
        assert devices.encoder_started == 1
        assert runtime.bridge.exchange(epoch, (token, None))["granted"]["video"] is None
        poll(runtime, devices)
        active(runtime, devices, epoch, new)
        assert devices.encoder_started == 2
        assert runtime.video._source.worker.encoder.report().retry_count == 1
    finally:
        runtime.close()


def test_camera_failure_invalidates_h264_and_motion_publication():
    runtime, devices, _, _, _, clock = setup_runtime()
    try:
        poll(runtime, devices)
        epoch = connect(runtime)
        token = ready(runtime, devices, epoch)
        active(runtime, devices, epoch, token)
        devices.cameras[0].frame(repeated=True)
        failed = poll(runtime, devices, frames=False)["components"]
        assert failed["camera"]["state"] == "BACKOFF"
        assert failed["motion"]["state"] == failed["h264"]["state"] == "UNAVAILABLE"
        assert runtime.bridge.desired()[1] is None
        clock.now += 1.01
        new = ready(runtime, devices, epoch)
        assert new == (2, 1)
        assert devices.encoder_started == 1
        assert devices.opened == 2 and devices.closed == 1
        active(runtime, devices, epoch, new)
    finally:
        runtime.close()


def test_lease_expiry_stops_encoder_without_new_grant():
    runtime, devices, _, _, _, _ = setup_runtime()
    try:
        poll(runtime, devices)
        epoch = connect(runtime)
        token = ready(runtime, devices, epoch)
        active(runtime, devices, epoch, token)
        off = wait(
            runtime,
            devices,
            lambda r: r["h264"]["state"] == "OFF" and r["h264"]["generation"] == [1, 2],
        )
        assert off["motion"]["state"] == "HEALTHY"
        assert runtime.bridge.desired()[3] == "EXPIRED"
        assert devices.encoder_live == 0
        with pytest.raises(ValueError):
            runtime.bridge.exchange(epoch, (None, None))
    finally:
        runtime.close()


def test_dynamic_timeout_starts_audio_without_camera_progress():
    runtime, devices, captures, _, _, _ = setup_runtime(timeout=0.1)
    try:
        result = wait(runtime, devices, lambda r: r["vox"]["state"] == "HEALTHY", frames=False)
        assert runtime.audio_start_reason == "timeout"
        assert result["camera"]["state"] == "STARTING"
        assert result["h264"]["state"] == "UNAVAILABLE"
        assert captures.opened == 1 and devices.encoder_started == 0
    finally:
        runtime.close()


def test_failed_audio_open_allows_video_but_reports_no_audio(tmp_path):
    runtime, devices, _, _, _, _ = setup_runtime(fail_audio=True)
    path = tmp_path / "v5-runtime.sock"
    tmp_path.chmod(0o700)
    poll(runtime, devices)
    server = IpcServer(path, runtime.bridge)
    server.start()

    async def run():
        client = ComponentClient(path)
        state = ComponentState(30)
        try:
            await client.connect()
            deadline = monotonic() + 4
            while monotonic() < deadline:
                poll(runtime, devices)
                result = await client.exchange(*state.requests(monotonic(), permitted=True))
                state.update(result, monotonic())
                records = result["components"]
                assert result["granted"]["audio"] is None
                if records["h264"]["state"] == "ACTIVE":
                    assert records["capture"]["state"] == "BLOCKED"
                    assert state.decision(monotonic(), permitted=True).state == "DEGRADED"
                    return
                await asyncio.sleep(0.025)
            raise AssertionError("H.264-Rückfall nicht erreicht")
        finally:
            await client.close()

    try:
        asyncio.run(run())
        wait(runtime, devices, lambda r: r["h264"]["state"] == "OFF")
        assert devices.encoder_stopped == 1
    finally:
        server.revoke()
        try:
            with pytest.raises(RuntimeError, match="Cleanup"):
                runtime.close()
        finally:
            server.close()
    assert not path.exists()
    assert devices.live == devices.encoder_live == 0


def test_revocation_during_native_start_cleans_up_without_reuse(monkeypatch):
    runtime, devices, _, _, _, _ = setup_runtime()
    try:
        poll(runtime, devices)
        epoch = connect(runtime)
        token = ready(runtime, devices, epoch)
        slot = runtime.video._source.worker.encoder
        original = slot._factory

        def factory(camera):
            encoder = original(camera)
            start = encoder.start

            def revoked_start():
                start()
                runtime.bridge.disconnect(epoch)

            monkeypatch.setattr(encoder, "start", revoked_start)
            return encoder

        monkeypatch.setattr(slot, "_factory", factory)
        runtime.bridge.exchange(epoch, (token, None))
        records = poll(runtime, devices)["components"]
        assert records["h264"]["state"] == "OFF"
        assert records["h264"]["generation"] == [1, 2]
        assert devices.encoder_started == devices.encoder_stopped == 1
        assert devices.encoder_live == 0
        second = connect(runtime)
        assert ready(runtime, devices, second) == (1, 2)
        assert runtime.bridge.exchange(second, (token, None))["granted"]["video"] is None
    finally:
        runtime.close()
