"""Runtime-WebRTC-Vertrag ohne native Bibliotheken oder Medienhardware."""

from threading import Event, current_thread
from types import SimpleNamespace

import pytest
from test_real_rtp_gate import packet, prime
from test_runtime_encoded import IDR, PAIR, audio_packet, setup_output

from babycam.media.d10b_clock import ClockBracket
from babycam.media.encoded_handoff import MAX_AGE_NS
from babycam.media.gst_opus import FRAME_NS
from babycam.media.real_rtp_gate import RealRtpGate
from babycam.media.runtime_webrtc import RtpAuthorization, RuntimeWebRtcOutput
from babycam.media.runtime_webrtc_lab import answer_profile_summary, diagnostic_code, loopback_sdp
from babycam.media.video_encoder import EncodedFrame
from babycam.media.webrtc_lab import LabError, Peer


def test_rtp_gate_rechecks_grant_after_appsrc():
    clock, bridge, output = setup_output()
    session = output.begin()
    auth = RtpAuthorization(output)
    auth.bind(session)
    gate = RealRtpGate(live_check=auth.allowed)
    prime(gate)
    gate.open(100)
    auth.register("video", 100, (1, PAIR), clock.now)
    auth.register("audio", 101, (1, PAIR), clock.now)
    assert gate.admit("video", [packet(pts=100, marker=False), packet(pts=100)])
    bridge.grants["video"] = None
    assert not gate.admit("video", [packet(pts=100)])
    assert gate.admit("audio", [packet("audio", 101)])
    bridge.grants["video"] = (1, 2)
    auth.register("video", 200, (1, (1, 2)), clock.now)
    assert gate.admit("video", [packet(pts=200)])
    assert not gate.admit("video", [packet(pts=100), packet(pts=200)])
    assert gate.report()["live_packets_discarded"]["video"] == 3
    assert output.report()["video"]["fault"] == "runtime_rtp_discard"


def test_rtp_stale_packet_latches_only_affected_path():
    clock, _, output = setup_output()
    session = output.begin()
    auth = RtpAuthorization(output)
    auth.bind(session)
    auth.register("audio", 100, (1, PAIR), clock.now)
    clock.now += MAX_AGE_NS + 1
    assert not auth.allowed("audio", (100,))
    assert output.report()["audio"]["fault"] == "runtime_rtp_discard"
    assert output.report()["video"]["fault"] is None


def test_rtp_old_session_and_unknown_pts_never_authorized():
    clock, _, output = setup_output()
    session = output.begin()
    auth = RtpAuthorization(output)
    auth.bind(session)
    auth.register("video", 100, (1, PAIR), clock.now)
    output.end(session)
    output.begin()
    assert not auth.allowed("video", (100,))
    with pytest.raises(LabError, match="RUNTIME_RTP_UNKNOWN_PTS"):
        auth.allowed("video", (999,))


class Buffer:
    def __init__(self):
        self.pts = self.dts = self.duration = None

    @staticmethod
    def new_allocate(*args):
        return Buffer()

    def fill(self, offset, data):
        return len(data)

    def set_flags(self, flags):
        pass


class Src:
    def __init__(self, push):
        self.push = push

    def get_property(self, name):
        return 0

    def emit(self, name, buffer):
        assert name == "push-buffer"
        self.push(buffer)
        return "ok"


def test_adapter_common_pts_and_resume(monkeypatch):
    clock, bridge, output = setup_output()
    auth = RtpAuthorization(output)
    gate = RealRtpGate(live_check=auth.allowed)
    prime(gate)
    pushed = []

    def push(buffer):
        pushed.append(buffer.pts)
        assert gate.admit("audio", [packet("audio", buffer.pts)])

    src = Src(push)
    peer = SimpleNamespace(
        connected=lambda: True,
        tick=lambda: None,
        pipeline=SimpleNamespace(get_by_name=lambda name: src),
        gst=SimpleNamespace(Buffer=Buffer, FlowReturn=SimpleNamespace(OK="ok")),
    )
    monkeypatch.setattr("babycam.media.runtime_webrtc.monotonic_ns", lambda: clock.now)
    monkeypatch.setattr("babycam.media.runtime_webrtc.pipeline_running_time", lambda peer: 123)
    adapter = RuntimeWebRtcOutput(output, peer, gate, auth, "42c028")
    adapter.activate()
    session = adapter.session
    origin = clock.now
    assert output.publish_audio(session, 1, PAIR, audio_packet(0), 0, origin, clock.now)
    adapter.pump()
    assert pushed == [123]
    bridge.grants["audio"] = None
    adapter.pump()
    clock.now += 3 * FRAME_NS
    bridge.grants["audio"] = (1, 2)
    assert output.publish_audio(session, 1, (1, 2), audio_packet(0), 0, clock.now, clock.now)
    adapter.pump()
    assert pushed == [123, 123 + 3 * FRAME_NS]
    assert adapter.report()["generations"]["audio"] == 2
    assert not gate.admit("audio", [packet("audio", 123)])
    adapter.close()
    assert not gate.admit("audio", [packet("audio", pushed[-1])])


