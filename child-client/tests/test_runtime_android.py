"""D10c-Runtime-Android: Freigabe und Cleanup mit Doubles, ohne Hardware oder Netzwerk."""

import shutil
import subprocess
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest
from test_real_rtp_gate import prime
from test_runtime_encoded import PAIR, setup_output

from babycam.media import runtime_android as android
from babycam.media import runtime_android_host as host
from babycam.media.real_lab_profile import RealLabProfile
from babycam.media.runtime_webrtc import RtpAuthorization
from babycam.media.webrtc_lab import LabError

TOKENS = dict.fromkeys(("video", "audio"), (1, PAIR))


@pytest.fixture
def session_setup(monkeypatch):
    events = []
    state = SimpleNamespace(
        grants=(1, PAIR, PAIR, "CONNECTED"),
        lease=True,
        ready_error=False,
        command_error=None,
        join_error=False,
    )
    output = SimpleNamespace(
        bridge=SimpleNamespace(desired=lambda: state.grants),
        report=lambda: {kind: {"faults": 0} for kind in TOKENS},
        session_active=lambda session: state.lease,
    )
    commands = iter(("alive", "stop"))

    class Channel:
        def send(self, kind, value):
            assert kind == "offer"
            events.append("offer_sent")

        def receive(self, kind, timeout, tick, *, poll_interval=0.1):
            tick()
            if kind == "answer":
                return "answer-sdp"
            if kind == "ready15":
                assert not session.gate.is_set()
                if state.ready_error:
                    raise LabError("wrong_ready")
                events.append("ready_received")
                return None
            assert kind == ("alive", "stop")
            assert poll_interval == 0.005
            assert timeout > 0
            if state.command_error:
                raise state.command_error
            if getattr(state, "finish_startup", False):
                assert session.reference_ready.is_set()
                state.grants = (1, PAIR, PAIR, "CONNECTED")
                for event in session.adapter.first_push.values():
                    event.set()
            return next(commands)

    class Peer:
        def __init__(self, sender, *, sender_pipeline):
            assert sender
            events.append("peer_created")

        def bind_local_ice(self, address):
            assert address == "192.168.10.1"

        def start(self):
            events.append("peer_started")

        def local(self, kind):
            return "offer-sdp"

        def remote(self, kind, value):
            events.append("answer_applied")

        def wait(self, predicate, timeout, reason):
            assert predicate()

        def tick(self):
            pass

        def connected(self):
            return True

        def close(self):
            assert not session.gate.is_set()
            events.append("peer_closed")

    class Adapter:
        def __init__(self, output, peer, gate, authorization, profile):
            self.gate = gate
            self.session = object()
            self.first_push = {"video": Event(), "audio": Event()}

        def activate(self):
            assert "ready_received" in events
            self.gate.open(100)
            events.append("activate")

        def renew(self):
            events.append("renew")

        def start_workers(self):
            assert "activate" in events
            events.append("workers_start")

        def check_workers(self):
            assert self.gate.is_set()
            assert "workers_start" in events
            events.append("workers_check")

        def check_worker_errors(self):
            pass

        def request_stop(self):
            assert self.gate.is_set()
            self.gate.clear()
            events.append("stop_requested")

        def close(self):
            assert not self.gate.is_set()
            events.append("adapter_closed")
            if state.join_error:
                raise LabError("RUNTIME_TRANSPORT_JOIN_TIMEOUT")

        def report(self):
            return {"rtp": self.gate.report()}

    def collect(output, stop, *, timeout):
        assert timeout == android.PRIME_LIMIT
        events.append("prime_collected")
        return "42c028", b"video", b"audio", TOKENS

    monkeypatch.setattr(android, "collect_runtime_prime", collect)
    monkeypatch.setattr(android, "Peer", Peer)
    monkeypatch.setattr(android, "RuntimeWebRtcOutput", Adapter)
    monkeypatch.setattr(android, "sender_pipeline", lambda profile: "pipeline")
    monkeypatch.setattr(android, "validate_real_sdp", lambda sdp, profile: None)
    monkeypatch.setattr(android, "install_rtp_gate", lambda peer, gate, probes: None)
    monkeypatch.setattr(android, "prime_rtp", lambda peer, gate, *data: prime(gate))
    monkeypatch.setattr(
        android, "RealIceDiagnostics", lambda: SimpleNamespace(observe=lambda *a, **k: None)
    )
    session = android.RuntimeAndroidSession(
        output,
        Channel(),
        RealLabProfile(15),
        Event(),
        bind="192.168.10.1",
        client="192.168.10.2",
        route_check=lambda: events.append("route_checked"),
        sdp_check=lambda sdp, address, direction: sdp,
    )
    return session, state, events


