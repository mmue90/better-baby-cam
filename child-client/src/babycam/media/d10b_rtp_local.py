"""D10b.4a: lokale RTP-Paketierung und Decodierung ohne Netzwerk oder Ausgabe."""

from threading import Lock
from time import monotonic_ns

from babycam.common.video_format import VIDEO_SIZE
from babycam.media.d10b_clock import SECOND, TimingError
from babycam.media.gst_opus import bus_error_details

LIMITS = {"video": (4, 4 * 1024**2), "audio": (8, 32 * 1024)}
PAYLOAD = {"video": 96, "audio": 97}
VIDEO_DECODERS = ("openh264dec", "v4l2h264dec")

# Feste lokale Ketten ohne Socket, Datei, Display oder Lautsprecher.
CHAINS = {
    "video": (
        "h264parse ! rtph264pay name=pay pt=96 config-interval=-1 mtu=1200 ! "
        "rtph264depay ! h264parse ! {decoder} name=video_decoder ! "
        f"video/x-raw,width={VIDEO_SIZE[0]},height={VIDEO_SIZE[1]} ! "
        "fakesink name=decoded sync=false async=false signal-handoffs=true"
    ),
    "audio": (
        "rtpopuspay name=pay pt=97 mtu=1200 ! rtpopusdepay ! opusdec ! "
        "audio/x-raw,format=S16LE,rate=48000,channels=1 ! "
        "fakesink name=decoded sync=false async=false signal-handoffs=true"
    ),
}
CAPS = {
    "video": "video/x-h264,stream-format=byte-stream,alignment=au,framerate=25/1",
    "audio": "audio/x-opus,channel-mapping-family=(int)0,channels=(int)1,rate=(int)48000",
}


def decoder_chain(kind, video_decoder):
    if video_decoder not in VIDEO_DECODERS:
        raise TimingError("local_video_decoder_invalid")
    if kind == "video":
        return CHAINS[kind].format(decoder=video_decoder)
    return CHAINS[kind]


def prepare_gst(video_decoder="openh264dec"):
    if video_decoder not in VIDEO_DECODERS:
        raise TimingError("local_video_decoder_invalid")
    import gi

    gi.require_version("Gst", "1.0")
    from gi.repository import Gst

    Gst.init(None)
    for name in (
        "appsrc",
        "h264parse",
        "rtph264pay",
        "rtph264depay",
        video_decoder,
        "rtpopuspay",
        "rtpopusdepay",
        "opusdec",
        "fakesink",
    ):
        if Gst.ElementFactory.find(name) is None:
            raise TimingError("local_rtp_plugin_missing_" + name)
    return Gst


def check_capacity(items, size, incoming, max_items, max_bytes):
    # appsrc block=false setzt Grenzen nicht selbst als harte Annahmesperre durch.
    if items >= max_items or size + incoming > max_bytes:
        raise TimingError("local_appsrc_full")


class RtpStats:
    def __init__(self, kind):
        self.kind = kind
        self.count = 0
        self.sequence = None
        self.timestamp = None
        self.first_deltas = []
        self.min_delta = None
        self.max_delta = None
        self.timestamp_changes = 0

    def observe(self, header):
        if len(header) != 12 or header[0] >> 6 != 2 or header[1] & 127 != PAYLOAD[self.kind]:
            raise TimingError("local_rtp_header")
        sequence = int.from_bytes(header[2:4], "big")
        timestamp = int.from_bytes(header[4:8], "big")
        if self.sequence is not None:
            if (sequence - self.sequence) % 65536 != 1:
                raise TimingError("local_rtp_sequence")
            delta = (timestamp - self.timestamp) % 2**32
            if (self.kind == "audio" and delta == 0) or delta > 90_000:
                raise TimingError("local_rtp_timestamp")
            if delta:
                self.timestamp_changes += 1
                self.min_delta = delta if self.min_delta is None else min(self.min_delta, delta)
                self.max_delta = delta if self.max_delta is None else max(self.max_delta, delta)
                if len(self.first_deltas) < 6:
                    self.first_deltas.append(delta)
        self.sequence = sequence
        self.timestamp = timestamp
        self.count += 1

    def report(self):
        return {
            "packets": self.count,
            "timestamp_changes": self.timestamp_changes,
            "first_timestamp_deltas": self.first_deltas.copy(),
            "min_timestamp_delta": self.min_delta,
            "max_timestamp_delta": self.max_delta,
        }


