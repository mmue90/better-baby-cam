# SPDX-License-Identifier: GPL-3.0-or-later
"""D10c: nativer Audiopfad pro freigegebener Sitzung. Keine Python-Callbacks."""

import ctypes as ct
import logging
from functools import partial
from time import monotonic_ns
from weakref import finalize

import numpy as np

from babycam.media.d10b_alsa_clock import AlsaClockCapture, checked
from babycam.media.gst_opus import (
    FRAME_NS,
    MAX_ENCODED_PACKET_BYTES,
    EncodedOpusPacket,
    GstOpusPipeline,
    OpusPipelineError,
    PacketInfo,
    prepare_gstreamer,
)
from babycam.media.pcm_handoff import BLOCK_SAMPLES
from babycam.media.webrtc_lab import LabError

U = ct.c_uint64
P = ct.c_void_p
Result = ct.c_int


class Frame(ct.Structure):
    _fields_ = [
        ("index", U),
        ("capture_ns", U),
        ("received_ns", U),
        ("mono", ct.c_int32 * BLOCK_SAMPLES),
    ]

    @property
    def estimated_start_ns(self):
        return self.capture_ns

    @property
    def pts_ns(self):
        return self.index // BLOCK_SAMPLES * FRAME_NS


class Packet(ct.Structure):
    _fields_ = [
        ("pts", U),
        ("duration", U),
        ("size", U),
        ("data", ct.c_ubyte * MAX_ENCODED_PACKET_BYTES),
    ]


def pointer(obj):
    # Der Besitzer hält die GI-Referenz bis zum Ende des nativen Aufrufs.
    get = ct.pythonapi.PyCapsule_GetPointer
    get.argtypes = [ct.py_object, ct.c_char_p]
    get.restype = P
    return get(obj.__gpointer__, None)


class NativeAudio:
    def __init__(self, lib):
        self.lib = lib
        frame = ct.POINTER(Frame)
        for name, result, *args in (
            ("pcm_new", P, U, U),
            ("pcm_free", None, P),
            ("pcm_close", None, P),
            ("pcm_offer", Result, P, U, U, frame),
            ("pcm_take", Result, P, frame, U),
            ("pcm_stat", U, P, ct.c_uint),
            ("audio_open", Result, ct.c_char_p, U, ct.POINTER(P)),
            ("audio_close", Result, P),
            ("audio_read", Result, P, ct.c_uint, U, frame),
            ("feed_start", P, P, P, P, P),
            ("feed_stats", Result, P, ct.POINTER(U)),
            ("feed_stop", None, P),
            ("opus_push", Result, P, P, frame, U, ct.POINTER(U)),
            ("opus_pull", Result, P, P, ct.POINTER(Packet), U),
            ("video_submit", Result, P, ct.c_char_p, U, U, U, U),
            ("audio_submit", Result, P, ct.c_char_p, U, U),
        ):
            fn = getattr(lib, "bc_" + name)
            fn.argtypes = args
            fn.restype = result

    def options(self, buffer_ms):
        return {
            "capture_factory": partial(NativeCapture, self.lib, buffer_ms=buffer_ms),
            "opus_factory": partial(NativeOpus, self.lib),
            "opus_prepare": prepare_gstreamer,
        }

    def handoff(self, token):
        return NativeQueue(self.lib, token)

    def video(self, src, unit, pts):
        rc = self.lib.bc_video_submit(
            pointer(src), unit.data, len(unit.data), pts, unit.duration_ns, int(unit.keyframe)
        )
        if rc != 1:
            raise LabError("RUNTIME_VIDEO_PUSH")

    def submit(self, src, data, pts):
        if type(data) is not bytes or not 0 <= pts < 2**63:
            raise LabError("RUNTIME_APPSRC_PUSH")
        rc = self.lib.bc_audio_submit(pointer(src), data, len(data), pts)
        if rc < 0:
            raise LabError("RUNTIME_APPSRC_PUSH")
        return rc == 1


class NativeCapture(AlsaClockCapture):
    def __init__(self, lib, device, channel=0, *, buffer_ms):
        super().__init__(device, channel, buffer_ms=buffer_ms)
        self.lib = lib
        self.frame = Frame()
        self.samples = np.ctypeslib.as_array(self.frame.mono)
        self.samples.flags.writeable = False

    def __enter__(self):
        checked(
            self.lib.bc_audio_open(self.device.encode(), self.buffer_frames, ct.byref(self.handle)),
            "native_open",
        )
        return self

    def read(self):
        started = monotonic_ns()
        rc = self.lib.bc_audio_read(self.handle, self.channel, self.buffer_frames, self.frame)
        ended = monotonic_ns()
        if rc < 0 or ended - started >= 100_000_000:
            logging.getLogger(__name__).warning(
                "i4612 source=alsa mono_ns=%d elapsed_ms=%.3f rc=%d",
                ended,
                (ended - started) / 1e6,
                rc,
            )
        checked(rc, "native_read")
        # Ansicht nur bis zum nächsten read. Die Queue kopiert vor der Rückkehr.
        return self.samples, self.frame

    def close(self):
        if self.handle:
            handle, self.handle = self.handle, P()
            checked(self.lib.bc_audio_close(handle), "native_close")