def test_runtime_android_ready_alive_stop_and_cleanup(session_setup):
    session, _, events = session_setup
    session.run()
    assert session.stopped and session.cleanup_safe
    assert events.index("prime_collected") < events.index("offer_sent")
    assert events.index("answer_applied") < events.index("ready_received")
    assert events.index("ready_received") < events.index("activate")
    assert events.index("activate") < events.index("workers_start")
    assert events.count("renew") == 1
    assert events.index("workers_start") < events.index("stop_requested")
    assert events.index("stop_requested") < events.index("adapter_closed")
    assert events[-2:] == ["adapter_closed", "peer_closed"]
    assert session.report()["rtp"]["closed"] is True


def test_wrong_ready_never_activates(session_setup):
    session, state, events = session_setup
    state.ready_error = True
    with pytest.raises(LabError, match="wrong_ready"):
        session.run()
    assert "activate" not in events
    assert "workers_start" not in events
    assert session.cleanup_safe
    assert not session.stopped
    assert session.report()["rtp"]["admitted_buffer_events"] == {"video": 0, "audio": 0}


def test_expired_local_lease_cannot_be_renewed_by_alive(session_setup):
    session, state, events = session_setup
    state.lease = False
    with pytest.raises(LabError, match="RUNTIME_ANDROID_LEASE"):
        session.run()
    assert "renew" not in events
    assert session.cleanup_safe and not session.stopped
    assert not session.gate.is_set()


def test_signaling_eof_closes_gate_without_stop(session_setup):
    session, state, _ = session_setup
    state.command_error = EOFError()
    with pytest.raises(EOFError):
        session.run()
    assert session.cleanup_safe and not session.stopped
    assert not session.gate.is_set()


@pytest.mark.parametrize(
    "grants",
    [
        (2, PAIR, PAIR, "CONNECTED"),
        (1, None, PAIR, "CONNECTED"),
        (1, PAIR, (1, 2), "CONNECTED"),
        (1, PAIR, PAIR, "EXPIRED"),
    ],
)
def test_grant_change_is_rejected(grants):
    with pytest.raises(LabError, match="RUNTIME_ANDROID_IPC_GRANT_CHANGED"):
        android.require_grants(SimpleNamespace(desired=lambda: grants), TOKENS)


def test_native_rtp_cannot_use_replacement_generation():
    clock, bridge, output = setup_output()
    session = output.begin()
    auth = RtpAuthorization(output, expected_tokens=TOKENS)
    auth.bind(session)
    auth.register("video", 100, (1, PAIR), clock.now)
    assert auth.allowed("video", (100,))
    bridge.epoch = 2
    auth.register("video", 101, (2, PAIR), clock.now)
    with pytest.raises(LabError, match="RUNTIME_RTP_GRANT_CHANGED"):
        auth.allowed("video", (101,))