class LocalRtpDecoder:
    """Ein Besitzerthread pro Pipeline; Callbacks erfassen nur skalare Werte."""

    def __init__(self, gst, kind, video_decoder="openh264dec"):
        self.gst = gst
        self.kind = kind
        self.video_decoder = video_decoder
        self.chain = decoder_chain(kind, video_decoder)
        self.pipeline = None
        self.lock = Lock()
        self.rtp = RtpStats(kind)
        self.callback_fault = None
        self.failure_context = {}
        self.submitted = 0
        self.submitted_bytes = 0
        self.decoded = 0
        self.decoded_samples = 0
        self.first_pts = self.last_pts = None
        self.input_first_pts = self.input_last_pts = None
        self.peak_items = self.peak_bytes = 0
        self.eos = False
        self.cleanup_confirmed = False

    def start(self):
        gst = self.gst
        items, size = LIMITS[self.kind]
        self.pipeline = gst.parse_launch(
            "appsrc name=encoded is-live=true format=time block=false "
            f"max-buffers={items} max-bytes={size} max-time=0 "
            f'caps="{CAPS[self.kind]}" ! ' + self.chain
        )
        self.src = self.pipeline.get_by_name("encoded")
        self.bus = self.pipeline.get_bus()
        self.pay_pad = self.pipeline.get_by_name("pay").get_static_pad("src")
        self.probe_id = self.pay_pad.add_probe(
            gst.PadProbeType.BUFFER | gst.PadProbeType.BUFFER_LIST, self._rtp_probe
        )
        self.sink = self.pipeline.get_by_name("decoded")
        self.handler_id = self.sink.connect("handoff", self._decoded)
        if self.pipeline.set_state(gst.State.PLAYING) == gst.StateChangeReturn.FAILURE:
            raise TimingError("local_rtp_playing")
        result, state, _ = self.pipeline.get_state(gst.SECOND)
        if result == gst.StateChangeReturn.FAILURE or state != gst.State.PLAYING:
            raise TimingError("local_rtp_playing_unverified")

    def _rtp_probe(self, pad, info):
        try:
            if info.type & self.gst.PadProbeType.BUFFER_LIST:
                buffers = info.get_buffer_list()
                sequence = (buffers.get(i) for i in range(buffers.length()))
            else:
                sequence = (info.get_buffer(),)
            with self.lock:
                for buffer in sequence:
                    self.rtp.observe(buffer.extract_dup(0, 12))
        except Exception as exc:
            with self.lock:
                self.callback_fault = self.callback_fault or (
                    str(exc) if isinstance(exc, TimingError) else "local_rtp_probe_error"
                )
        return self.gst.PadProbeReturn.OK

    def _decoded(self, sink, buffer, pad):
        try:
            pts = int(buffer.pts)
            size = buffer.get_size()
            with self.lock:
                if not 0 <= pts < 2**63 or size <= 0:
                    raise TimingError("local_decoded_metadata")
                if self.last_pts is not None and pts < self.last_pts:
                    raise TimingError("local_decoded_pts_regression")
                if self.kind == "audio":
                    if size % 2:
                        raise TimingError("local_decoded_audio_size")
                    self.decoded_samples += size // 2
                if self.first_pts is None:
                    self.first_pts = pts
                self.last_pts = pts
                self.decoded += 1
        except Exception as exc:
            with self.lock:
                self.callback_fault = self.callback_fault or (
                    str(exc) if isinstance(exc, TimingError) else "local_decoded_callback_error"
                )

    def check(self, *, allow_eos=False):
        with self.lock:
            fault = self.callback_fault
        if fault:
            raise TimingError(fault)
        gst = self.gst
        for _ in range(64):
            msg = self.bus.pop()
            if msg is None:
                break
            if msg.type == gst.MessageType.ERROR:
                details = bus_error_details(msg)
                # Nur fest benannte Pipeline-Elemente, keine nativen Debugtexte.
                name = msg.src.get_name() if msg.src is not None else None
                if name not in ("encoded", "pay", "decoded", "video_decoder"):
                    name = "other"
                self.failure_context = {"bus_element": name, **details}
                raise TimingError(
                    f"local_rtp_bus_{self.kind}_{details['bus_domain']}_{details['bus_code']}"
                )
            if msg.type == gst.MessageType.EOS:
                if not allow_eos:
                    raise TimingError("local_rtp_unexpected_eos")
                self.eos = True

    def submit(self, unit, receipt):
        self.check()
        gst = self.gst
        items, limit = LIMITS[self.kind]
        level = self.src.get_property("current-level-buffers")
        size = self.src.get_property("current-level-bytes")
        try:
            check_capacity(level, size, len(unit.data), items, limit)
        except TimingError:
            self.failure_context = {
                "appsrc_items": level,
                "appsrc_bytes": size,
                "incoming_bytes": len(unit.data),
            }
            raise
        buffer = gst.Buffer.new_allocate(None, len(unit.data), None)
        if buffer.fill(0, unit.data) != len(unit.data):
            raise TimingError("local_rtp_buffer_copy")
        buffer.pts = receipt.session_pts_ns
        buffer.dts = receipt.session_pts_ns
        buffer.duration = unit.duration_ns
        if self.kind == "video" and not unit.keyframe:
            buffer.set_flags(gst.BufferFlags.DELTA_UNIT)
        if self.src.emit("push-buffer", buffer) != gst.FlowReturn.OK:
            raise TimingError("local_rtp_push")
        self.submitted += 1
        self.submitted_bytes += len(unit.data)
        if self.input_first_pts is None:
            self.input_first_pts = receipt.session_pts_ns
        self.input_last_pts = receipt.session_pts_ns
        self.peak_items = max(self.peak_items, level + 1)
        self.peak_bytes = max(self.peak_bytes, size + len(unit.data))

    def finish(self):
        # EOS nur beim regulären Testende. Kein Flush von Restmedien bei Widerruf.
        if self.src.emit("end-of-stream") != self.gst.FlowReturn.OK:
            raise TimingError("local_rtp_eos_flow")
        deadline = monotonic_ns() + 2 * SECOND
        from time import sleep

        while not self.eos and monotonic_ns() < deadline:
            self.check(allow_eos=True)
            if not self.eos:
                sleep(0.005)
        self.check(allow_eos=True)
        if not self.eos:
            raise TimingError("local_rtp_eos_timeout")
        with self.lock:
            if self.rtp.count == 0 or self.decoded == 0:
                raise TimingError("local_rtp_no_decode")
            if self.kind == "video" and (
                self.decoded != self.submitted or self.rtp.timestamp_changes + 1 != self.submitted
            ):
                raise TimingError("local_rtp_video_count")
            if self.kind == "audio" and (
                self.rtp.count != self.submitted
                or abs(self.decoded_samples - self.submitted * 960) > 1920
            ):
                raise TimingError("local_rtp_audio_count")

    def close(self):
        if self.pipeline is None:
            return
        gst = self.gst
        if self.pipeline.set_state(gst.State.NULL) == gst.StateChangeReturn.FAILURE:
            raise TimingError("local_rtp_null")
        result, state, _ = self.pipeline.get_state(2 * gst.SECOND)
        if result != gst.StateChangeReturn.SUCCESS or state != gst.State.NULL:
            raise TimingError("local_rtp_cleanup_unverified")
        if hasattr(self, "probe_id"):
            self.pay_pad.remove_probe(self.probe_id)
        if hasattr(self, "handler_id"):
            self.sink.disconnect(self.handler_id)
        self.pipeline = None
        self.cleanup_confirmed = True

    def report(self):
        with self.lock:
            return {
                "decoder": self.video_decoder if self.kind == "video" else "opusdec",
                "submitted": self.submitted,
                "submitted_bytes": self.submitted_bytes,
                "input_first_session_pts_ns": self.input_first_pts,
                "input_last_session_pts_ns": self.input_last_pts,
                "appsrc_peak_items_upper_bound": self.peak_items,
                "appsrc_peak_bytes_upper_bound": self.peak_bytes,
                "rtp": self.rtp.report(),
                "decoded_buffers": self.decoded,
                "decoded_samples": self.decoded_samples,
                "decoded_first_pts_ns": self.first_pts,
                "decoded_last_pts_ns": self.last_pts,
                "eos_confirmed": self.eos,
                "cleanup_confirmed": self.cleanup_confirmed,
                "callback_fault": self.callback_fault,
                "failure_context": dict(self.failure_context),
            }