def sdp(address):
    fingerprint = ":".join(["AB"] * 32)
    return (
        "v=0\r\n"
        "m=video 5000 UDP/TLS/RTP/SAVPF 96\r\n"
        f"a=fingerprint:sha-256 {fingerprint}\r\n"
        f"a=candidate:1 1 UDP 123 {address} 5000 typ host\r\n"
        "a=sendonly\r\n"
        "m=audio 5000 UDP/TLS/RTP/SAVPF 97\r\n"
        "a=sendonly\r\n"
    )


def test_loopback_rejects_nonlocal_candidates_and_wrong_direction():
    assert loopback_sdp(sdp("127.0.0.1"), "sendonly")
    with pytest.raises(LabError, match="RUNTIME_LOOPBACK_CANDIDATE"):
        loopback_sdp(sdp("192.168.1.1"), "sendonly")
    with pytest.raises(LabError, match="RUNTIME_LOOPBACK_DIRECTION"):
        loopback_sdp(sdp("127.0.0.1"), "recvonly")


@pytest.mark.parametrize(
    ("message", "code"),
    [
        ("REAL_SDP_PROFILE", "REAL_SDP_PROFILE"),
        ("REAL_SDP_LEVEL_TOO_LOW_OR_INVALID", "REAL_SDP_LEVEL_TOO_LOW_OR_INVALID"),
        ("ICE-Gathering-Zeitlimit", "GST_ICE_GATHER_TIMEOUT"),
        ("GStreamer-SDP-Operation fehlgeschlagen", "GST_SDP_OPERATION"),
        ("fremder nativer SDP-Text", "LabError"),
    ],
)
def test_diagnostic_code_is_specific_without_raw_sdp(message, code):
    assert diagnostic_code(LabError(message)) == code


@pytest.mark.parametrize(
    ("fmtp", "summary"),
    [
        ("packetization-mode=1;profile-level-id=42E028", "42e028"),
        ("packetization-mode=1", "missing"),
        ("profile-level-id=private-native-text", "invalid"),
        ("profile-level-id=42e028;profile-level-id=42c028", "invalid"),
    ],
)
def test_answer_profile_summary_is_redacted(fmtp, summary):
    answer = f"m=video 9 UDP/TLS/RTP/SAVPF 96\r\na=fmtp:96 {fmtp}\r\n"
    assert answer_profile_summary(answer) == summary


