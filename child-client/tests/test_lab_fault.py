"""D8e.3: gezielte Injektion und echter Worker-/IPC-Recovery-Pfad mit Hardware-Doubles."""

from time import monotonic, sleep
from types import SimpleNamespace

import pytest
from test_component_runtime import connect, poll, setup_runtime
from test_opus_components import Codecs

from babycam.core.ipc_v5 import ComponentState
from babycam.media.lab_fault import REASON, LabFault


@pytest.mark.parametrize(
    "target,affected",
    [
        ("camera", {"camera", "motion", "h264"}),
        ("motion", {"motion"}),
        ("h264", {"h264"}),
        ("capture", {"capture", "vox", "opus"}),
        ("vox", {"vox"}),
        ("opus", {"opus"}),
    ],
)
def test_one_shot_fault_and_selective_recovery(target, affected):
    codecs = Codecs()
    runtime, devices, captures, _, _, recovery_clock = setup_runtime(opus_factory=codecs)
    fault_clock = SimpleNamespace(now=monotonic())
    fault = LabFault(target, clock=lambda: fault_clock.now)
    # Der Fault-Clock muss für Frischeprüfungen der realen Monotonzeit folgen.
    core = ComponentState(30)
    before = None
    failed = False
    recovered = None
    unchanged = set()
    try:
        poll(runtime, devices)
        epoch = connect(runtime)
        core.update(runtime.bridge.exchange(epoch, (None, None)), monotonic())
        deadline = monotonic() + 8
        while monotonic() < deadline:
            status = poll(runtime, devices)
            records = status["components"]
            response = runtime.bridge.exchange(epoch, core.requests(monotonic(), permitted=True))
            core.update(response, monotonic())
            fault_clock.now = monotonic()
            fault.poll(runtime, status)
            if fault.injected and before is None:
                before = records
                unchanged = set(records) - affected
            elif before is not None:
                for name in unchanged:
                    assert records[name]["generation"] == before[name]["generation"]
                    assert records[name]["state"] == before[name]["state"]
                if records[target]["reason"] == REASON:
                    failed = True
                    if target in ("camera", "h264"):
                        assert response["granted"]["video"] is None
                    if target in ("capture", "opus"):
                        assert response["granted"]["audio"] is None
                    if target in ("motion", "vox"):
                        assert all(response["granted"].values())
                    recovery_clock.now += 1.01
                if failed and all(
                    records[name]["state"] == before[name]["state"]
                    and records[name]["generation"] > before[name]["generation"]
                    for name in affected
                ):
                    recovered = records
                    break
            sleep(0.012)
        assert before is not None and failed and recovered is not None
        assert runtime.failure_seen
        assert fault.injected
        assert devices.opened == (2 if target == "camera" else 1)
        assert captures.opened == (2 if target == "capture" else 1)
        # Neue gesunde Generation darf nicht erneut injiziert werden.
        fault.poll(runtime, {"components": recovered, "published_at": monotonic()})
    finally:
        runtime.close()
    assert devices.live == devices.encoder_live == captures.live == codecs.live == 0


def test_preparation_fault_keeps_video_and_local_audio_analysis():
    fault = LabFault("preparation")
    codecs = Codecs()
    runtime, devices, _, _, _, _ = setup_runtime(opus_factory=codecs, opus_prepare=fault.prepare)
    core = ComponentState(30)
    try:
        poll(runtime, devices)
        epoch = connect(runtime)
        core.update(runtime.bridge.exchange(epoch, (None, None)), monotonic())
        deadline = monotonic() + 4
        while monotonic() < deadline:
            status = poll(runtime, devices)
            records = status["components"]
            response = runtime.bridge.exchange(epoch, core.requests(monotonic(), permitted=True))
            core.update(response, monotonic())
            assert response["granted"]["audio"] is None
            if records["h264"]["state"] == "ACTIVE" and fault.injected:
                assert records["opus"]["reason"] == "opus_prepare_failed"
                assert records["capture"]["state"] == records["vox"]["state"] == "HEALTHY"
                assert codecs.started == 0
                break
            sleep(0.012)
        else:
            pytest.fail("Video-Rückfall nicht erreicht")
    finally:
        runtime.close()


@pytest.mark.parametrize(
    "args",
    [
        ["--check-config", "--lab-v5-fault", "camera"],
        ["--lab-ipc-v5", "--lab-v5-fault", "camera"],
        ["--lab-ipc-v5", "--lab-v5-fault", "camera", "--duration", "601", "--ipc-socket", "/tmp/x"],
    ],
)
def test_fault_requires_explicit_bounded_v5_lab(args):
    from babycam.media.main import main

    with pytest.raises(SystemExit) as error:
        main(args)
    assert error.value.code == 2
