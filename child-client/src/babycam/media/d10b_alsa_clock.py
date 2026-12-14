"""Isolierter ALSA-Diagnosepfad mit PCM-Ringposition und MONOTONIC-Zeit."""

import ctypes as C
import errno
import re
from dataclasses import dataclass
from time import monotonic_ns

from babycam.media.audio import BLOCK_BYTES, BLOCK_FRAMES, decode_stereo
from babycam.media.d10b_clock import SECOND, TimingError, estimate_pcm_start


class Timespec(C.Structure):
    _fields_ = [("sec", C.c_long), ("nsec", C.c_long)]


@dataclass(frozen=True)
class CaptureTiming:
    status_ns: int
    avail_frames: int
    received_ns: int
    estimated_start_ns: int


def load_alsa():
    # Auf dem bisherigen 64-Bit-Pi geprüft werden; kein unsicheres time_t-ABI raten.
    if C.sizeof(C.c_long) != 8:
        raise TimingError("alsa_abi_unsupported")
    lib = C.CDLL("libasound.so.2")
    ptr, integer, uint, frames = C.c_void_p, C.c_int, C.c_uint, C.c_ulong
    signatures = {
        "pcm_open": (integer, C.POINTER(ptr), C.c_char_p, integer, integer),
        "pcm_close": (integer, ptr),
        "pcm_drop": (integer, ptr),
        "pcm_prepare": (integer, ptr),
        "pcm_start": (integer, ptr),
        "pcm_wait": (integer, ptr, integer),
        "pcm_state": (integer, ptr),
        "pcm_readi": (C.c_long, ptr, ptr, frames),
        "pcm_format_value": (integer, C.c_char_p),
        "pcm_hw_params_malloc": (integer, C.POINTER(ptr)),
        "pcm_hw_params_free": (None, ptr),
        "pcm_hw_params_any": (integer, ptr, ptr),
        "pcm_hw_params_set_access": (integer, ptr, ptr, integer),
        "pcm_hw_params_set_format": (integer, ptr, ptr, integer),
        "pcm_hw_params_set_channels": (integer, ptr, ptr, uint),
        "pcm_hw_params_set_rate": (integer, ptr, ptr, uint, integer),
        "pcm_hw_params_set_period_size": (integer, ptr, ptr, frames, integer),
        "pcm_hw_params_set_buffer_size": (integer, ptr, ptr, frames),
        "pcm_hw_params": (integer, ptr, ptr),
        "pcm_get_params": (integer, ptr, C.POINTER(frames), C.POINTER(frames)),
        "pcm_sw_params_malloc": (integer, C.POINTER(ptr)),
        "pcm_sw_params_free": (None, ptr),
        "pcm_sw_params_current": (integer, ptr, ptr),
        "pcm_sw_params_set_tstamp_mode": (integer, ptr, ptr, integer),
        "pcm_sw_params_set_tstamp_type": (integer, ptr, ptr, integer),
        "pcm_sw_params_set_avail_min": (integer, ptr, ptr, frames),
        "pcm_sw_params": (integer, ptr, ptr),
        "pcm_htimestamp": (integer, ptr, C.POINTER(frames), C.POINTER(Timespec)),
    }
    for name, signature in signatures.items():
        function = getattr(lib, "snd_" + name)
        function.restype = signature[0]
        function.argtypes = signature[1:]
    return lib


def checked(code, operation):
    if code < 0:
        # Fest definierte Operation und numerischer ALSA-Fehler, kein Fremdtext.
        raise TimingError(f"alsa_{operation}_{-code}")
    return code


