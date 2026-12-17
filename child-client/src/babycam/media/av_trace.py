"""AV1: begrenzte Zeitreihen im authentifizierten D10c-Labor."""

import ctypes as ct
import logging
from time import monotonic_ns

LOG = logging.getLogger(__name__)
KINDS = ("video", "audio", "pcm", "video_sr", "audio_sr", "opus_in")


def same_stream(offer):
    """Nur eindeutige Stream-Zuordnung auswerten, niemals SDP exportieren."""
    streams = {"video": set(), "audio": set()}
    kind = None
    for line in offer.splitlines():
        if line.startswith("m="):
            kind = line[2:].partition(" ")[0]
        if kind not in streams:
            continue
        if line.startswith("a=msid:") or (line.startswith("a=ssrc:") and " msid:" in line):
            value = line.partition("msid:")[2].partition(" ")[0]
            if value and value != "-":
                streams[kind].add(value)
    if all(len(ids) == 1 for ids in streams.values()):
        return streams["video"] == streams["audio"]
    return None


class AvTrace:
    def __init__(self, lib, peer, offer, probes):
        from babycam.media.native.audio import pointer

        self.lib = lib
        self.stream = same_stream(offer)
        self.pads = 0
        self.rows = {"video": [], "audio": []}
        lib.bc_av_enable.restype = None
        lib.bc_av_watch.argtypes = [ct.c_void_p]
        lib.bc_av_watch.restype = ct.c_uint64
        lib.bc_av_copy.argtypes = [ct.c_uint, ct.POINTER(ct.c_int64)]
        lib.bc_av_enable()
        # Nur vorhandene Pads beobachten. Keine Sitzung oder Pads anfordern.
        iterator = peer.peer.iterate_elements()
        while True:
            status, child = iterator.next()
            if status != peer.gst.IteratorResult.OK:
                break
            factory = child.get_factory()
            if factory is None or factory.get_name() != "rtpbin":
                continue
            for session in range(2):
                pad = child.get_static_pad(f"send_rtcp_src_{session}")
                if pad is not None:
                    probe = lib.bc_av_watch(pointer(pad))
                    if probe:
                        probes.append((pad, probe))
                        self.pads += 1

    def push(self, kind, unit, pts, before, reset):
        rows = self.rows[kind]
        if len(rows) >= 80 or (rows and not reset and before - rows[-1][0] < 10**9):
            return
        rows.append(
            (
                before,
                unit.capture_ns,
                unit.received_ns,
                unit.codec_pts_ns,
                pts,
                unit.sensor_ns,
                unit.sequence,
                reset,
                monotonic_ns() - before,
            )
        )

    def export(self, origin, floor):
        if origin is None or floor is None:
            return
        LOG.info(
            "AV1 same_msid=%s rtcp_pads=%d same_cname=%d",
            self.stream,
            self.pads,
            self.lib.bc_av_cname(),
        )
        for kind, rows in self.rows.items():
            first = rows[0][5] if rows else None
            for before, capture, received, codec, pts, sensor, seq, reset, cost in rows:
                LOG.info(
                    "AV1 %s seq=%d reset=%d capture=%d encoded=%d codec_pts=%d "
                    "app_pts=%d push=%d push_cost=%d sensor_delta=%s",
                    kind,
                    seq,
                    reset,
                    capture - origin,
                    received - origin,
                    codec,
                    pts - floor,
                    before - origin,
                    cost,
                    sensor - first if sensor is not None and first is not None else None,
                )
        row = (ct.c_int64 * 5)()
        for index in range(512):
            if not self.lib.bc_av_copy(index, row):
                break
            kind, now, a, b, c = row
            if kind < 2:
                values = f"rtp_pts={a - floor} ticks={b} reset={c}"
            elif kind == 2:
                values = f"pcm_start={a - origin} pcm_end={a + 20000000 - origin} avail={b}"
            elif kind == 5:
                values = f"pcm_start={a - origin} codec_pts={b} queue_age={c}"
            else:
                values = f"ntp_delta={a} ticks={b}"
            LOG.info("AV1 %s t=%d %s", KINDS[kind], now - origin, values)
        else:
            LOG.info("AV1 native_limit=512")
