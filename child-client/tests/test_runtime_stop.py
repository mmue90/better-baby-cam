"""N3.1: kontrollierte Überschneidungen ohne Hardware oder Netzwerk."""

from threading import Barrier, Event
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from babycam.media.native.bindings import RegistrationClosed
from babycam.media.runtime_webrtc import RuntimeWebRtcOutput
from babycam.media.webrtc_lab import LabError


def make_adapter():
    gate = Event()
    gate.fragments = None
    gate.set()
    output = Mock()
    output.current.return_value = True
    auth = Mock(profile=None)
    adapter = RuntimeWebRtcOutput(output, Mock(), gate, auth, None)
    adapter.session = object()
    adapter.origin_ns = adapter.floor_ns = 1
    return adapter


def test_stop_during_both_worker_checks():
    adapter = make_adapter()
    checking = Barrier(3, timeout=5)
    release = Event()

    def current(*args):
        checking.wait()
        assert release.wait(5)
        return False

    adapter.output.current.side_effect = current
    adapter.output.take.return_value = ((1, (1, 1)), object())
    adapter.start_workers()
    try:
        checking.wait()
        adapter.request_stop()
        assert adapter.shutdown_state == "STOPPING"
        assert not adapter.gate.is_set() and adapter.worker_stop.is_set()
        stamp = adapter.stop_requested_ns
        adapter.request_stop()
        assert stamp == adapter.stop_requested_ns
    finally:
        release.set()
        adapter.close()
    adapter.check_worker_errors()
    assert adapter.shutdown_state == "STOPPED" and adapter.workers_joined
    for end in adapter.worker_exit_ns.values():
        assert stamp <= adapter.stop_gate_closed_ns <= end <= adapter.stop_joined_ns
    adapter.output.fail.assert_not_called()
    adapter.authorization.register.assert_not_called()


@pytest.mark.parametrize("reason", [None, RegistrationClosed, LabError])
def test_stop_during_registration(reason):
    adapter = make_adapter()
    src = adapter.sources["audio"] = Mock()
    src.get_property.return_value = 0
    adapter.peer.gst.Buffer.new_allocate.return_value.fill.return_value = 1
    unit = SimpleNamespace(data=b"x", capture_ns=2, clock_low_ns=None, duration_ns=1)

    def register(*args):
        adapter.request_stop()
        if reason:
            raise reason("TEST")

    adapter.authorization.register.side_effect = register
    if reason is LabError:
        with pytest.raises(LabError, match="TEST"):
            adapter._push("audio", (1, (1, 1)), unit)
    else:
        adapter._push("audio", (1, (1, 1)), unit)
    adapter.authorization.register.assert_called_once()
    src.emit.assert_not_called()
    adapter.output.fail.assert_not_called()


def test_stop_preserves_prior_faults():
    adapter = make_adapter()
    adapter.output.current.return_value = False
    adapter._push("video", (1, (1, 1)), object())
    adapter.worker_errors["audio"] = "RUNTIME_TRANSPORT_WORKER_AUDIO"
    adapter.request_stop()
    adapter.close()
    adapter.output.fail.assert_called_once_with(
        adapter.session, "video", 1, (1, 1), "runtime_appsrc_stale"
    )
    with pytest.raises(LabError, match="RUNTIME_TRANSPORT_WORKER_AUDIO"):
        adapter.check_worker_errors()
