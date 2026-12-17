"""D10c-Integration: lokale Gates und tatsächliche Worker mit Hardware-Doubles."""

import time
from functools import partial
from threading import Event, Thread
from time import monotonic_ns, sleep
from types import SimpleNamespace

import pytest
from test_audio_components import Capture, Captures
from test_audio_components import Detectors as VoxDetectors
from test_component_runtime import connect, poll, wait
from test_opus_components import Codec, Codecs, both_active, ready_both
from test_video_components import Detectors as MotionDetectors
from test_video_components import Devices, EncoderDouble

from babycam.common.config import MediaConfig, SoundConfig
from babycam.media.audio_components import AudioComponents
from babycam.media.component_runtime import ComponentRuntime
from babycam.media.d10b_clock import ClockBracket
from babycam.media.gst_opus import FRAME_NS, EncodedOpusPacket, PacketInfo
from babycam.media.pcm_handoff import BLOCK_BYTES, PcmBlock
from babycam.media.rtp_fragment_trace import FragmentTrace
from babycam.media.runtime_encoded import (
    LEASE_NS,
    RuntimeEncodedOutput,
    audio_unit,
    video_unit,
)
from babycam.media.runtime_encoded_lab import LocalRuntimeSink
from babycam.media.video_components import VideoComponents
from babycam.media.video_encoder import EncodedFrame

IDR = b"\x00\x00\x01\x67\x42\xc0\x28\x00\x00\x01\x68\x01\x00\x00\x01\x65\x01"
DELTA = b"\x00\x00\x01\x41\x01"
OPUS = b"\x98" + bytes(79)
PAIR = (1, 1)


class Bridge:
    def __init__(self):
        self.epoch = 1
        self.grants = dict.fromkeys(("video", "audio"), PAIR)

    def authorization(self, kind):
        return self.epoch, self.grants[kind], None


def setup_output():
    clock = SimpleNamespace(now=1_000_000_000)
    bridge = Bridge()
    output = RuntimeEncodedOutput(bridge, clock=lambda: clock.now)
    return clock, bridge, output


def audio_packet(sequence, *, origin=7 * FRAME_NS):
    return EncodedOpusPacket(PacketInfo(sequence * FRAME_NS, FRAME_NS, len(OPUS)), origin, OPUS)


def offer_audio(output, session, clock, sequence, *, origin=1_000_000_000, epoch=1, gen=PAIR):
    return output.publish_audio(
        session, epoch, gen, audio_packet(sequence), sequence, origin, clock.now
    )


def test_d10b_video_bracket_and_d10c_audio_estimate(monkeypatch):
    bracket = ClockBracket(1_000_000_000, 1_000_001_000, 1_000_000_010)
    monkeypatch.setattr("babycam.media.runtime_encoded.sample_clocks", lambda: bracket)
    frame = EncodedFrame(IDR, 123_000, True, 980_001_000)
    video = video_unit(frame, 3)
    assert video.clock_low_ns == 980_000_000
    assert video.clock_high_ns == 980_000_010
    assert video.capture_ns == 980_000_005
    assert video.codec_pts_ns == 123_000_000
    audio = audio_unit(audio_packet(2), 2, 970_000_000, 1_020_000_000)
    assert audio.capture_ns == 1_010_000_000
    assert audio.codec_pts_ns == 40_000_000
    assert audio.clock_low_ns is None


def test_pcm_capture_time_optional_but_not_partially_defined():
    assert PcmBlock(1, 960, bytes(BLOCK_BYTES)).capture_ns is None
    block = PcmBlock(1, 960, bytes(BLOCK_BYTES), 100, 200)
    assert block.pts_ns == FRAME_NS
    assert (block.capture_ns, block.received_ns) == (100, 200)
    with pytest.raises(ValueError):
        PcmBlock(1, 960, bytes(BLOCK_BYTES), 100)
    with pytest.raises(ValueError):
        PcmBlock(1, 960, bytes(BLOCK_BYTES), 200, 100)


def test_no_session_no_output_and_no_pre_session_pcm():
    clock, _, output = setup_output()
    assert not offer_audio(output, None, clock, 0)
    session = output.begin()
    assert not offer_audio(output, session, clock, 0, origin=clock.now - 1)
    assert offer_audio(output, session, clock, 0)
    token, unit = output.take(session, "audio")
    assert output.current(session, "audio", token, unit)
    output.end(session)
    assert not output.current(session, "audio", token, unit)
    new_session = output.begin()
    assert not offer_audio(output, session, clock, 0)
    assert offer_audio(output, new_session, clock, 0)
    output.close()
    with pytest.raises(RuntimeError):
        output.begin()


