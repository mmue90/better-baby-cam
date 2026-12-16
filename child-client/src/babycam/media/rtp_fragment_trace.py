"""Begrenzte D10c-Startdiagnose, keine Medien- oder Paketaufzeichnung."""

from dataclasses import dataclass
from threading import Lock
from time import monotonic_ns

from babycam.media.d10b_sources import SourceProbeError, h264_nal_types

LIVE_AUS = 8
STAGES = ("gate_entry", "gate_admit", "gate_drop", "webrtc_sink")


@dataclass
class FragmentStats:
    packets: int = 0
    events: int = 0
    markers: int = 0
    first_ns: int | None = None
    last_ns: int | None = None
    first_marker_ns: int | None = None
    max_gap_ns: int = 0
    sequence_gaps: int = 0
    skipped_sequence_values: int = 0
    duplicate_or_backward: int = 0
    last_sequence: int | None = None

    def observe(self, header, now):
        if self.first_ns is None:
            self.first_ns = now
        if self.last_ns is not None:
            self.max_gap_ns = max(self.max_gap_ns, now - self.last_ns)
        self.last_ns = now
        self.packets += 1
        sequence = int.from_bytes(header[2:4], "big")
        if self.last_sequence is not None:
            delta = (sequence - self.last_sequence) & 0xFFFF
            if 1 < delta < 0x8000:
                self.sequence_gaps += 1
                self.skipped_sequence_values += delta - 1
            elif delta != 1:
                self.duplicate_or_backward += 1
        self.last_sequence = sequence
        if header[1] & 128:
            self.markers += 1
            if self.first_marker_ns is None:
                self.first_marker_ns = now

    def report(self, submitted):
        return {
            "packets": self.packets,
            "events": self.events,
            "markers": self.markers,
            "first_after_submit_ns": (
                None if self.first_ns is None else self.first_ns - submitted
            ),
            "last_after_submit_ns": (
                None if self.last_ns is None else self.last_ns - submitted
            ),
            "marker_after_submit_ns": (
                None if self.first_marker_ns is None else self.first_marker_ns - submitted
            ),
            "first_to_last_ns": None if self.first_ns is None else self.last_ns - self.first_ns,
            "first_to_marker_ns": (
                None if self.first_marker_ns is None else self.first_marker_ns - self.first_ns
            ),
            "max_observed_gap_ns": self.max_gap_ns,
            "sequence_gaps": self.sequence_gaps,
            "skipped_sequence_values": self.skipped_sequence_values,
            "duplicate_or_backward": self.duplicate_or_backward,
        }


