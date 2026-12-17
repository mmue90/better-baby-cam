"""Echte GstPads ohne Netzwerk, Kamera oder Mikrofon. Je Modus ein Prozess."""

import sys
import time
from types import SimpleNamespace

import gi

from babycam.media.native.bindings import LabStop, NativeGate, enable_gate
from babycam.media.real_rtp_gate import install_rtp_gate


def main():
    gi.require_version("Gst", "1.0")
    from gi.repository import Gst

    Gst.init(None)
    mode, library = sys.argv[1:]
    capacity = mode == "capacity"
    if capacity:
        mode = "shadow"
    stop = LabStop()
    enable_gate(stop, library, mode)
    output = SimpleNamespace(bridge=SimpleNamespace())
    owner = SimpleNamespace(stop=stop, output=output, deadline=time.monotonic() + 10)

    def live_check(kind, pts):
        if capacity and pts == (101,):
            gate.capacity_close(kind)
            gate.samples.group = (time.monotonic_ns(), now, "runtime_appsrc_full")
            return False
        return all(p == 100 for p in pts)

    gate = NativeGate(owner, live_check)
    pipeline = Gst.parse_launch(
        "appsrc name=video_rtp ! fakesink name=v sync=false async=false "
        "appsrc name=audio_rtp ! fakesink name=a sync=false async=false"
    )
    sinks = [pipeline.get_by_name(k).get_static_pad("sink") for k in ("v", "a")]
    peer = SimpleNamespace(
        pipeline=pipeline,
        gst=Gst,
        peer=SimpleNamespace(get_static_pad=lambda key: sinks[int(key[-1])]),
    )
    probes = []
    install_rtp_gate(peer, gate, probes)
    received = []

    def observe(pad, info, *_args):
        received.append(info.get_buffer().pts)
        return Gst.PadProbeReturn.OK

    for pad in sinks:
        pad.add_probe(Gst.PadProbeType.BUFFER, observe)

    def send(kind, pts):
        header = bytes([128, 224 if kind == "video" else 225]) + bytes(10)
        buffer = Gst.Buffer.new_wrapped(header)
        buffer.pts = pts
        pipeline.get_by_name(kind + "_rtp").emit("push-buffer", buffer)

    def wait(predicate):
        deadline = time.monotonic() + 3
        while not predicate():
            assert time.monotonic() < deadline, gate.report()
            time.sleep(0.005)

    try:
        pipeline.set_state(Gst.State.PLAYING)
        for kind in ("video", "audio"):
            send(kind, 0)
        wait(gate.primed)
        assert not received
        now = time.monotonic_ns()
        output.started = now
        output.expires = now + 5_000_000_000
        gate.open(1)
        for kind in ("video", "audio"):
            gate.grant(kind, 1, (1, 1), output.expires)
            gate.register(kind, 100, (1, (1, 1)), time.monotonic_ns())
            send(kind, 100)
        wait(lambda: len(received) == 2)
        assert received == [100, 100]
        if mode == "shadow":
            assert gate.report()["compared"] == {"video": 2, "audio": 2}
        if capacity:
            gate.register("video", 101, (1, (1, 1)), now)
        send("video", 101)
        if not capacity:
            wait(lambda: gate.report()["native_fault"])
        if mode == "shadow":
            wait(lambda: "video" in gate.report()["shadow_diagnostic"])
    finally:
        gate.clear()
        pipeline.set_state(Gst.State.NULL)
    assert received == [100, 100]
    if mode == "shadow":
        detail = gate.report()["shadow_diagnostic"]["video"]
        assert detail["pts_and_size_equal"] and detail["c_first_pts_ns"] == 101
        if capacity:
            report = gate.report()
            assert report["native_fault"] == 0 and report["mismatches"]["video"] == 0
            assert report["capacity_close_kind"] == "video" and detail["capacity_transition"]
            assert detail["c_check_ns"] <= report["native_closed_ns"] <= detail["python_check_ns"]
        else:
            assert detail["c_reason"] == "unknown_pts"
    print(gate.report())


if __name__ == "__main__":
    main()