def test_video_waits_for_idr_and_old_generation_retired(monkeypatch):
    clock, bridge, output = setup_output()
    session = output.begin()
    clock.now += FRAME_NS
    monkeypatch.setattr(
        "babycam.media.runtime_encoded.sample_clocks",
        lambda: ClockBracket(clock.now, clock.now, clock.now),
    )
    delta = EncodedFrame(DELTA, 0, False, clock.now)
    assert not output.publish_video(1, PAIR, delta, 0)
    clock.now += 40_000_000
    keyframe = EncodedFrame(IDR, 40_000, True, clock.now)
    assert output.publish_video(1, PAIR, keyframe, 1)
    token, unit = output.take(session, "video")
    assert output.current(session, "video", token, unit)
    output.retire("video", 1, PAIR)
    assert not output.current(session, "video", token, unit)
    assert not output.publish_video(1, PAIR, keyframe, 1)
    output.end(session)
    session = output.begin()
    assert not output.publish_video(1, PAIR, keyframe, 1)
    bridge.grants["video"] = (1, 2)
    clock.now += 40_000_000
    keyframe = EncodedFrame(IDR, 0, True, clock.now)
    assert output.publish_video(1, (1, 2), keyframe, 0)
    output.retire("video", 1, PAIR)
    assert output.take(session, "video") is not None


def test_ipc_revoke_discards_pending_and_claimed_data():
    clock, bridge, output = setup_output()
    session = output.begin()
    assert offer_audio(output, session, clock, 0)
    clock.now += FRAME_NS
    assert offer_audio(output, session, clock, 1)
    token, unit = output.take(session, "audio")
    bridge.grants["audio"] = None
    assert output.take(session, "audio") is None
    assert not output.current(session, "audio", token, unit)
    bridge.epoch = 2
    bridge.grants["audio"] = (1, 2)
    assert not offer_audio(output, session, clock, 1)
    assert offer_audio(output, session, clock, 1, epoch=2, gen=(1, 2))


def test_expired_session_cannot_renew_or_deliver():
    clock, _, output = setup_output()
    session = output.begin()
    assert offer_audio(output, session, clock, 0)
    clock.now += LEASE_NS
    assert not output.renew(session)
    assert output.take(session, "audio") is None
    assert output.report()["audio"]["queued"] == 0
    assert output.begin() is not session


def test_overflow_isolated_and_fault_count_survives_revocation(monkeypatch):
    clock, bridge, output = setup_output()
    session = output.begin()
    for sequence in range(8):
        clock.now = 1_000_000_000 + sequence * FRAME_NS
        assert offer_audio(output, session, clock, sequence)
    clock.now += FRAME_NS
    assert not offer_audio(output, session, clock, 8)
    assert output.take(session, "audio") is None
    assert output.report()["audio"]["fault"] == "runtime_queue_overflow"
    monkeypatch.setattr(
        "babycam.media.runtime_encoded.sample_clocks",
        lambda: ClockBracket(clock.now, clock.now, clock.now),
    )
    assert output.publish_video(1, PAIR, EncodedFrame(IDR, 0, True, clock.now), 0)
    assert output.take(session, "video") is not None
    bridge.grants["audio"] = None
    report = output.report()["audio"]
    assert report["fault"] is None
    assert report["faults"] == 1
    assert report["last_fault"] == "runtime_queue_overflow"


def test_invalid_video_clock_does_not_invalidate_audio():
    clock, _, output = setup_output()
    session = output.begin()
    assert not output.publish_video(1, PAIR, EncodedFrame(IDR, 0, True), 0)
    assert output.report()["video"]["fault"] == "runtime_video_timing"
    assert offer_audio(output, session, clock, 0)


class TimedEncoder(EncoderDouble):
    def read(self, timeout=0.05):
        super().read(timeout)
        sleep(0.03)
        first = self.count == 1
        return EncodedFrame(
            IDR if first else DELTA,
            (self.count - 1) * 40_000,
            first,
            time.clock_gettime_ns(time.CLOCK_BOOTTIME),
        )


class TimedCapture(Capture):
    def read(self):
        samples = super().read()
        sleep(0.01)
        now = monotonic_ns()
        return samples, SimpleNamespace(estimated_start_ns=now - FRAME_NS, received_ns=now)