class FragmentTrace:
    """Ein Vorlauf und acht Live-AUs, nur skalare Metadaten pro Stufe."""

    def __init__(self, *, clock=monotonic_ns):
        self.clock = clock
        self.lock = Lock()
        self.records = {}
        self.first_live_pts = self.first_live_ns = None
        self.live_count = 0
        self.finished = False
        self.failure = None
        self.revoked_ns = None

    def submit(self, pts, data, *, keyframe=None, capture_ns=None):
        # Nur ein Schreiber für Video; nach acht AUs kein erneutes NAL-Parsing.
        if self.finished or (pts != 0 and self.live_count >= LIVE_AUS):
            return
        try:
            types = h264_nal_types(data)
        except SourceProbeError:
            types = None
        now = self.clock()
        with self.lock:
            if pts in self.records or (pts != 0 and self.live_count >= LIVE_AUS):
                return
            if pts != 0:
                if self.first_live_ns is None:
                    self.first_live_ns, self.first_live_pts = now, pts
                self.live_count += 1
            self.records[pts] = {
                "index": self.live_count if pts else 0,
                "bytes": len(data),
                "nal_types": types,
                "keyframe": keyframe if keyframe is not None else types is not None and 5 in types,
                "submitted": now,
                "push_ok_ns": None,
                "capture_age_ns": None if capture_ns is None else now - capture_ns,
                "stages": {stage: FragmentStats() for stage in STAGES},
            }

    def pushed(self, pts):
        # Registrierung ist vor dem nativen Aufruf nötig; OK separat bestätigen.
        if pts not in self.records:
            return
        with self.lock:
            record = self.records.get(pts)
            if record is not None:
                record["push_ok_ns"] = self.clock()

    def observe(self, stage, packets):
        if self.finished:
            return
        now = self.clock()
        with self.lock:
            touched = set()
            for pts, header in packets:
                record = self.records.get(pts)
                if record is None or len(header) != 12:
                    continue
                stats = record["stages"][stage]
                stats.observe(header, now)
                if pts not in touched:
                    stats.events += 1
                    touched.add(pts)
            # Nach vollständigem Startfenster keine weitere Fragmentarbeit.
            if self.live_count == LIVE_AUS and all(
                record["stages"]["webrtc_sink"].markers
                for pts, record in self.records.items()
                if pts != 0
            ):
                self.finished = True

    def fail(self, kind, reason):
        with self.lock:
            if self.failure is None:
                self.failure = (kind, reason, self.clock())

    def revoke(self):
        with self.lock:
            if self.revoked_ns is None:
                self.revoked_ns = self.clock()

    def report(self):
        with self.lock:
            origin = self.first_live_ns

            def relative(value):
                return None if origin is None or value is None else value - origin

            return {
                "live_limit": LIVE_AUS,
                "window_complete": self.finished,
                "failure": (
                    None
                    if self.failure is None
                    else {
                        "kind": self.failure[0],
                        "reason": self.failure[1],
                        "after_first_live_submit_ns": relative(self.failure[2]),
                    }
                ),
                "revoked_after_first_live_submit_ns": relative(self.revoked_ns),
                "aus": [
                    {
                        "index": record["index"],
                        "prime": pts == 0,
                        "bytes": record["bytes"],
                        "nal_types": record["nal_types"],
                        "nal_count": (
                            None if record["nal_types"] is None else len(record["nal_types"])
                        ),
                        "keyframe": record["keyframe"],
                        "pts_offset_ns": None if pts == 0 else pts - self.first_live_pts,
                        "submit_offset_ns": relative(record["submitted"]) if pts else None,
                        "capture_age_ns": record["capture_age_ns"],
                        "push_ok_after_submit_ns": (
                            None
                            if record["push_ok_ns"] is None
                            else record["push_ok_ns"] - record["submitted"]
                        ),
                        "stages": {
                            stage: stats.report(record["submitted"])
                            for stage, stats in record["stages"].items()
                        },
                    }
                    for pts, record in self.records.items()
                ],
            }


def install_fragment_sink(peer, gate, pad, probes, trace):
    """Video-Sink-Eintritt beobachten; kein Nachweis nativer Push-Rückkehr."""
    gst = peer.gst

    def observe(_pad, info):
        if trace.finished:
            return gst.PadProbeReturn.OK
        try:
            if info.type & gst.PadProbeType.BUFFER_LIST:
                buffers = info.get_buffer_list()
                if not 1 <= buffers.length() <= 4096:
                    raise ValueError("fragment_group")
                packets = []
                for i in range(buffers.length()):
                    buffer = buffers.get(i)
                    packets.append((int(buffer.pts), buffer.extract_dup(0, 12)))
            else:
                buffer = info.get_buffer()
                packets = [(int(buffer.pts), buffer.extract_dup(0, 12))]
            trace.observe("webrtc_sink", packets)
            return gst.PadProbeReturn.OK
        except Exception:
            gate.fail()
            return gst.PadProbeReturn.DROP

    probe = pad.add_probe(gst.PadProbeType.BUFFER | gst.PadProbeType.BUFFER_LIST, observe)
    if not probe:
        from babycam.media.webrtc_lab import LabError

        raise LabError("REAL_FRAGMENT_PROBE")
    probes.append((pad, probe))
