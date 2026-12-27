"""Synthetische PCM-Blöcke durch Opus und eine lokale RTP-Pipeline schicken."""

import sys
from functools import partial
from threading import Event
from time import monotonic, monotonic_ns, sleep
from types import SimpleNamespace

from babycam.media.audio_components import AudioSourceWorker
from babycam.media.av_trace import AvTrace
from babycam.media.component_health import ComponentGeneration
from babycam.media.native.audio import Frame, NativeAudio, NativeCapture
from babycam.media.native.bindings import load_library
from babycam.media.opus_components import OpusWorker


def check_workers(audio, options):
    """Echte Supervisor-Worker mit synthetischer Quelle und echtem Opus."""
    delivered = Event()
    permit = Event()
    permit.set()
    sequences = []

    class Capture(NativeCapture):
        def __enter__(self):
            return self

        def read(self):
            sleep(0.02)
            self.frame.mono[0] = 123456
            self.frame.received_ns = monotonic_ns()
            self.frame.capture_ns = self.frame.received_ns - 20_000_000
            return self.samples, self.frame

    class Output:
        native_audio = audio

        def retire(self, *args):
            pass

        def producer_session(self, *args):
            return self

        def publish_audio(self, session, epoch, generation, packet, sequence, first, now):
            assert session is self and epoch == 3 and generation == (2, 1)
            assert first < now and packet.info.size == len(packet.data)
            sequences.append(sequence)
            if len(sequences) == 5:
                delivered.set()

    source = AudioSourceWorker(
        SimpleNamespace(device="hw:0,0", channel=1),
        2,
        3,
        source_factory=partial(Capture, audio.lib, buffer_ms=160),
        timed_capture=True,
    )
    source.start()
    try:
        until = monotonic() + 3
        while source.snapshot().state != "HEALTHY":
            assert monotonic() < until, source.snapshot()
            sleep(0.005)
        worker = OpusWorker(
            source,
            ComponentGeneration(2, 1),
            options["opus_factory"],
            permit.is_set,
            output=Output(),
            epoch=3,
        )
        worker.start()
        try:
            assert delivered.wait(3), worker.health.snapshot()
            assert worker.handoff.diagnostics()["pcm_taken"] >= 5
            assert worker.health.snapshot().state == "HEALTHY"
        finally:
            permit.clear()
            worker.request_stop()
            worker.thread.join(3)
        assert worker.finished and worker.cleanup_safe.is_set()
        assert worker.handoff.closed and not worker.handoff.fault
        assert sequences == list(range(len(sequences)))
    finally:
        source.close()


def check_native_feed(audio, options):
    """120 ms ohne Python-Abholung dürfen den PCM-Leser nicht blockieren."""
    token = SimpleNamespace(source=2, component=1)
    queue = audio.handoff(token)
    opus = options["opus_factory"]()
    try:
        opus.start()
        opus.start_feed(queue)
        frame = Frame()
        for i in range(6):
            frame.received_ns = monotonic_ns()
            frame.capture_ns = frame.received_ns - 20_000_000
            assert queue.offer_frame(2, (i + 1) * 960, frame)
            sleep(0.02)
        until = monotonic() + 1
        while queue.diagnostics()["pcm_taken"] < 6:
            assert monotonic() < until
            sleep(0.005)
        assert not queue.fault
        for _ in range(6):
            packet = opus.pull_encoded(500_000_000)
            assert packet and packet.pcm_origin_ns == 20_000_000
    finally:
        opus.close()
    assert queue.closed
    assert not queue.offer_frame(2, 7 * 960, frame)


def check_av_trace(lib, gst):
    """RTCP-Zugriff über GI und C im isolierten Test-Bin ohne Netzwerk prüfen."""
    peer = gst.Bin.new("peer")
    rtp = gst.ElementFactory.make("rtpbin", "rtpbin")
    peer.add(rtp)
    # Nur der Test stellt ein Pad bereit. Die Diagnose beobachtet vorhandene Pads.
    pad = rtp.request_pad_simple("send_rtcp_src_0")
    assert pad is not None
    probes = []
    try:
        trace = AvTrace(lib, SimpleNamespace(peer=peer, gst=gst), "", probes)
        assert trace.pads == len(probes) == 1
        assert probes[0][0] == pad
        trace.export(0, 0)
    finally:
        for target, probe in probes:
            target.remove_probe(probe)
        rtp.release_request_pad(pad)