@pytest.mark.parametrize("reference_start", [False, True])
@pytest.mark.parametrize("lab_no_vox", [False, True])
@pytest.mark.parametrize("lab_no_motion", [False, True])
@pytest.mark.parametrize("failure", [None, "transport", "hardware", "core", "ipc"])
def test_done_only_after_all_cleanup(
    monkeypatch, failure, lab_no_motion, lab_no_vox, reference_start
):
    events = []
    core_started = Event()

    class Runtime:
        def __init__(self, config, *, encoded_output, lab_no_motion, lab_no_vox, **kwargs):
            assert (kwargs.get("audio_start_event") is not None) == reference_start
            assert encoded_output
            events.append(("motion_mode", lab_no_motion))
            events.append(("vox_mode", lab_no_vox))
            self.output = object()
            self.bridge = object()
            self.failure_seen = False

        def start(self):
            if reference_start:
                assert "reference_ready" in events
            events.append("runtime_start")

        def poll(self):
            pass

        def close(self):
            events.append("runtime_close")
            if failure == "hardware":
                raise LabError("RUNTIME_ANDROID_TEST_HARDWARE")

    class Server:
        def __init__(self, path, bridge):
            self.failed = Event()
            assert path.parent.stat().st_mode & 0o077 == 0

        def start(self):
            events.append("ipc_start")

        def revoke(self):
            events.append("ipc_revoke")

        def close(self):
            events.append("ipc_close")
            if failure == "ipc":
                self.failed.set()

    class Session:
        def __init__(self, output, channel, lab, stop, **kwargs):
            self.stop = stop
            self.stopped = False
            self.cleanup_safe = False
            self.stage = "live"
            self.reference_ready = kwargs["reference_ready"]
            assert (kwargs["reference_prime"] is not None) == reference_start

        def run(self):
            if failure == "transport":
                raise EOFError()
            if reference_start:
                assert "runtime_start" not in events
                events.append("reference_ready")
                self.reference_ready.set()
                assert core_started.wait(2)
            self.stopped = self.cleanup_safe = True
            events.append("peer_close")

        def cancel(self):
            self.stop.set()
            events.append("gate_cancel")

        def report(self):
            return {}

    def stop_core(core):
        events.append("core_close")
        return 1 if failure == "core" else 0

    monkeypatch.setattr(host, "ComponentRuntime", Runtime)
    monkeypatch.setattr(host, "IpcServer", Server)
    monkeypatch.setattr(host, "RuntimeAndroidSession", Session)

    def start_core(*args, lab_no_motion, lab_no_vox, lab_reference_start=False):
        assert lab_reference_start == reference_start
        events.append(("core_motion_mode", lab_no_motion))
        events.append(("core_vox_mode", lab_no_vox))
        core_started.set()
        return SimpleNamespace(poll=lambda: None)

    monkeypatch.setattr(host, "start_core", start_core)
    monkeypatch.setattr(host, "stop_core", stop_core)
    monkeypatch.setattr(host, "probe_video_prime", lambda: ("42c028", b"video"))
    monkeypatch.setattr(host, "probe_audio_prime", lambda: b"audio")
    channel = SimpleNamespace(send=lambda kind: events.append(kind))
    result = host.run_authenticated_runtime(
        None,
        "config.yaml",
        channel,
        RealLabProfile(15),
        Event(),
        bind="192.168.10.1",
        client="192.168.10.2",
        route_check=lambda: None,
        sdp_check=lambda *a: None,
        error_code=lambda exc: type(exc).__name__,
        lab_no_motion=lab_no_motion,
        lab_no_vox=lab_no_vox,
        lab_reference_start=reference_start,
    )
    if reference_start and failure == "transport":
        assert result == 1
        assert "runtime_start" not in events and "done" not in events
        assert "runtime_close" in events
        return
    assert ("vox_mode", lab_no_vox) in events
    assert ("core_vox_mode", lab_no_vox) in events
    assert ("motion_mode", lab_no_motion) in events
    assert ("core_motion_mode", lab_no_motion) in events
    assert events.index("gate_cancel") < events.index("core_close")
    assert events.index("core_close") < events.index("ipc_revoke")
    assert events.index("runtime_close") < events.index("ipc_close")
    if failure is None:
        assert result == 0
        assert events[-1] == "done"
    else:
        assert result == 1
        assert "done" not in events


def test_runtime_runner_shell_syntax():
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("Bash nicht verfügbar")
    runner = Path(__file__).resolve().parents[1] / "scripts" / "test_android_runtime.sh"
    subprocess.run([bash, "-n", str(runner)], check=True)