class EncodedCodec(Codec):
    def pull(self):
        raise AssertionError("Im kodierten Pfad darf pull() nicht verwendet werden")

    def pull_encoded(self):
        info = super().pull()
        if info is None:
            return None
        return EncodedOpusPacket(info, self.origin, OPUS)


@pytest.mark.parametrize("reference_start", [False, True])
@pytest.mark.parametrize("lab_no_vox", [False, True])
@pytest.mark.parametrize("lab_no_motion", [False, True])
def test_runtime_delivers_both_and_revokes_video_independently(
    lab_no_motion, lab_no_vox, reference_start, monkeypatch
):
    devices, captures, codecs = Devices(), Captures(), Codecs()
    motion, vox = MotionDetectors(), VoxDetectors()
    first_video_push = Event() if reference_start else None
    trace = FragmentTrace()

    def encoder_factory(camera):
        instance = TimedEncoder(devices, camera)
        devices.encoders.append(instance)
        return instance

    def capture_factory(device, channel):
        instance = TimedCapture(captures)
        captures.instances.append(instance)
        return instance

    runtime = ComponentRuntime(
        MediaConfig(
            sound=SoundConfig(absolute_dbfs=-55),
            audio_start_timeout=0.1 if lab_no_motion or reference_start else 4.0,
        ),
        encoded_output=True,
        lab_no_motion=lab_no_motion,
        lab_no_vox=lab_no_vox,
        audio_start_event=first_video_push,
        fragment_trace=trace,
        encoder_factory=encoder_factory,
        capture_factory=capture_factory,
        video_factory=partial(
            VideoComponents, camera_factory=devices.camera, detector_factory=motion
        ),
        audio_factory=partial(AudioComponents, detector_factory=vox),
        opus_factory=lambda: EncodedCodec(codecs),
    )
    if lab_no_motion:

        def unexpected_copy(request):
            raise AssertionError("Keine Luma-Kopie im Motion-Isolationslabor")

        monkeypatch.setattr("babycam.media.video_components.copy_luma", unexpected_copy)
    sink = LocalRuntimeSink(runtime.output)
    try:
        runtime.start()
        sink.start()
        poll(runtime, devices)
        epoch = connect(runtime)
        if reference_start:

            def video_ready(records):
                response = runtime.bridge.exchange(epoch, (None, None))
                return response["off_ready"]["video"] is not None

            records = wait(runtime, devices, video_ready)
            video = tuple(records["h264"]["generation"])
            runtime.bridge.exchange(epoch, (video, None))

            def video_delivered(records):
                runtime.bridge.exchange(epoch, (video, None))
                return runtime.output.report()["video"]["consumed"] >= 1

            wait(runtime, devices, video_delivered)
            assert not runtime.audio_started and captures.opened == 0
            assert codecs.started == 0
            assert "capture_open" not in trace.report()["timeline"]
            # Das Signal repräsentiert die bestätigte native appsrc-Übergabe.
            first_video_push.set()

            def audio_ready(records):
                response = runtime.bridge.exchange(epoch, (video, None))
                return response["off_ready"]["audio"] is not None

            records = wait(runtime, devices, audio_ready)
            tokens = (video, tuple(records["opus"]["generation"]))
            assert runtime.audio_start_reason == "first_video_push"
        else:
            tokens = ready_both(runtime, devices, epoch)
        both_active(runtime, devices, epoch, tokens)
        status = poll(runtime, devices)["components"]
        assert status["camera"]["state"] == status["capture"]["state"] == "HEALTHY"
        timeline = trace.report()["timeline"]
        names = (
            "capture_start_request",
            "capture_open",
            "capture_healthy",
            "audio_grant",
            "opus_start",
            "opus_ready",
            "opus_active",
        )
        times = [timeline[name]["after_trace_start_ns"] for name in names]
        assert times == sorted(times)
        if reference_start:
            assert timeline["video_grant"]["after_trace_start_ns"] < times[0]
        if lab_no_vox:
            assert vox.created == 0
            assert runtime.audio._vox is None
            with runtime.audio._source.worker._consumer_lock:
                assert set(runtime.audio._source.worker._consumers) == {"opus"}
            assert status["vox"]["state"] == "UNAVAILABLE"
            assert status["vox"]["reason"] == "lab_vox_disabled"
            assert status["vox"]["generation"] is None
            assert status["vox"]["count"] == 0
            assert status["vox"]["active"] is None
            assert status["vox"]["last_event_at"] is None
            assert status["vox"]["progress_at"] is None
        else:
            assert vox.created == 1
            assert status["vox"]["state"] == "HEALTHY"
        if lab_no_motion:
            assert motion.created == 0
            assert runtime.video._source.worker.motion is None
            assert status["motion"]["state"] == "UNAVAILABLE"
            assert status["motion"]["reason"] == "lab_motion_disabled"
            assert status["motion"]["count"] == 0
            assert status["motion"]["active"] is None
            assert status["motion"]["progress_at"] is None
        else:
            assert motion.created == 1
            assert status["motion"]["state"] == "HEALTHY"

        def delivered(records):
            runtime.bridge.exchange(epoch, tokens)
            return all(item["consumed"] >= 3 for item in runtime.output.report().values())

        wait(runtime, devices, delivered)
        runtime.bridge.exchange(epoch, (None, tokens[1]))
        video_count = runtime.output.report()["video"]["accepted"]
        audio_count = runtime.output.report()["audio"]["accepted"]

        def video_off_audio_continues(records):
            runtime.bridge.exchange(epoch, (None, tokens[1]))
            return (
                records["h264"]["state"] == "OFF"
                and records["opus"]["state"] == "ACTIVE"
                and runtime.output.report()["audio"]["accepted"] > audio_count
            )

        wait(runtime, devices, video_off_audio_continues)
        report = runtime.output.report()
        assert report["video"]["accepted"] == video_count
        assert report["video"]["queued"] == 0
        assert not any(item["faults"] for item in report.values())
        assert devices.opened == captures.opened == 1
        assert devices.encoder_started == codecs.started == 1
    finally:
        try:
            sink.close()
        finally:
            runtime.close()
    assert sink.passed()
    assert devices.live == captures.live == codecs.live == 0