class NativeQueue:
    def __init__(self, lib, token):
        self.generation = token
        self.lib = lib
        self.queue = lib.bc_pcm_new(token.source, token.component)
        if not self.queue:
            raise MemoryError("PCM-Queue")
        # close weckt nur auf. Der Speicher bleibt für parallele Aufrufe gültig.
        finalize(self, lib.bc_pcm_free, self.queue)

    @property
    def closed(self):
        return bool(self.lib.bc_pcm_stat(self.queue, 0))

    @property
    def fault(self):
        faults = (None, "pcm_sequence_gap", "pcm_queue_overflow")
        return faults[self.lib.bc_pcm_stat(self.queue, 1)]

    def diagnostics(self):
        return {
            "native_audio": True,
            "pcm_peak_blocks": self.lib.bc_pcm_stat(self.queue, 2),
            "pcm_offered": self.lib.bc_pcm_stat(self.queue, 3),
            "pcm_taken": self.lib.bc_pcm_stat(self.queue, 4),
            "pcm_fault": self.fault,
        }

    def offer_frame(self, source, index, frame):
        frame.index = index
        return bool(self.lib.bc_pcm_offer(self.queue, source, self.generation.component, frame))

    def take(self, generation, *, timeout=0):
        if generation != self.generation:
            return None
        frame = Frame()
        rc = self.lib.bc_pcm_take(self.queue, frame, int(timeout * 1_000_000_000))
        if rc < 0:
            raise RuntimeError("PCM-Wartefehler")
        return frame if rc else None

    def close(self):
        self.lib.bc_pcm_close(self.queue)


def check_opus(rc):
    if rc >= 0:
        return
    code = {
        -2: "opus_bus_error",
        -3: "opus_bus_eos",
        -4: "opus_pcm_fill",
        -5: "opus_push_flow",
        -6: "opus_appsrc_full",
        -7: "opus_caps_invalid",
        -8: "opus_payload_invalid",
    }.get(rc, "opus_pipeline_error")
    raise OpusPipelineError(code, "Native Opus-Verarbeitung fehlgeschlagen")


class NativeOpus(GstOpusPipeline):
    def __init__(self, lib):
        super().__init__()
        self.lib = lib
        self.packet = Packet()
        self.feed = None
        self.queue = None
        self.stats = (U * 7)()

    def start_feed(self, handoff):
        self.queue = handoff
        self.feed = self.lib.bc_feed_start(
            handoff.queue, self.source_ptr, self.bus_ptr, self.sink_ptr
        )
        if not self.feed:
            raise OpusPipelineError("opus_feed_start", "PCM-Worker fehlt")

    def read_feed(self):
        check_opus(self.lib.bc_feed_stats(self.feed, self.stats))
        self.origin, capture, received = self.stats[:3]
        self.appsrc_peak = self.stats[4]
        return self.origin, capture, received

    def close(self):
        if self.feed:
            self.lib.bc_feed_stop(self.feed)
            self.feed = self.queue = None
        super().close()

    def start(self):
        super().start()
        self.source_ptr = pointer(self.src)
        self.sink_ptr = pointer(self.sink)
        self.bus_ptr = pointer(self.bus)

    def push(self, block):
        if self.origin is None:
            self.origin = block.pts_ns
        level = U()
        rc = self.lib.bc_opus_push(self.source_ptr, self.bus_ptr, block, self.origin, level)
        self.appsrc_peak = max(self.appsrc_peak or 0, level.value)
        check_opus(rc)

    def pull_encoded(self, timeout_ns=0):
        packet = self.packet
        rc = self.lib.bc_opus_pull(self.sink_ptr, self.bus_ptr, packet, timeout_ns)
        check_opus(rc)
        if self.feed:
            self.read_feed()
        if not rc:
            return None
        if self.origin is None:
            raise OpusPipelineError("opus_payload_invalid", "Fehlender PCM-Ursprung")
        info = PacketInfo(packet.pts, packet.duration, packet.size)
        return EncodedOpusPacket(info, self.origin, ct.string_at(packet.data, packet.size))
