"""Begrenzte D10c-Startdiagnose, keine Medien- oder Paketaufzeichnung."""

from dataclasses import dataclass
from threading import Lock
from time import monotonic_ns, process_time_ns

from babycam.media.d10b_sources import SourceProbeError, h264_nal_types

LIVE_AUS = 32
STAGES = ("gate_entry", "gate_admit", "gate_drop", "webrtc_sink")
MILESTONES = frozenset(
    (
        "trace_start",
        "prime_submit",
        "prime_complete",
        "ready",
        "gate_open",
        "runtime_start",
        "video_grant",
        "first_video_submit",
        "first_video_push",
        "first_video_rtp",
        "capture_start_request",
        "capture_open",
        "capture_healthy",
        "audio_grant",
        "opus_start",
        "opus_ready",
        "opus_active",
        "first_audio_submit",
        "first_audio_push",
        "first_audio_rtp",
        "video_capacity_wait",
        "audio_capacity_wait",
        "video_capacity_failure",
        "audio_capacity_failure",
        "failure",
        "revoked",
    )
)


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
            "first_after_submit_ns": (None if self.first_ns is None else self.first_ns - submitted),
            "last_after_submit_ns": (None if self.last_ns is None else self.last_ns - submitted),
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
    """Ein Vorlauf und 32 Live-AUs, begrenzte Zeitmarken und skalare Metadaten."""

    def __init__(self, *, clock=monotonic_ns, cpu_clock=process_time_ns):
        self.clock = clock
        self.cpu_clock = cpu_clock
        self.lock = Lock()
        self.records = {}
        self.first_live_pts = self.first_live_ns = None
        self.live_count = 0
        self.finished = False
        self.failure = None
        self.revoked_ns = None
        self.milestones = {}
        self.first_capacity_wait = {}
        self.capacity_failures = {}
        self._mark_locked("trace_start")

    def _mark_locked(self, name, now=None):
        if name not in self.milestones:
            self.milestones[name] = (
                self.clock() if now is None else now,
                self.cpu_clock(),
            )

    def mark(self, name):
        # Nur die erste Beobachtung; keine neue Historie bei Wiederanlauf.
        if name not in MILESTONES:
            raise ValueError("Unbekannte Fragment-Zeitmarke")
        if name in self.milestones:
            return
        with self.lock:
            self._mark_locked(name)

    def capacity(
        self, kind, unit, pts, *, items, size, started, attempt_index, failed=False, now=None
    ):
        """AU, die noch nicht an appsrc übergeben werden konnte (kein Payload)."""
        if kind not in ("video", "audio"):
            raise ValueError("Unbekannter Diagnosepfad")
        target = self.capacity_failures if failed else self.first_capacity_wait
        if kind in target:
            return
        with self.lock:
            if kind in target:
                return
            observed = self.clock() if now is None else now
            earliest = unit.clock_low_ns if unit.clock_low_ns is not None else unit.capture_ns
            self._mark_locked(kind + ("_capacity_failure" if failed else "_capacity_wait"))
            target[kind] = {
                "observed": observed,
                "attempt_index": attempt_index,
                "retry_started": started,
                "pts": pts,
                "sequence": unit.sequence,
                "keyframe": unit.keyframe,
                "incoming_bytes": len(unit.data),
                "items": items,
                "bytes": size,
                "capture_age_ns": observed - earliest,
                "waited_ns": max(0, observed - started),
            }

    def submit(self, pts, data, *, keyframe=None, capture_ns=None):
        # Nur ein Schreiber für Video; nach 32 AUs kein erneutes NAL-Parsing.
        if self.finished or (pts != 0 and self.live_count >= LIVE_AUS):
            return
        try:
            types = h264_nal_types(data)
        except SourceProbeError:
            types = None
        with self.lock:
            now = self.clock()
            if pts in self.records or (pts != 0 and self.live_count >= LIVE_AUS):
                return
            if pts != 0:
                if self.first_live_ns is None:
                    self.first_live_ns, self.first_live_pts = now, pts
                    self._mark_locked("first_video_submit", now)
                self.live_count += 1
            else:
                self._mark_locked("prime_submit", now)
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
                if pts != 0:
                    self._mark_locked("first_video_push", record["push_ok_ns"])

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
                self._mark_locked("failure", self.failure[2])

    def revoke(self):
        with self.lock:
            if self.revoked_ns is None:
                self.revoked_ns = self.clock()
                self._mark_locked("revoked", self.revoked_ns)

    def report(self):
        with self.lock:
            origin = self.first_live_ns

            def relative(value):
                return None if origin is None or value is None else value - origin

            baseline, baseline_cpu = self.milestones["trace_start"]
            timeline = {
                name: {
                    "after_trace_start_ns": wall - baseline,
                    "after_first_live_submit_ns": relative(wall),
                    "cpu_since_trace_start_ns": cpu - baseline_cpu,
                }
                for name, (wall, cpu) in self.milestones.items()
            }

            def interval(start, end):
                if start not in self.milestones or end not in self.milestones:
                    return None
                wall_a, cpu_a = self.milestones[start]
                wall_b, cpu_b = self.milestones[end]
                wall, cpu = wall_b - wall_a, cpu_b - cpu_a
                if wall <= 0 or cpu < 0:
                    return None
                return {
                    "start": start,
                    "end": end,
                    "wall_ns": wall,
                    "cpu_ns": cpu,
                    "media_process_cpu_percent": round(100 * cpu / wall, 1),
                }

            # Überlappungsfreie aufeinanderfolgende Beobachtungsphasen und
            # ausgewählte längere Vergleichsfenster. CPU umfasst alle Prozessthreads.
            ordered = sorted(self.milestones, key=lambda name: self.milestones[name][0])
            phases = [
                phase
                for start, end in zip(ordered[:-1], ordered[1:], strict=True)
                if (phase := interval(start, end)) is not None
            ]
            endpoint = "failure" if self.failure is not None else "revoked"
            both_rtp = None
            if all(name in self.milestones for name in ("first_video_rtp", "first_audio_rtp")):
                both_rtp = max(
                    ("first_video_rtp", "first_audio_rtp"),
                    key=lambda name: self.milestones[name][0],
                )
            windows = {
                "prime": interval("prime_submit", "prime_complete"),
                "ready_to_video": interval("ready", "first_video_push"),
                "video_to_capture_request": interval("first_video_push", "capture_start_request"),
                "capture_start": interval("capture_start_request", "capture_open"),
                "opus_start": interval("opus_start", "opus_ready"),
                "audio_start_to_rtp": interval("capture_start_request", "first_audio_rtp"),
                "video_to_audio_rtp": interval("first_video_rtp", "first_audio_rtp"),
                "both_rtp_to_end": None if both_rtp is None else interval(both_rtp, endpoint),
            }

            def capacities(values):
                return {
                    kind: {
                        **{
                            key: value
                            for key, value in data.items()
                            if key not in ("observed", "retry_started", "pts")
                        },
                        "after_trace_start_ns": data["observed"] - baseline,
                        "after_first_live_submit_ns": relative(data["observed"]),
                        "retry_started_after_first_live_submit_ns": relative(data["retry_started"]),
                        "pts_offset_ns": (
                            None
                            if self.first_live_pts is None
                            else data["pts"] - self.first_live_pts
                        ),
                        "trace_au_index": (
                            self.records[data["pts"]]["index"]
                            if kind == "video" and data["pts"] in self.records
                            else None
                        ),
                    }
                    for kind, data in values.items()
                }

            return {
                "live_limit": LIVE_AUS,
                "trace_start_monotonic_ns": baseline,
                "timeline": timeline,
                "cpu_phases": phases,
                "cpu_windows": windows,
                "first_capacity_wait": capacities(self.first_capacity_wait),
                "capacity_failures": capacities(self.capacity_failures),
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
