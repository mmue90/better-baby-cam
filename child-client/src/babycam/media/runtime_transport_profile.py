"""Optionale, begrenzte D10c-Transportdiagnose ohne Medieninhalte."""

from collections import OrderedDict
from contextlib import contextmanager, nullcontext
from threading import Lock, local
from time import monotonic_ns, thread_time_ns

TRACKS = ("video", "audio")
STAGES = ("submit", "appsrc", "parser", "rtp_entry", "rtp_admit", "webrtc_sink")
MAX_RECORDS = 128
_context = local()


def _add(stats, name, elapsed):
    item = stats.setdefault(name, {"count": 0, "total_ns": 0, "max_ns": 0})
    item["count"] += 1
    item["total_ns"] += elapsed
    item["max_ns"] = max(item["max_ns"], elapsed)


@contextmanager
def _span(stats, name, clock):
    start = clock()
    try:
        yield
    finally:
        _add(stats, name, clock() - start)


def span(name):
    active = getattr(_context, "active", None)
    if active is None:
        return nullcontext()
    stats, clock = active
    return _span(stats, name, clock)


@contextmanager
def _timed_lock(lock, name, stats, clock):
    before = clock()
    acquired = released = None
    try:
        with lock:
            acquired = clock()
            try:
                yield
            finally:
                released = clock()
    finally:
        # Keine Statistikschlösser unter den Autorisierungsschlössern erwerben.
        if acquired is not None and released is not None:
            _add(stats, name + ".wait", acquired - before)
            _add(stats, name + ".hold", released - acquired)


def timed_lock(lock, name):
    active = getattr(_context, "active", None)
    if active is None:
        return lock
    return _timed_lock(lock, name, *active)


class TransportProfile:
    """Nur feste Zähler und maximal 128 PTS-Metadatensätze pro Track."""

    def __init__(self, *, clock=monotonic_ns, cpu_clock=thread_time_ns):
        self.clock = clock
        self.cpu_clock = cpu_clock
        self.lock = Lock()
        self.reset()

    def reset(self):
        # Nur vor Start der Live-Worker aufrufen, nachdem Prime abgeschlossen ist.
        with self.lock:
            self.records = {kind: OrderedDict() for kind in TRACKS}
            self.timing = {kind: {} for kind in TRACKS}
            self.stages = {
                kind: {
                    stage: {"matched": 0, "unmatched": 0, "events": 0} for stage in STAGES
                }
                for kind in TRACKS
            }

    @contextmanager
    def callback(self, kind):
        previous = getattr(_context, "active", None)
        stats = {}
        target_timing = self.timing
        cpu_start = self.cpu_clock()
        _context.active = (stats, self.clock)
        try:
            with span("rtp_callback"):
                yield
        finally:
            _context.active = previous
            _add(stats, "rtp_callback_cpu", self.cpu_clock() - cpu_start)
            # Erst nach Rückkehr aus dem Gate zusammenfassen.
            with self.lock:
                for name, value in stats.items():
                    if target_timing is not self.timing:
                        break
                    target = self.timing[kind].setdefault(
                        name, {"count": 0, "total_ns": 0, "max_ns": 0}
                    )
                    target["count"] += value["count"]
                    target["total_ns"] += value["total_ns"]
                    target["max_ns"] = max(target["max_ns"], value["max_ns"])

    def submit(self, kind, pts):
        now = self.clock()
        with self.lock:
            records = self.records[kind]
            records[pts] = {"submit": now}
            if len(records) > MAX_RECORDS:
                records.popitem(last=False)
            stage = self.stages[kind]["submit"]
            stage["events"] += 1
            stage["matched"] += 1

    def mark(self, kind, stage, points):
        now = self.clock()
        with self.lock:
            stats = self.stages[kind][stage]
            # Vorlauf-PTS nicht als Liveprobe zählen, auch wenn Caps später ankommen.
            for pts in set(points):
                if pts == 0:
                    continue
                stats["events"] += 1
                record = self.records[kind].get(pts)
                if record is None:
                    stats["unmatched"] += 1
                    continue
                if stage in record:
                    continue
                record[stage] = now
                stats["matched"] += 1
                for earlier, start in record.items():
                    if earlier != stage and STAGES.index(earlier) < STAGES.index(stage):
                        if now >= start:
                            _add(self.timing[kind], earlier + "_to_" + stage, now - start)

    def report(self):
        with self.lock:
            return {
                "timing": {
                    kind: {name: values.copy() for name, values in stats.items()}
                    for kind, stats in self.timing.items()
                },
                "stages": {
                    kind: {name: values.copy() for name, values in stats.items()}
                    for kind, stats in self.stages.items()
                },
            }


def install_stage_probes(peer, gate, profile, probes):
    """Nur optionale Labormesspunkte. Keine Änderung der Pipeline-Verkabelung."""
    from babycam.media.webrtc_lab import LabError

    gst = peer.gst

    def attach(pad, kind, stage):
        if pad is None:
            raise LabError("RUNTIME_PROFILE_PAD")

        def observe(_pad, info):
            try:
                if info.type & gst.PadProbeType.BUFFER_LIST:
                    buffers = info.get_buffer_list()
                    if not 1 <= buffers.length() <= 4096:
                        raise LabError("RUNTIME_PROFILE_GROUP")
                    points = [int(buffers.get(i).pts) for i in range(buffers.length())]
                else:
                    points = [int(info.get_buffer().pts)]
                profile.mark(kind, stage, points)
                return gst.PadProbeReturn.OK
            except Exception:
                gate.fail()
                return gst.PadProbeReturn.DROP

        probe = pad.add_probe(gst.PadProbeType.BUFFER | gst.PadProbeType.BUFFER_LIST, observe)
        if not probe:
            raise LabError("RUNTIME_PROFILE_PROBE")
        probes.append((pad, probe))

    for index, kind in enumerate(TRACKS):
        source = peer.pipeline.get_by_name(kind + "_encoded")
        src = source.get_static_pad("src") if source is not None else None
        attach(src, kind, "appsrc")
        if kind == "video":
            sink = src.get_peer()
            parser = sink.get_parent_element() if sink is not None else None
            if parser is None or parser.get_factory().get_name() != "h264parse":
                raise LabError("RUNTIME_PROFILE_PARSER")
            attach(parser.get_static_pad("src"), kind, "parser")
        attach(peer.peer.get_static_pad(f"sink_{index}"), kind, "webrtc_sink")