def synthetic_idr(gst):
    pipeline = gst.parse_launch(
        "videotestsrc num-buffers=1 pattern=black ! "
        "video/x-raw,format=I420,width=320,height=240,framerate=25/1 ! "
        "openh264enc gop-size=1 ! h264parse ! "
        "video/x-h264,stream-format=byte-stream,alignment=au ! "
        "appsink name=encoded sync=false"
    )
    try:
        assert pipeline.set_state(gst.State.PLAYING) != gst.StateChangeReturn.FAILURE
        sample = pipeline.get_by_name("encoded").emit("try-pull-sample", 5 * gst.SECOND)
        assert sample is not None
        buffer = sample.get_buffer()
        # Der kleine Teststrom muss das vorab ausgehandelte Pi-Level signalisieren.
        data = bytearray(buffer.extract_dup(0, buffer.get_size()))
        start = data.index(b"\x00\x00\x01\x67") + 4
        assert data[start] == 66
        data[start : start + 3] = bytes.fromhex("42c028")
        return bytes(data)
    finally:
        assert pipeline.set_state(gst.State.NULL) != gst.StateChangeReturn.FAILURE


def check_standby(lib):
    """Echte ICE/DTLS-Aushandlung ohne Vorlauf und zwei getrennte A/V-Fenster."""
    from babycam.media.native.audio import pointer
    from babycam.media.real_media_profile import receiver_codec_preferences, sender_pipeline
    from babycam.media.real_media_sources import pipeline_running_time, probe_audio_prime
    from babycam.media.runtime_webrtc_lab import loopback_sdp
    from babycam.media.standby import PROFILE, Viewer, configure, prepare_sender
    from babycam.media.webrtc_lab import Peer

    configure(lib)
    sender = Peer(True, sender_pipeline=sender_pipeline(PROFILE))
    receiver = Peer(False, rtp_only=True)
    viewer = Viewer(lib, sender, 1, ("test", "test"))
    try:
        sender.bind_local_ice("127.0.0.1")
        receiver.bind_local_ice("127.0.0.1")
        prepare_sender(sender)
        sender.start()
        offer = loopback_sdp(sender.local("offer", prepared=True), "sendonly")
        receiver.configure_rtp_receiver(receiver_codec_preferences(offer, PROFILE))
        receiver.start()
        receiver.remote("offer", offer)
        sender.remote("answer", loopback_sdp(receiver.local("answer"), "recvonly"))
        sender.wait(lambda: sender.connected() and receiver.connected(), 12, "ICE_TIMEOUT")
        assert receiver.rtp_counts() == {"audio": 0, "video": 0}
        data = probe_audio_prime()
        video = synthetic_idr(sender.gst)
        video_lane = viewer.lanes["video"]
        video_src = pointer(viewer.sources["video"])
        src = pointer(viewer.sources["audio"])
        lane = viewer.lanes["audio"]
        for window in (1, 2):
            dropped = {t: lib.bc_lane_stat(t, 2) for t in viewer.lanes.values()}
            now = monotonic_ns()
            pts = pipeline_running_time(sender)
            for i in range(10):
                if i % 2 == 0:
                    assert lib.bc_lane_enqueue(
                        video_lane,
                        video_src,
                        video,
                        len(video),
                        pts + i * 20_000_000,
                        40_000_000,
                        1,
                        now + 500_000_000,
                        now + 500_000_000,
                    )
                assert lib.bc_lane_enqueue(
                    lane,
                    src,
                    data,
                    len(data),
                    pts + i * 20_000_000,
                    20_000_000,
                    0,
                    now + 500_000_000,
                    now + 500_000_000,
                )
                sleep(0.02)
            target = window * 10
            sender.wait(lambda t=target: lib.bc_lane_stat(lane, 0) >= t, 2, "LANE_TIMEOUT")
            sender.wait(lambda w=window: lib.bc_lane_stat(video_lane, 1) >= w * 5, 2, "IDR")
            viewer.started.update(("audio", "video"))
            viewer.close_path("audio")
            viewer.close_path("video")
            for kind, payload in (("audio", data), ("video", video)):
                buffer = sender.gst.Buffer.new_allocate(None, len(payload), None)
                buffer.fill(0, payload)
                buffer.pts = buffer.dts = pts + 200_000_000
                viewer.sources[kind].emit("push-buffer", buffer)
            for track in viewer.lanes.values():
                before = dropped[track]
                sender.wait(lambda t=track, b=before: lib.bc_lane_stat(t, 2) > b, 2, "DROP")
            assert lib.bc_lane_stat(lane, 0) == target
            assert not lib.bc_lane_enqueue(lane, src, data, len(data), pts, 1, 0, now, now)
            sleep(0.1)
            assert lib.bc_lane_stat(lane, 0) == target
            assert lib.bc_lane_stat(video_lane, 1) == window * 5
        sender.wait(lambda: receiver.rtp_counts()["audio"] > 10, 3, "RECEIVER_TIMEOUT")
        sender.wait(lambda: receiver.rtp_counts()["video"] > 5, 3, "VIDEO_TIMEOUT")
        print("I4.6 Bereitschaft, Sperrprobe und zwei A/V-Fenster bestanden", flush=True)
    except Exception:
        for msg in iter(sender.bus.pop, None):
            if msg.type == sender.gst.MessageType.ERROR:
                print(msg.parse_error())
        raise
    finally:
        viewer.release()
        sender.close()
        receiver.close()


