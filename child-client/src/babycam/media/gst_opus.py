"""Lokale Opus-Pipeline; sämtliche GStreamer-Aufrufe im Besitzerthread."""

import logging
from dataclasses import dataclass, field
from threading import Thread
from time import monotonic

from babycam.media.pcm_handoff import BLOCK_BYTES

LOG = logging.getLogger(__name__)
PREPARE_TIMEOUT = 5.0
PREPARE_JOIN_TIMEOUT = 6.0
REQUIRED_FACTORIES = ("appsrc", "audioconvert", "capsfilter", "opusenc", "appsink")
FRAME_NS = 20_000_000
MAX_ENCODED_PACKET_BYTES = 4096
PIPELINE = (
    "appsrc name=pcm is-live=true format=time block=false "
    "max-buffers=4 max-bytes=15360 max-time=80000000 "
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


@dataclass(frozen=True)
class EncodedOpusPacket:
    info: PacketInfo
    # Relative PCM-Samplezeit der Pipeline, kein Hardware-/Monotonic-Zeitstempel.
    pcm_origin_ns: int
    data: bytes = field(repr=False)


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


def _import_gst():
    import gi

    gi.require_version("Gst", "1.0")
    from gi.repository import Gst

    return Gst


def _initialize_gst(gst):
    if not gst.is_initialized():
        result = gst.init_check(None)
        ok = result[0] if isinstance(result, tuple) else result
        if not ok:
            raise OpusPipelineError(
                "opus_gst_init_failed", "GStreamer-Initialisierung fehlgeschlagen"
            )


def prepare_gstreamer():
    """Nur Bibliotheken/Plugins laden; keine Pipeline und kein PCM-Verbraucher."""
    started = monotonic()
    gst = _import_gst()
    imported = monotonic()
    LOG.info("opus_prepare_import elapsed_ms=%.3f", (imported - started) * 1000)
    _initialize_gst(gst)
    initialized = monotonic()
    LOG.info("opus_prepare_init elapsed_ms=%.3f", (initialized - imported) * 1000)
    for name in REQUIRED_FACTORIES:
        before = monotonic()
        feature = gst.ElementFactory.find(name)
        if feature is None or feature.load() is None:
            raise OpusPipelineError(
                "opus_gst_plugin_missing", "GStreamer-Plugin nicht verfügbar", factory=name
            )
        LOG.info(
            "opus_prepare_plugin factory=%s elapsed_ms=%.3f", name, (monotonic() - before) * 1000
        )


class GstPreparation:
    """Einmalige, überwachte Vorbereitung ohne Blockieren des Steuerthreads."""

    def __init__(self, prepare=prepare_gstreamer, *, clock=monotonic, timeout=PREPARE_TIMEOUT):
        self.prepare = prepare
        self.clock = clock
        self.timeout = timeout
        self.state = "NEW"
        self.reason = None
        self.thread = None
        self.started_at = None
        self.finished_at = None
        self.error = None

    def _run(self):
        try:
            self.prepare()
        except Exception as exc:
            self.error = "opus_prepare_failed"
            LOG.warning(
                "opus_prepare_error code=%s exception=%s",
                exc.code if isinstance(exc, OpusPipelineError) else self.error,
                type(exc).__name__,
            )
        finally:
            self.finished_at = self.clock()

    def poll(self, *, start_allowed):
        if self.state == "NEW" and start_allowed:
            self.started_at = self.clock()
            self.state = "RUNNING"
            self.thread = Thread(target=self._run, name="babycam-gst-prepare", daemon=True)
            try:
                self.thread.start()
            except Exception:
                self.state = "FAILED"
                self.reason = "opus_prepare_thread_error"
        if self.state != "RUNNING":
            return self.state
        # Thread-Ende ist die Freigabebarriere; kein paralleles Gst.init/Plugin-Laden.
        if not self.thread.is_alive():
            if self.finished_at is None or self.error is not None:
                self.reason = self.error or "opus_prepare_failed"
            elif self.finished_at - self.started_at >= self.timeout:
                self.reason = "opus_prepare_timeout"
            else:
                self.state = "READY"
                LOG.info(
                    "opus_prepare_ready elapsed_ms=%.3f",
                    (self.finished_at - self.started_at) * 1000,
                )
                return self.state
        elif self.clock() - self.started_at >= self.timeout:
            self.reason = "opus_prepare_timeout"
        if self.reason is not None:
            self.state = "FAILED"
            LOG.warning("opus_prepare_failed code=%s", self.reason)
        return self.state

    def close(self):
        if self.thread is not None and self.thread.ident is not None:
            self.thread.join(timeout=PREPARE_JOIN_TIMEOUT)
            if self.thread.is_alive():
                raise RuntimeError("GStreamer-Vorbereitungs-Cleanup nicht bestätigt")


class GstOpusPipeline:
    def __init__(self):
        # Die Pipeline selbst entsteht erst im freigegebenen Worker.
        self.pipeline = None
        self.gst = None
        self.origin = None
        self.appsrc_peak = None
        self.appsink_peak = None
        self.appsink_level_supported = False

    def start(self):
        Gst = _import_gst()
        _initialize_gst(Gst)
        self.gst = Gst
        self.expected_caps = Gst.Caps.from_string("audio/x-opus,channels=(int)1")
        before = monotonic()
        self.pipeline = Gst.parse_launch(PIPELINE)
        LOG.info("opus_pipeline_parse elapsed_ms=%.3f", (monotonic() - before) * 1000)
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
        before = monotonic()
        if self.pipeline.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
            raise OpusPipelineError("opus_playing_failed", "Opus-Pipeline-Start fehlgeschlagen")
        LOG.info("opus_pipeline_playing elapsed_ms=%.3f", (monotonic() - before) * 1000)
        before = monotonic()
        result, state, _ = self.pipeline.get_state(Gst.SECOND // 2)
        LOG.info("opus_pipeline_wait elapsed_ms=%.3f", (monotonic() - before) * 1000)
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

    def failure_queue_levels(self):
        """Optionale Momentaufnahme nach Fehler, nur im Pipeline-Besitzerthread."""

        def level(element, name):
            try:
                value = element.get_property(name)
                return int(value) if int(value) >= 0 else None
            except Exception:
                return None

        return {
            "appsrc_buffers": level(getattr(self, "src", None), "current-level-buffers"),
            "appsrc_bytes": level(getattr(self, "src", None), "current-level-bytes"),
            "appsink_buffers": (
                level(getattr(self, "sink", None), "current-level-buffers")
                if self.appsink_level_supported
                else None
            ),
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
            raise OpusPipelineError("opus_appsrc_full", "Opus-appsrc überfüllt", appsrc_level=level)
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

    def _pull_buffer(self, timeout_ns):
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
        return buffer

    def pull(self, timeout_ns=0):
        # Bestehender IPC-v5-Worker bleibt rein metadatenbasiert.
        buffer = self._pull_buffer(timeout_ns)
        if buffer is None:
            return None
        return PacketInfo(buffer.pts, buffer.duration, buffer.get_size())

    def pull_encoded(self, timeout_ns=0):
        # Nur expliziter lokaler D10b-Consumer; kein automatischer Nutzdatenpfad.
        buffer = self._pull_buffer(timeout_ns)
        if buffer is None:
            return None
        info = PacketInfo(buffer.pts, buffer.duration, buffer.get_size())
        if (
            self.origin is None
            or not 0 <= self.origin < 2**63
            or not 0 <= info.pts < 2**63
            or not 0 < info.duration <= FRAME_NS
            or not 0 < info.size <= MAX_ENCODED_PACKET_BYTES
        ):
            raise OpusPipelineError("opus_payload_invalid", "Ungültiges kodiertes Opus-Paket")
        data = buffer.extract_dup(0, info.size)
        if type(data) is not bytes or len(data) != info.size:
            raise OpusPipelineError("opus_payload_copy", "Unvollständige Opus-Nutzdaten")
        return EncodedOpusPacket(info, self.origin, data)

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