def test_join_timeout_prevents_native_pipeline_cleanup(session_setup):
    session, state, events = session_setup
    state.join_error = True
    with pytest.raises(LabError, match="RUNTIME_TRANSPORT_JOIN_TIMEOUT"):
        session.run()
    assert "adapter_closed" in events
    assert "peer_closed" not in events
    assert not session.cleanup_safe
    assert not session.gate.is_set()
    assert session.report()["rtp"]["closed"] is True


def test_early_live_failure_reports_resources(session_setup):
    session, state, events = session_setup
    state.command_error = EOFError()
    with pytest.raises(EOFError):
        session.run()
    report = session.report()
    assert report["live_resources"]["elapsed_s"] >= 0
    assert report["live_resources"]["cpu_s"] >= 0
    assert report["transport_profile"] is None
    assert "peer_closed" in events
    assert session.cleanup_safe


def test_optional_profile_is_installed_and_reported(session_setup, monkeypatch):
    session, _, events = session_setup
    session.profile = android.TransportProfile()

    def install(peer, gate, probes, *, profile):
        assert profile is session.profile
        events.append("profile_probes")

    monkeypatch.setattr(android, "install_rtp_gate", install)
    monkeypatch.setattr(
        android,
        "install_stage_probes",
        lambda peer, gate, profile, probes: install(peer, gate, probes, profile=profile),
    )
    session.run()
    assert events.count("profile_probes") == 2
    assert events.index("profile_probes") < events.index("peer_started")
    assert session.report()["transport_profile"] is not None
    assert session.cleanup_safe


def test_fragment_opt_in_attaches_trace_and_reports(session_setup, monkeypatch):
    session, _, events = session_setup
    session.fragments = android.FragmentTrace()

    def install(peer, gate, probes):
        assert gate.fragments is session.fragments
        events.append("fragment_probe")

    monkeypatch.setattr(android, "install_rtp_gate", install)
    session.run()
    assert events.index("fragment_probe") < events.index("peer_started")
    assert session.report()["rtp_fragments"]["live_limit"] == 32
    assert "ready" in session.report()["rtp_fragments"]["timeline"]
    assert session.report()["transport_profile"] is None
    assert session.cleanup_safe


@pytest.mark.parametrize(
    "ready_error,finish_startup", [(False, True), (True, False), (False, False)]
)
def test_reference_session_requires_ready_and_both_first_pushes(
    session_setup, ready_error, finish_startup
):
    session, state, events = session_setup
    session.reference_start = True
    session.reference_prime = ("42c028", b"video", b"audio")
    session.reference_ready = Event()
    session.first_video_push = Event()
    state.grants = (0, None, None, "DISCONNECTED")
    state.ready_error = ready_error
    state.finish_startup = finish_startup
    if ready_error or not finish_startup:
        with pytest.raises(LabError):
            session.run()
        assert not session.stopped
    else:
        session.run()
        assert session.stopped and session.startup_complete
    assert session.cleanup_safe
    assert "prime_collected" not in events
    assert session.reference_ready.is_set() == (not ready_error)
    assert session.report()["reference_start_complete"] == finish_startup


def test_staged_authorization_pins_first_grants_and_rejects_replacement():
    clock, bridge, output = setup_output()
    bridge.desired = lambda: (
        bridge.epoch,
        bridge.grants["video"],
        bridge.grants["audio"],
        "CONNECTED",
    )
    bridge.grants["audio"] = None
    auth = RtpAuthorization(output, staged=True)
    auth.bind(output.begin())
    auth.observe_startup_grants()
    auth.register("video", 100, (1, PAIR), clock.now)
    assert auth.allowed("video", (100,))
    with pytest.raises(LabError):
        auth.observe_startup_grants(complete=True)
    bridge.grants["audio"] = PAIR
    auth.observe_startup_grants(complete=True)
    auth.register("audio", 100, (1, PAIR), clock.now)
    assert auth.allowed("audio", (100,))
    bridge.grants["video"] = (1, 2)
    with pytest.raises(LabError):
        auth.observe_startup_grants()
    with pytest.raises(LabError):
        auth.register("video", 101, (1, (1, 2)), clock.now)
    assert not auth.allowed("video", (100,))
