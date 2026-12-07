"""Lokale Opus-Pipeline; sämtliche GStreamer-Aufrufe im Besitzerthread."""

from dataclasses import dataclass

from babycam.media.pcm_handoff import BLOCK_BYTES

FRAME_NS = 20_000_000
PIPELINE = (
    "appsrc name=pcm is-live=true format=time block=false "
    "max-buffers=2 max-bytes=7680 max-time=40000000 "
    "caps=audio/x-raw,format=S32LE,layout=interleaved,rate=48000,channels=1 "
    "! audioconvert dithering=none "
    "! audio/x-raw,format=S16LE,rate=48000,channels=1 "
    "! opusenc bitrate=32000 frame-size=20 dtx=false "
    "! appsink name=encoded sync=false async=false max-buffers=2 drop=false wait-on-eos=false"
)


@dataclass(frozen=True)
class PacketInfo:
    pts: int
    duration: int
    size: int


class OpusPipelineError(RuntimeError):
    """Fest definierter Fehlercode und ausschließlich kontrollierte Metadaten."""

    def __init__(self, code, message, **details):
        super().__init__(message)
        self.code = code
        self.details = details


def bus_error_details(message):
    # Keine GError-Meldung, Debugtexte, Elementpfade oder Caps in Logs übernehmen.
    try:
        error, _ = message.parse_error()
        domains = {
            "gst-core-error-quark",
            "gst-library-error-quark",
            "gst-resource-error-quark",
            "gst-stream-error-quark",
        }
        return {
            "bus_domain": error.domain if error.domain in domains else "other",
            "bus_code": int(error.code),
        }
    except Exception:
        return {"bus_domain": None, "bus_code": None}


class GstOpusPipeline:
    def __init__(self):
        # Auch eine fehlende Bibliothek wird erst im freigegebenen Worker sichtbar.
        self.pipeline = None
        self.gst = None
        self.origin = None
        self.appsrc_peak = None
        self.appsink_peak = None
        self.appsink_level_supported = False

    def start(self):
        import gi

        gi.require_version("Gst", "1.0")
        from gi.repository import Gst

        Gst.init(None)
        self.gst = Gst
        self.expected_caps = Gst.Caps.from_string("audio/x-opus,channels=(int)1")
        self.pipeline = Gst.parse_launch(PIPELINE)
        self.src = self.pipeline.get_by_name("pcm")
        self.sink = self.pipeline.get_by_name("encoded")
        self.bus = self.pipeline.get_bus()
        # Erst GStreamer 1.28 bietet diesen Appsink-Zähler. Optional, kein Betriebsfehler.
        try:
            self.appsink_level_supported = (
                self.sink.find_property("current-level-buffers") is not None
            )
        except Exception:
            self.appsink_level_supported = False
        if self.pipeline.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
            raise OpusPipelineError("opus_playing_failed", "Opus-Pipeline-Start fehlgeschlagen")
        result, state, _ = self.pipeline.get_state(Gst.SECOND // 2)
        if result == Gst.StateChangeReturn.FAILURE or state != Gst.State.PLAYING:
            raise OpusPipelineError("opus_playing_timeout", "Opus-Pipeline nicht PLAYING")

    def check(self):
        Gst = self.gst
        # Bus regelmäßig leeren; keine Medien- oder möglicherweise sensiblen Debugdaten loggen.
        for _ in range(64):
            message = self.bus.pop()
            if message is None:
                return
            if message.type == Gst.MessageType.ERROR:
                raise OpusPipelineError(
                    "opus_bus_error", "Opus-Pipeline Busfehler", **bus_error_details(message)
                )
            if message.type == Gst.MessageType.EOS:
                raise OpusPipelineError("opus_bus_eos", "Unerwartetes Opus-EOS")

    def diagnostics(self):
        return {
            "appsrc_peak_sampled": self.appsrc_peak,
            "appsink_peak_sampled": self.appsink_peak,
            "appsink_level_supported": self.appsink_level_supported,
        }

    def _sample_sink_level(self):
        if not self.appsink_level_supported:
            return
        try:
            level = int(self.sink.get_property("current-level-buffers"))
            self.appsink_peak = max(self.appsink_peak or 0, level)
        except Exception:
            # Optionale Messung darf niemals selbst eine Recovery auslösen.
            self.appsink_level_supported = False

    def push(self, block):
        self.check()
        level = self.src.get_property("current-level-buffers")
        self.appsrc_peak = max(self.appsrc_peak or 0, level)
        if level >= 2:
            raise OpusPipelineError(
                "opus_appsrc_full", "Opus-appsrc überfüllt", appsrc_level=level
            )
        Gst = self.gst
        if self.origin is None:
            self.origin = block.pts_ns
        buffer = Gst.Buffer.new_allocate(None, BLOCK_BYTES, None)
        if buffer.fill(0, block.data) != BLOCK_BYTES:
            raise OpusPipelineError("opus_pcm_fill", "Unvollständiger PCM-Puffer")
        buffer.pts = block.pts_ns - self.origin
        buffer.duration = FRAME_NS
        flow = self.src.emit("push-buffer", buffer)
        if flow != Gst.FlowReturn.OK:
            try:
                flow_code = int(flow)
            except (TypeError, ValueError):
                flow_code = None
            raise OpusPipelineError(
                "opus_push_flow", "Opus-PCM-Übergabe fehlgeschlagen", flow_code=flow_code
            )

    def pull(self, timeout_ns=0):
        self.check()
        self._sample_sink_level()
        sample = self.sink.emit("try-pull-sample", timeout_ns)
        if sample is None:
            return None
        buffer = sample.get_buffer()
        # Caps direkt vergleichen: get_structure() kann einen StructureWrapper liefern.
        caps = sample.get_caps()
        if caps is None or not caps.is_fixed() or not caps.is_subset(self.expected_caps):
            raise OpusPipelineError("opus_caps_invalid", "Unerwartetes Opus-Ausgabeformat")
        if buffer is None:
            raise OpusPipelineError("opus_buffer_missing", "Opus-Ausgabepuffer fehlt")
        return PacketInfo(buffer.pts, buffer.duration, buffer.get_size())

    def close(self):
        if self.pipeline is None:
            return
        Gst = self.gst
        # Kein EOS-Flush: nach Widerruf werden Restpuffer verworfen.
        if self.pipeline.set_state(Gst.State.NULL) == Gst.StateChangeReturn.FAILURE:
            raise OpusPipelineError("opus_null_failed", "Opus-NULL fehlgeschlagen")
        result, state, _ = self.pipeline.get_state(Gst.SECOND)
        if result != Gst.StateChangeReturn.SUCCESS or state != Gst.State.NULL:
            raise OpusPipelineError("opus_null_unverified", "Opus-Cleanup nicht bestätigt")
        self.pipeline = None
        self.src = self.sink = self.bus = None