@pytest.mark.parametrize("trace_enabled", [False, True])
def test_full_video_appsrc_does_not_block_audio(monkeypatch, trace_enabled):
    clock, bridge, output = setup_output()
    auth = RtpAuthorization(output)
    gate = RealRtpGate(live_check=auth.allowed)
    prime(gate)
    if trace_enabled:
        from babycam.media.rtp_fragment_trace import FragmentTrace

        gate.fragments = FragmentTrace(clock=lambda: clock.now)
    pushed = {"video": [], "audio": []}
    video = Src(lambda buffer: pushed["video"].append(buffer.pts))
    audio = Src(lambda buffer: pushed["audio"].append(buffer.pts))
    video.get_property = lambda name: 4 if name == "current-level-buffers" else 0
    sources = {"video_encoded": video, "audio_encoded": audio}
    peer = SimpleNamespace(
        connected=lambda: True,
        tick=lambda: None,
        pipeline=SimpleNamespace(get_by_name=sources.get),
        gst=SimpleNamespace(Buffer=Buffer, FlowReturn=SimpleNamespace(OK="ok")),
    )
    monkeypatch.setattr("babycam.media.runtime_webrtc.monotonic_ns", lambda: clock.now)
    monkeypatch.setattr("babycam.media.runtime_webrtc.pipeline_running_time", lambda peer: 123)
    monkeypatch.setattr(
        "babycam.media.runtime_encoded.sample_clocks",
        lambda: ClockBracket(clock.now, clock.now, clock.now),
    )
    adapter = RuntimeWebRtcOutput(output, peer, gate, auth, "42c028")
    adapter.activate()
    session = adapter.session
    origin = clock.now
    assert output.publish_video(1, PAIR, EncodedFrame(IDR, 0, True, origin), 0)
    for seq in range(3):
        clock.now = origin + seq * FRAME_NS
        assert output.publish_audio(session, 1, PAIR, audio_packet(seq), seq, origin, clock.now)
        adapter.pump()
    assert pushed["audio"] == [123, 123 + FRAME_NS, 123 + 2 * FRAME_NS]
    assert pushed["video"] == []
    assert output.report()["video"]["fault"] == "runtime_appsrc_full"
    assert output.report()["audio"]["fault"] is None
    assert adapter.pending["video"] is None
    assert adapter.report()["transport"]["video"]["capacity_waits"] == 1
    if trace_enabled:
        report = gate.fragments.report()
        assert report["first_capacity_wait"]["video"]["items"] == 4
        assert report["capacity_failures"]["video"]["attempt_index"] == 1
        assert report["capacity_failures"]["video"]["sequence"] == 0
        assert report["capacity_failures"]["video"]["trace_au_index"] is None
        assert report["capacity_failures"]["video"]["waited_ns"] == 2 * FRAME_NS
        assert report["failure"]["reason"] == "runtime_appsrc_full"
        assert "first_audio_push" in report["timeline"]
    bridge.grants["video"] = (1, 2)
    video.get_property = lambda name: 0
    clock.now += FRAME_NS
    assert output.publish_video(1, (1, 2), EncodedFrame(IDR, 0, True, clock.now), 0)
    adapter.pump()
    assert pushed["video"] == [123 + 3 * FRAME_NS]
    assert adapter.report()["transport"]["video"]["last_capacity_failure"]["items"] == 4
    adapter.close()


def test_native_rtp_sink_counts_are_monotonic_and_fail_closed():
    values = {"video": {"rendered": 0, "dropped": 0}, "audio": {"rendered": 0, "dropped": 0}}

    def branch(media):
        stats = SimpleNamespace(
            has_field=lambda name: name in values[media],
            get_value=lambda name: values[media][name],
        )
        sink = SimpleNamespace(get_property=lambda name: stats)
        return SimpleNamespace(get_by_name=lambda name: sink)

    receiver = SimpleNamespace(
        rtp_only=True,
        branches={media: branch(media) for media in values},
        counts=dict.fromkeys(values, 0),
    )
    assert Peer.rtp_counts(receiver) == {"video": 0, "audio": 0}
    values["video"]["rendered"] = 20
    values["audio"]["rendered"] = 5
    assert Peer.rtp_counts(receiver) == {"video": 20, "audio": 5}
    values["audio"]["dropped"] = 1
    with pytest.raises(LabError, match="RUNTIME_RECEIVER_SINK_DROP"):
        Peer.rtp_counts(receiver)
    values["audio"]["dropped"] = 0
    values["video"]["rendered"] = 19
    with pytest.raises(LabError, match="RUNTIME_RECEIVER_STATS_REGRESSION"):
        Peer.rtp_counts(receiver)
    values["video"]["rendered"] = 20
    del values["audio"]["rendered"]
    with pytest.raises(LabError, match="RUNTIME_RECEIVER_STATS_UNAVAILABLE"):
        Peer.rtp_counts(receiver)


def test_first_rtp_latency_sample_per_pts():
    clock, _, output = setup_output()
    session = output.begin()
    auth = RtpAuthorization(output, clock=lambda: clock.now)
    auth.bind(session)
    capture = clock.now
    clock.now += 70_000_000
    auth.register("video", 100, (1, PAIR), capture)
    clock.now += 40_000_000
    assert auth.allowed("video", (100, 100))
    clock.now += 30_000_000
    assert auth.allowed("video", (100,))
    assert auth.latency_report()["video"] == {
        "first_rtp_samples": 1,
        "capture_to_rtp_max_ns": 110_000_000,
        "submit_to_rtp_max_ns": 40_000_000,
    }
    clock.now = capture + MAX_AGE_NS + 1
    assert not auth.allowed("video", (100,))
    assert auth.latency_report()["video"]["first_rtp_samples"] == 1


