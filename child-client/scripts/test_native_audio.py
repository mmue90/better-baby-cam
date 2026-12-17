"""Synthetische PCM-Blöcke durch Opus und eine lokale RTP-Pipeline schicken."""

import sys
from types import SimpleNamespace

from babycam.media.native.audio import Frame, NativeAudio
from babycam.media.native.bindings import load_library


def main():
    lib = load_library(sys.argv[1])
    audio = NativeAudio(lib)
    token = SimpleNamespace(source=2, component=1)
    queue = audio.handoff(token)
    options = audio.options(80)
    options["opus_prepare"]()
    opus = options["opus_factory"]()
    opus.start()
    gst = opus.gst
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
