"""Einmalige native D10c-Sitzung, keine Python-Rückrufe aus dem C-Gate."""

import ctypes as ct
from threading import Event, local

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
        "stat": 2,
        "close": 0,
    }.items():
        fn = getattr(lib, "bc_" + name)
        fn.argtypes = [U] * count
        fn.restype = ct.c_int
    lib.bc_compare.argtypes = [U, U, ct.POINTER(U), U, U]
    lib.bc_compare.restype = ct.c_int
    lib.bc_capacity_close.argtypes = [U]
    lib.bc_capacity_close.restype = None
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


def compare_age(c_now, py_now, c_origin, py_origin, limit):
    """Nur Diagnose. Die laufende Freigabe nutzt immer die aktuelle Zeit."""
    result = {
        "c_check_ns": c_now,
        "python_check_ns": py_now,
        "delta_ns": py_now - c_now if py_now is not None else None,
        "limit_ns": limit,
        "c_age_ns": c_now - c_origin if c_origin else None,
        "python_age_ns": py_now - py_origin if py_origin and py_now is not None else None,
        "python_age_at_c_ns": c_now - py_origin if py_origin else None,
        "age_boundary_crossed": None,
        "same_origin": None,
        "age_equal_at_reference": None,
    }
    if c_origin and py_origin and py_now is not None:
        result["same_origin"] = c_origin == py_origin
        result["age_equal_at_reference"] = (0 <= c_now - c_origin <= limit) == (
            0 <= c_now - py_origin <= limit
        )
        result["age_boundary_crossed"] = (
            c_origin == py_origin and 0 <= c_now - c_origin <= limit < py_now - py_origin
        )
    return result


class RegistrationClosed(LabError):
    """Die Sitzung wurde vor der nativen Registrierung geschlossen."""


class NativeGate(RealRtpGate):
    def __init__(self, owner, live_check):
        super().__init__(live_check=live_check)
        self.samples = local()
        self.details = {}
        self.owner = owner
        self.lib = owner.stop.native
        self.shadow = owner.stop.shadow
        self.output = owner.output
        self.output.native_gate = self
        if hasattr(self.output.bridge, "bind_gate"):
            self.output.bridge.bind_gate(owner.stop, self)
        else:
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
            if hasattr(self.owner.stop, "until"):
                until = min(until, int(self.owner.stop.until * 1_000_000_000))
            self.lib.bc_grant(KINDS.index(kind), epoch, *token, until)

    def queue(self, kind, earliest):
        self.lib.bc_queue(KINDS.index(kind), earliest)

    def register(self, kind, pts, token, earliest):
        epoch, generation = token
        if not self.lib.bc_register(KINDS.index(kind), pts, epoch, *generation, earliest):
            if self.lib.bc_stat(0, 6) and not self.lib.bc_stat(0, 7):
                raise RegistrationClosed("RUNTIME_NATIVE_CLOSED")
            raise LabError("RUNTIME_NATIVE_REGISTER")

    def capacity_close(self, kind):
        self.lib.bc_capacity_close(KINDS.index(kind))

    def admit(self, kind, packets):
        index = KINDS.index(kind)
        self.samples.group = None
        allowed = super().admit(kind, packets)
        size = len(packets)
        points = (U * size)(*(pts for pts, _ in packets)) if 0 < size <= 4096 else None
        sample = self.samples.group
        capacity = sample[0] if sample and sample[2] == "runtime_appsrc_full" else 0
        passed = self.lib.bc_compare(index, allowed, points, size, capacity)
        if not passed and kind not in self.details and self.lib.bc_stat(index, 6):
            self._diagnose(kind, index, packets, allowed)
        return bool(passed)

    def _diagnose(self, kind, index, packets, allowed):
        # Nur bei der ersten Sperre je Spur zusätzliche ctypes-Aufrufe ausführen.
        now, origin, decision, reason, size, identical, first = (
            self.lib.bc_stat(index, field) for field in range(9, 16)
        )
        sample = self.samples.group
        py_now, py_origin, py_reason = sample or (None, None, self._fault or "no_group_check")
        self.details[kind] = {
            **compare_age(now, py_now, origin, py_origin, MAX_AGE_NS),
            "c_version": self.lib.bc_stat(index, 19),
            "compare_version": self.lib.bc_stat(index, 20),
            "capacity_transition": bool(self.lib.bc_stat(index, 21)),
            "c_allowed": bool(decision),
            "python_allowed": allowed,
            "c_reason": {
                0: "allowed" if decision else "prime",
                9: "group",
                10: "metadata_or_floor",
                11: "lease_grant_or_queue",
                12: "token_or_age",
                13: "unknown_pts",
            }.get(reason, "other"),
            "python_reason": py_reason,
            "c_group_size": size,
            "python_group_size": len(packets),
            "pts_and_size_equal": bool(identical),
            "c_first_pts_ns": first if size else None,
            "python_first_pts_ns": packets[0][0] if packets else None,
        }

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
        if self.shadow:
            result["shadow_diagnostic"] = self.details.copy()
        result["mode"] = "shadow" if self.shadow else "native"
        result["gate_version"] = self.lib.bc_stat(0, 16)
        result["native_closed_ns"] = self.lib.bc_stat(0, 17) or None
        result["capacity_close_kind"] = (None, *KINDS)[self.lib.bc_stat(0, 18)]
        result["capacity_transitions"] = {
            kind: self.lib.bc_stat(i, 21) for i, kind in enumerate(KINDS)
        }
        result["native_fault"] = self.lib.bc_stat(0, 7)
        reasons = (
            "none init open renew channel grant queue_channel register token "
            "packet_group header_or_pts lease_grant_or_queue age_or_token unknown_pts "
            "compare_pending compare_mode mismatch probe_release"
        ).split()
        fault = result["native_fault"]
        result["native_reason"] = reasons[fault] if fault < len(reasons) else "unknown"
        if not self.shadow:
            names = ("packets", "markers", "first_packet_ns", "first_marker_ns")
            names += ("max_fragments", "span_ns", "gap_ns", "partial", "pending_fragments")
            for field, name in enumerate(names, 22):
                result[name] = {kind: self.lib.bc_stat(i, field) for i, kind in enumerate(KINDS)}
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