@pytest.fixture
def threaded_adapter(monkeypatch):
    clock, bridge, output = setup_output()
    auth = RtpAuthorization(output, clock=lambda: clock.now)
    gate = RealRtpGate(live_check=auth.allowed)
    prime(gate)
    video = Src(lambda buffer: None)
    audio = Src(lambda buffer: None)
    sources = {"video_encoded": video, "audio_encoded": audio}
    peer = SimpleNamespace(
        connected=lambda: True,
        tick=lambda: None,
        pipeline=SimpleNamespace(get_by_name=sources.get),
        gst=SimpleNamespace(Buffer=Buffer, FlowReturn=SimpleNamespace(OK="ok")),
    )
    monkeypatch.setattr("babycam.media.runtime_webrtc.monotonic_ns", lambda: clock.now)
    monkeypatch.setattr("babycam.media.runtime_webrtc.pipeline_running_time", lambda peer: 123)
    monkeypatch.setattr(
        "babycam.media.runtime_encoded.sample_clocks",
        lambda: ClockBracket(clock.now, clock.now, clock.now),
    )
    adapter = RuntimeWebRtcOutput(output, peer, gate, auth, "42c028")
    yield adapter, clock, bridge, video, audio
    adapter.close()


def offer_both(adapter, clock):
    output = adapter.output
    assert output.publish_video(1, PAIR, EncodedFrame(IDR, 0, True, clock.now), 0)
    assert output.publish_audio(adapter.session, 1, PAIR, audio_packet(0), 0, clock.now, clock.now)


def test_transport_workers_independent_of_blocked_native_video_and_owner(threaded_adapter):
    adapter, clock, _, video, audio = threaded_adapter
    entered, release, audio_sent = Event(), Event(), Event()
    names = {}

    def push_video(buffer):
        names["video"] = current_thread().name
        entered.set()
        assert release.wait(5)

    def push_audio(buffer):
        names["audio"] = current_thread().name
        assert adapter.gate.admit("audio", [packet("audio", buffer.pts)])
        audio_sent.set()

    video.push = push_video
    audio.push = push_audio
    adapter.activate()
    offer_both(adapter, clock)
    assert not entered.is_set() and not audio_sent.is_set()
    adapter.start_workers()
    try:
        assert entered.wait(2)
        # Kein Pump und kein Owner-Tick nötig, selbst wenn Video in push-buffer hängt.
        assert audio_sent.wait(2)
        adapter.check_workers()
        assert names == {
            "video": "babycam-video-transport",
            "audio": "babycam-audio-transport",
        }
        with pytest.raises(LabError, match="RUNTIME_TRANSPORT_MIXED_MODE"):
            adapter.pump()
        with pytest.raises(LabError, match="RUNTIME_TRANSPORT_START"):
            adapter.start_workers()
    finally:
        release.set()
        adapter.close()
    report = adapter.report()
    assert report["submitted"] == {"video": 1, "audio": 1}
    assert report["worker_errors"] == {"video": None, "audio": None}
    assert report["workers_joined"]
    assert report["transport_mode"] == "workers"
    assert not adapter.gate.is_set()


def test_worker_error_revokes_gate_and_is_visible_to_owner(threaded_adapter):
    adapter, clock, _, video, _ = threaded_adapter

    def fail(buffer):
        raise RuntimeError("Nicht protokollierter nativer Fehlertext")

    video.push = fail
    adapter.activate()
    offer_both(adapter, clock)
    adapter.start_workers()
    adapter.workers["video"].join(timeout=2)
    assert not adapter.workers["video"].is_alive()
    with pytest.raises(LabError, match="RUNTIME_TRANSPORT_WORKER_VIDEO"):
        adapter.check_workers()
    assert not adapter.gate.is_set()
    adapter.close()
    report = adapter.report()
    assert report["worker_errors"]["video"] == "RUNTIME_TRANSPORT_WORKER_VIDEO"
    assert report["workers_joined"]


def test_worker_join_timeout_is_fail_closed(threaded_adapter, monkeypatch):
    adapter, clock, _, video, _ = threaded_adapter
    entered, release = Event(), Event()

    def push(buffer):
        entered.set()
        assert release.wait(5)
        # Ein schon begonnener nativer Push darf nach Widerruf nicht mehr durch das Gate.
        assert not adapter.gate.admit("video", [packet(pts=buffer.pts)])

    video.push = push
    adapter.activate()
    offer_both(adapter, clock)
    adapter.start_workers()
    try:
        assert entered.wait(2)
        monkeypatch.setattr("babycam.media.runtime_webrtc.WORKER_JOIN_SECONDS", 0.02)
        with pytest.raises(LabError, match="RUNTIME_TRANSPORT_JOIN_TIMEOUT"):
            adapter.close()
        assert not adapter.gate.is_set()
        assert not adapter.output.session_active(adapter.session)
        assert not adapter.report()["workers_joined"]
    finally:
        release.set()
        monkeypatch.setattr("babycam.media.runtime_webrtc.WORKER_JOIN_SECONDS", 2.0)
        adapter.close()
    assert adapter.report()["workers_joined"]