class AlsaClockCapture:
    """Separater Test-Consumer, keine Änderung des bisherigen arecord-Backends."""

    def __init__(self, device, channel=0, *, buffer_ms=80):
        if not re.fullmatch(r"hw:(?:CARD=)?[A-Za-z0-9_]+,(?:DEV=)?[0-9]+", device):
            raise TimingError("alsa_device_invalid")
        if channel not in (0, 1) or buffer_ms not in (80, 160, 240):
            raise TimingError("alsa_config_invalid")
        self.device = device
        self.channel = channel
        self.buffer_frames = buffer_ms * 48
        self.handle = C.c_void_p()
        self.lib = None
        self.started = False

    def __enter__(self):
        self.lib = load_alsa()
        lib, handle = self.lib, self.handle
        # CAPTURE=1, NONBLOCK=1; keine automatische Recovery oder Formatkonvertierung.
        checked(lib.snd_pcm_open(C.byref(handle), self.device.encode(), 1, 1), "open")
        try:
            self._configure()
            checked(lib.snd_pcm_prepare(handle), "prepare")
            checked(lib.snd_pcm_start(handle), "start")
            self.started = True
        except BaseException:
            self.close()
            raise
        return self

    def _configure(self):
        lib, handle = self.lib, self.handle
        hw = C.c_void_p()
        checked(lib.snd_pcm_hw_params_malloc(C.byref(hw)), "hw_alloc")
        try:
            checked(lib.snd_pcm_hw_params_any(handle, hw), "hw_any")
            # RW_INTERLEAVED=3; exakte Rate, Periode, Puffer und Sampleformat.
            checked(lib.snd_pcm_hw_params_set_access(handle, hw, 3), "access")
            fmt = checked(lib.snd_pcm_format_value(b"S32_LE"), "format_value")
            checked(lib.snd_pcm_hw_params_set_format(handle, hw, fmt), "format")
            checked(lib.snd_pcm_hw_params_set_channels(handle, hw, 2), "channels")
            checked(lib.snd_pcm_hw_params_set_rate(handle, hw, 48000, 0), "rate")
            checked(lib.snd_pcm_hw_params_set_period_size(handle, hw, BLOCK_FRAMES, 0), "period")
            checked(lib.snd_pcm_hw_params_set_buffer_size(handle, hw, self.buffer_frames), "buffer")
            checked(lib.snd_pcm_hw_params(handle, hw), "hw_apply")
        finally:
            lib.snd_pcm_hw_params_free(hw)
        actual_buffer, actual_period = C.c_ulong(), C.c_ulong()
        checked(
            lib.snd_pcm_get_params(handle, C.byref(actual_buffer), C.byref(actual_period)),
            "get_params",
        )
        if (actual_buffer.value, actual_period.value) != (self.buffer_frames, BLOCK_FRAMES):
            raise TimingError("alsa_geometry_mismatch")
        sw = C.c_void_p()
        checked(lib.snd_pcm_sw_params_malloc(C.byref(sw)), "sw_alloc")
        try:
            checked(lib.snd_pcm_sw_params_current(handle, sw), "sw_current")
            checked(lib.snd_pcm_sw_params_set_tstamp_mode(handle, sw, 1), "timestamp_enable")
            checked(lib.snd_pcm_sw_params_set_tstamp_type(handle, sw, 1), "timestamp_monotonic")
            checked(lib.snd_pcm_sw_params_set_avail_min(handle, sw, BLOCK_FRAMES), "avail_min")
            checked(lib.snd_pcm_sw_params(handle, sw), "sw_apply")
        finally:
            lib.snd_pcm_sw_params_free(sw)

    def read(self):
        lib, handle = self.lib, self.handle
        data = C.create_string_buffer(BLOCK_BYTES)
        frames = 0
        deadline = monotonic_ns() + SECOND
        while frames < BLOCK_FRAMES:
            if monotonic_ns() >= deadline:
                raise TimingError("alsa_read_timeout")
            result = lib.snd_pcm_readi(handle, C.byref(data, frames * 8), BLOCK_FRAMES - frames)
            if result in (0, -errno.EAGAIN):
                checked(lib.snd_pcm_wait(handle, 50), "wait")
                continue
            checked(result, "read")
            if result > BLOCK_FRAMES - frames:
                raise TimingError("alsa_read_count")
            frames += result
        avail, stamp = C.c_ulong(), Timespec()
        checked(lib.snd_pcm_htimestamp(handle, C.byref(avail), C.byref(stamp)), "htimestamp")
        received = monotonic_ns()
        # RUNNING=3. Auch XRUN nach erfolgreichem Lesen darf nicht ignoriert werden.
        state = lib.snd_pcm_state(handle)
        if state == 4:  # SND_PCM_STATE_XRUN
            raise TimingError("alsa_status_xrun")
        if state != 3 or not 0 <= stamp.nsec < SECOND:
            raise TimingError("alsa_status_state")
        status = stamp.sec * SECOND + stamp.nsec
        estimated = estimate_pcm_start(status, avail.value, frames, self.buffer_frames, received)
        timing = CaptureTiming(status, avail.value, received, estimated)
        return decode_stereo(data.raw, self.channel), timing

    def close(self):
        if not self.handle:
            return
        handle, self.handle = self.handle, C.c_void_p()
        try:
            if self.started:
                checked(self.lib.snd_pcm_drop(handle), "drop")
        finally:
            self.started = False
            checked(self.lib.snd_pcm_close(handle), "close")

    def __exit__(self, *exc):
        self.close()