def test_data_arriving_between_take_and_wait_is_not_lost():
    clock, bridge, output = setup_output()
    session = output.begin()
    stop = Event()
    assert output.take(session, "audio") is None
    assert offer_audio(output, session, clock, 0)
    assert output.wait_for_data(session, "audio", stop, timeout=0)
    assert not output.wait_for_data(session, "video", stop, timeout=0)
    # Weckhinweis ersetzt keine IPC-Autorisierung.
    bridge.grants["audio"] = None
    assert output.take(session, "audio") is None


@pytest.mark.parametrize("reason", ["offer", "stop", "end", "close", "expiry"])
def test_waiter_wakes_on_data_or_session_end(monkeypatch, reason):
    clock, _, output = setup_output()
    session = output.begin()
    stop, parked = Event(), Event()
    result = []
    condition = output.available["audio"]
    original = condition.wait

    def wait(timeout):
        parked.set()
        return original(timeout)

    monkeypatch.setattr(condition, "wait", wait)
    worker = Thread(
        target=lambda: result.append(output.wait_for_data(session, "audio", stop, timeout=10)),
        daemon=True,
    )
    worker.start()
    try:
        assert parked.wait(2)
        if reason == "offer":
            assert offer_audio(output, session, clock, 0)
        elif reason == "stop":
            stop.set()
            output.wake_waiters()
        elif reason == "end":
            output.end(session)
            replacement = output.begin()
            assert offer_audio(output, replacement, clock, 0)
        elif reason == "close":
            output.close()
        else:
            clock.now += LEASE_NS
            assert not output.session_active(session)
        worker.join(timeout=2)
        assert not worker.is_alive()
        assert result == [reason == "offer"]
        if reason == "end":
            assert output.take(session, "audio") is None
            assert output.take(replacement, "audio") is not None
    finally:
        stop.set()
        output.wake_waiters()
        worker.join(timeout=2)


def test_only_empty_to_nonempty_track_notifies(monkeypatch):
    clock, _, output = setup_output()
    session = output.begin()
    notifications = []
    for kind, condition in output.available.items():
        original = condition.notify

        def notify(n=1, *, track=kind, notify_original=original):
            notifications.append(track)
            notify_original(n)

        monkeypatch.setattr(condition, "notify", notify)
    assert offer_audio(output, session, clock, 0)
    clock.now += FRAME_NS
    assert offer_audio(output, session, clock, 1)
    assert notifications == ["audio"]
    assert output.take(session, "audio") is not None
    assert output.take(session, "audio") is not None
    clock.now += FRAME_NS
    assert offer_audio(output, session, clock, 2)
    assert notifications == ["audio", "audio"]