def test_idle_workers_wake_on_producer_without_polling(threaded_adapter, monkeypatch):
    adapter, clock, _, video, audio = threaded_adapter
    parked = {kind: Event() for kind in ("video", "audio")}
    sent = {kind: Event() for kind in parked}
    # Der Fallback darf in diesem Test nicht zum Medienfortschritt beitragen.
    monkeypatch.setattr("babycam.media.runtime_webrtc.WORKER_IDLE_SECONDS", 10)
    for kind, condition in adapter.output.available.items():
        original = condition.wait

        def wait(timeout, *, track=kind, wait_original=original):
            parked[track].set()
            return wait_original(timeout)

        monkeypatch.setattr(condition, "wait", wait)
    video.push = lambda buffer: sent["video"].set()
    audio.push = lambda buffer: sent["audio"].set()
    adapter.activate()
    adapter.start_workers()
    try:
        assert all(event.wait(2) for event in parked.values())
        assert adapter.output.publish_video(1, PAIR, EncodedFrame(IDR, 0, True, clock.now), 0)
        assert sent["video"].wait(2)
        assert not sent["audio"].is_set()
        assert adapter.output.publish_audio(
            adapter.session, 1, PAIR, audio_packet(0), 0, clock.now, clock.now
        )
        assert sent["audio"].wait(2)
    finally:
        adapter.close()
    report = adapter.report()
    assert report["worker_wait_mode"] == "event"
    assert report["workers_joined"]
    assert report["submitted"] == {"video": 1, "audio": 1}
    for track in report["transport"].values():
        assert track["idle_data_ready"] == 1
        assert track["capacity_retry_sleeps"] == 0


def test_pending_capacity_retry_does_not_need_another_producer_wake(threaded_adapter, monkeypatch):
    adapter, clock, _, video, _ = threaded_adapter
    sent = Event()
    levels = iter((4, 0))

    def level(name):
        return next(levels, 0) if name == "current-level-buffers" else 0

    monkeypatch.setattr("babycam.media.runtime_webrtc.WORKER_IDLE_SECONDS", 10)
    video.get_property = level
    video.push = lambda buffer: sent.set()
    adapter.activate()
    assert adapter.output.publish_video(1, PAIR, EncodedFrame(IDR, 0, True, clock.now), 0)
    adapter.start_workers()
    try:
        # Kein zweites Angebot: die ausstehende AU benötigt nur native Kapazität.
        assert sent.wait(2)
    finally:
        adapter.close()
    report = adapter.report()
    assert report["submitted"]["video"] == 1
    assert report["transport"]["video"]["capacity_retry_sleeps"] == 1
    assert report["output"]["video"]["faults"] == 0


def test_runtime_fragment_registration_precedes_push(threaded_adapter):
    from babycam.media.rtp_fragment_trace import FragmentTrace

    adapter, clock, _, video, _ = threaded_adapter
    trace = adapter.gate.fragments = FragmentTrace(clock=lambda: clock.now)

    def push(buffer):
        assert buffer.pts in trace.records
        assert adapter.gate.admit("video", [packet(pts=buffer.pts)])

    video.push = push
    adapter.activate()
    assert adapter.output.publish_video(1, PAIR, EncodedFrame(IDR, 0, True, clock.now), 0)
    adapter.pump()
    assert trace.report()["aus"][0]["push_ok_after_submit_ns"] == 0
    assert trace.report()["aus"][0]["nal_types"] == (7, 8, 5)
    assert adapter.report()["submitted"]["video"] == 1


@pytest.mark.parametrize("flow_ok", [True, False])
def test_first_video_push_signal_only_after_native_success(threaded_adapter, flow_ok):
    adapter, clock, _, video, _ = threaded_adapter
    adapter.activate()

    def emit(name, buffer):
        assert name == "push-buffer"
        assert not adapter.first_push["video"].is_set()
        return "ok" if flow_ok else "error"

    video.emit = emit
    assert adapter.output.publish_video(1, PAIR, EncodedFrame(IDR, 0, True, clock.now), 0)
    try:
        if flow_ok:
            adapter.pump()
        else:
            with pytest.raises(LabError, match="RUNTIME_APPSRC_PUSH"):
                adapter.pump()
        assert adapter.first_push["video"].is_set() == flow_ok
        assert not adapter.first_push["audio"].is_set()
    finally:
        adapter.close()
