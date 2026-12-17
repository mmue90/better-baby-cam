"""Einmalige native D10c-Sitzung, keine Python-Rückrufe aus dem C-Gate."""

import ctypes as ct
from threading import Event

from babycam.common.protocol import STATUS_MAX_AGE
from babycam.common.protocol_v5 import GAPS, PATHS
from babycam.media.encoded_handoff import MAX_AGE_NS
from babycam.media.real_rtp_gate import RealRtpGate
from babycam.media.webrtc_lab import LabError

KINDS = ("video", "audio")
U = ct.c_uint64


def load_library(path):
    lib = ct.CDLL(path)
    for name, count in {
        "init": 2,
        "open": 4,
        "renew": 1,
        "grant": 5,
        "queue": 2,
        "register": 6,
        "compare": 2,
        "stat": 2,
        "close": 0,
    }.items():
        fn = getattr(lib, "bc_" + name)
        fn.argtypes = [U] * count
        fn.restype = ct.c_int
    lib.bc_close.restype = None
    lib.bc_stat.restype = U
    lib.bc_attach.argtypes = [ct.c_void_p, U]
    lib.bc_attach.restype = U
    return lib


def expiry(status, kind, lease):
    # Gleiche Zeitgrenzen wie protocol_v5.fresh, konservativ abgerundet.
    limit = min(lease, status["published_at"] + STATUS_MAX_AGE)
    for name in PATHS[kind]:
        record = status["components"][name]
        limit = min(limit, record["observed_at"] + STATUS_MAX_AGE)
        if record["state"] != "OFF":
            key = "state_since" if record["state"] == "STARTING" else "progress_at"
            limit = min(limit, record[key] + GAPS[name])
    return int(limit * 1_000_000_000)


class LabStop(Event):
    native = None

    def set(self):
        if self.native is not None:
            self.native.bc_close()
        super().set()


class NativeGate(RealRtpGate):
    def __init__(self, owner, live_check):
        super().__init__(live_check=live_check)
        self.owner = owner
        self.lib = owner.stop.native
        self.shadow = owner.stop.shadow
        self.output = owner.output
        self.output.native_gate = self
        self.output.bridge.native_gate = self

    def attach(self, pad, kind):
        pointer = ct.pythonapi.PyCapsule_GetPointer
        pointer.argtypes = [ct.py_object, ct.c_char_p]
        pointer.restype = ct.c_void_p
        return self.lib.bc_attach(pointer(pad.__gpointer__, None), KINDS.index(kind))

    def grant(self, kind, epoch, token, until):
        if token is None:
            self.lib.bc_grant(KINDS.index(kind), 0, 0, 0, 0)
        else:
            if any(not 0 < n < 2**64 for n in (epoch, *token)):
                self.clear()
                raise LabError("RUNTIME_NATIVE_TOKEN")
            self.lib.bc_grant(KINDS.index(kind), epoch, *token, until)

    def queue(self, kind, earliest):
        self.lib.bc_queue(KINDS.index(kind), earliest)

    def register(self, kind, pts, token, earliest):
        epoch, generation = token
        if not self.lib.bc_register(KINDS.index(kind), pts, epoch, *generation, earliest):
            raise LabError("RUNTIME_NATIVE_REGISTER")

    def admit(self, kind, packets):
        allowed = super().admit(kind, packets)
        return bool(self.lib.bc_compare(KINDS.index(kind), allowed))

    def check(self):
        super().check()
        if self.lib.bc_stat(0, 7):
            raise LabError("RUNTIME_NATIVE_GATE")

    def primed(self):
        self.check()
        return all(self.lib.bc_stat(k, 1) for k in range(2)) and (
            not self.shadow or super().primed()
        )

    def open(self, floor_ns):
        if not self.primed() or self.owner.stop.is_set():
            raise LabError("RUNTIME_NATIVE_PRIME")
        if not self.shadow:
            self._primed = dict.fromkeys(KINDS, True)
        super().open(floor_ns)
        limit = int(self.owner.deadline * 1_000_000_000)
        if not self.lib.bc_open(floor_ns, self.output.started, self.output.expires, limit):
            self.clear()
            raise LabError("RUNTIME_NATIVE_OPEN")

    def clear(self):
        self.lib.bc_close()
        super().clear()

    def fail(self):
        self.lib.bc_close()
        super().fail()

    def is_set(self):
        return super().is_set() and not self.lib.bc_stat(0, 6)

    def report(self):
        result = super().report()
        result["mode"] = "shadow" if self.shadow else "native"
        result["native_fault"] = self.lib.bc_stat(0, 7)
        for field, name in enumerate(
            (
                "prime_packets_discarded",
                "prime_complete",
                "admitted_buffer_events",
                "live_packets_discarded",
                "compared",
                "mismatches",
            )
        ):
            if field >= 4 or not self.shadow:
                result[name] = {kind: self.lib.bc_stat(i, field) for i, kind in enumerate(KINDS)}
        return result


def enable_gate(stop, library, mode):
    lib = load_library(library)
    if not lib.bc_init(mode == "shadow", MAX_AGE_NS):
        raise LabError("RUNTIME_NATIVE_INIT")
    stop.shadow = mode == "shadow"
    stop.native = lib
    if stop.is_set():
        lib.bc_close()
        raise LabError("RUNTIME_ANDROID_CANCELLED")
