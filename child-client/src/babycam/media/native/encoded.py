"""Native Ringverwaltung für I4.6. Python hält die Bytes bis zur Entnahme am Leben."""

import ctypes as ct
from weakref import finalize

U = ct.c_uint64
P = ct.c_void_p
FAULTS = {
    -1: "runtime_unit_invalid",
    -2: "before_floor",
    -3: "runtime_clock_invalid",
    -4: "runtime_unit_stale",
    -5: "runtime_sequence_invalid",
    -6: "waiting_idr",
    -7: "runtime_queue_overflow",
}


def bind(lib):
    for name, result, args in (
        ("new", P, [U]),
        ("free", None, [P]),
        ("clear", None, [P]),
        ("offer", ct.c_int, [P, ct.c_char_p] + [U] * 9),
        ("take", ct.c_int, [P, U]),
        ("stat", U, [P, U]),
    ):
        func = getattr(lib, "bc_encoded_" + name)
        func.argtypes = args
        func.restype = result
    return lib


class EncodedRing:
    def __init__(self, lib, kind):
        self.lib = lib
        self.ptr = lib.bc_encoded_new(int(kind == "audio"))
        if not self.ptr:
            raise MemoryError("Medienring")
        self.release = finalize(self, lib.bc_encoded_free, self.ptr)
        self.refs = [None] * 8

    def clear(self):
        self.lib.bc_encoded_clear(self.ptr)
        self.refs[:] = [None] * 8

    def __len__(self):
        return self.lib.bc_encoded_stat(self.ptr, 0)

    def oldest(self):
        return self.lib.bc_encoded_stat(self.ptr, 1)

    def offer(self, unit, earliest, now, floor, idr):
        index = self.lib.bc_encoded_offer(
            self.ptr,
            unit.data,
            len(unit.data),
            unit.sequence,
            unit.codec_pts_ns,
            unit.capture_ns,
            earliest,
            unit.received_ns,
            now,
            floor,
            int(bool(idr)),
        )
        if index < 0:
            return FAULTS[index]
        self.refs[index] = unit
        return None

    def take(self, now):
        index = self.lib.bc_encoded_take(self.ptr, now)
        if index < 0:
            return None
        unit = self.refs[index]
        self.refs[index] = None
        return unit

    def stats(self):
        names = "depth oldest_ns accepted taken rejected peak peak_bytes age_max_ns offer_ns take_ns"
        return {key: self.lib.bc_encoded_stat(self.ptr, i) for i, key in enumerate(names.split())}
