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


class GstOpusPipeline:
    def __init__(self):
        # Auch eine fehlende Bibliothek wird erst im freigegebenen Worker sichtbar.
        self.pipeline = None
        self.gst = None
        self.origin = None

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
        if self.pipeline.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
            raise RuntimeError("Opus-Pipeline-Start fehlgeschlagen")
        result, state, _ = self.pipeline.get_state(Gst.SECOND // 2)
        if result == Gst.StateChangeReturn.FAILURE or state != Gst.State.PLAYING:
            raise RuntimeError("Opus-Pipeline nicht PLAYING")

    def check(self):
        Gst = self.gst
        # Bus regelmäßig leeren; keine Medien- oder möglicherweise sensiblen Debugdaten loggen.
        for _ in range(64):
            message = self.bus.pop()
            if message is None:
                return
            if message.type in (Gst.MessageType.ERROR, Gst.MessageType.EOS):
                raise RuntimeError("Opus-Pipeline Busfehler oder unerwartetes EOS")

    def push(self, block):
        self.check()
        if self.src.get_property("current-level-buffers") >= 2:
            raise RuntimeError("Opus-appsrc überfüllt")
        Gst = self.gst
        if self.origin is None:
            self.origin = block.pts_ns
        buffer = Gst.Buffer.new_allocate(None, BLOCK_BYTES, None)
        if buffer.fill(0, block.data) != BLOCK_BYTES:
            raise RuntimeError("Unvollständiger PCM-Puffer")
        buffer.pts = block.pts_ns - self.origin
        buffer.duration = FRAME_NS
        if self.src.emit("push-buffer", buffer) != Gst.FlowReturn.OK:
            raise RuntimeError("Opus-PCM-Übergabe fehlgeschlagen")

    def pull(self, timeout_ns=0):
        self.check()
        sample = self.sink.emit("try-pull-sample", timeout_ns)
        if sample is None:
            return None
        buffer = sample.get_buffer()
        # Caps direkt vergleichen: get_structure() kann einen StructureWrapper liefern.
        caps = sample.get_caps()
        if caps is None or not caps.is_fixed() or not caps.is_subset(self.expected_caps):
            raise RuntimeError("Unerwartetes Opus-Ausgabeformat")
        if buffer is None:
            raise RuntimeError("Opus-Ausgabepuffer fehlt")
        return PacketInfo(buffer.pts, buffer.duration, buffer.get_size())

    def close(self):
        if self.pipeline is None:
            return
        Gst = self.gst
        # Kein EOS-Flush: nach Widerruf werden Restpuffer verworfen.
        if self.pipeline.set_state(Gst.State.NULL) == Gst.StateChangeReturn.FAILURE:
            raise RuntimeError("Opus-NULL fehlgeschlagen")
        result, state, _ = self.pipeline.get_state(Gst.SECOND)
        if result != Gst.StateChangeReturn.SUCCESS or state != Gst.State.NULL:
            raise RuntimeError("Opus-Cleanup nicht bestätigt")
        self.pipeline = None
        self.src = self.sink = self.bus = None