def main():
    lib = load_library(sys.argv[1])
    audio = NativeAudio(lib)
    token = SimpleNamespace(source=2, component=1)
    queue = audio.handoff(token)
    options = audio.options(80)
    options["opus_prepare"]()
    check_native_feed(audio, options)
    check_workers(audio, options)
    check_standby(lib)
    opus = options["opus_factory"]()
    opus.start()
    gst = opus.gst
    check_av_trace(lib, gst)
    pipeline = gst.parse_launch(
        "appsrc name=audio_encoded is-live=true format=time block=false "
        "caps=audio/x-opus,channels=1,rate=48000,channel-mapping-family=0 "
        "! rtpopuspay pt=97 ! appsink name=out sync=false async=false"
    )
    src = pipeline.get_by_name("audio_encoded")
    sink = pipeline.get_by_name("out")
    try:
        assert pipeline.set_state(gst.State.PLAYING) != gst.StateChangeReturn.FAILURE
        frame = Frame()
        frame.capture_ns = 100
        frame.received_ns = 200
        assert not queue.offer_frame(1, 960, frame)
        previous = -1
        for i in range(10):
            assert queue.offer_frame(2, (i + 1) * 960, frame)
            block = queue.take(token, timeout=0.01)
            assert block.capture_ns == 100
            opus.push(block)
            packet = opus.pull_encoded(500_000_000)
            assert packet and packet.pcm_origin_ns == 20_000_000
            assert packet.info.pts > previous and packet.info.size == len(packet.data)
            previous = packet.info.pts
            pts = (i + 1) * 20_000_000
            assert audio.submit(src, packet.data, pts)
            sample = sink.emit("try-pull-sample", 500_000_000)
            assert sample and sample.get_buffer().pts == pts
            assert sample.get_buffer().extract_dup(1, 1)[0] & 127 == 97
        lib.bc_close()
        assert not audio.submit(src, packet.data, pts)
        assert not sink.emit("try-pull-sample", 10_000_000)
        assert queue.diagnostics()["pcm_taken"] == 10
    finally:
        queue.close()
        opus.close()
        pipeline.set_state(gst.State.NULL)


if __name__ == "__main__":
    main()
