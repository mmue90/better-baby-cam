"""D10c: Opus-Metadaten aus dem Besitzerthread, ohne Medieninhalte."""

import json
from copy import deepcopy
from threading import Lock
from time import monotonic_ns

from babycam.media.gst_opus import REQUIRED_FACTORIES, OpusPipelineError

CODES = {
    "opus_gst_init_failed": "initialization",
    "opus_gst_plugin_missing": "initialization",
    "opus_playing_failed": "initialization",
    "opus_playing_timeout": "initialization",
    "opus_appsrc_full": "capacity",
    "opus_pcm_fill": "pcm",
    "opus_push_flow": "flow",
    "opus_bus_error": "bus",
    "opus_bus_eos": "bus",
    "opus_caps_invalid": "format",
    "opus_buffer_missing": "format",
    "opus_payload_invalid": "format",
    "opus_payload_copy": "format",
    "opus_null_failed": "cleanup",
    "opus_null_unverified": "cleanup",
}
BUS_DOMAINS = {
    "gst-core-error-quark",
    "gst-library-error-quark",
    "gst-resource-error-quark",
    "gst-stream-error-quark",
    "other",
}


def opus_error_code(exc):
    if isinstance(exc, OpusPipelineError) and isinstance(exc.code, str) and exc.code in CODES:
        return exc.code
    return "opus_unknown_error"


def safe_details(exc):
    if not isinstance(exc, OpusPipelineError):
        return {}
    result = {}
    for key in ("appsrc_level", "flow_code", "bus_code"):
        value = exc.details.get(key)
        if type(value) is int and -(2**31) <= value < 2**31:
            result[key] = value
    domain = exc.details.get("bus_domain")
    if isinstance(domain, str) and domain in BUS_DOMAINS:
        result["bus_domain"] = domain
    factory = exc.details.get("factory")
    if isinstance(factory, str) and factory in REQUIRED_FACTORIES:
        result["factory"] = factory
    return result


class OpusDiagnostics:
    """Nur der Audio-Worker berührt Gst; der Steuerthread liest Kopien."""

    def __init__(self, *, clock=monotonic_ns, output=print):
        self._clock = clock
        self._origin = clock()
        self._output = output
        self._lock = Lock()
        self._last_sample = None
        self._peaks = {}
        self._counts = {"pcm_push_ok": 0, "encoded_packets_pulled": 0, "empty_pulls": 0}
        self._first_packet_ns = None
        self._first_error = None
        self._cleanup_error = None

    def _sample(self, pipeline, *, force=False):
        now = self._clock()
        if not force and self._last_sample is not None and now - self._last_sample < 1_000_000_000:
            return
        self._last_sample = now
        try:
            values = pipeline.diagnostics()
            if not isinstance(values, dict):
                return
            safe = {}
            for key in ("appsrc_peak_sampled", "appsink_peak_sampled"):
                value = values.get(key)
                safe[key] = value if type(value) is int and value >= 0 else None
            value = values.get("appsink_level_supported")
            safe["appsink_level_supported"] = value if type(value) is bool else None
            with self._lock:
                self._peaks = safe
        except Exception:
            # Optionale Diagnose darf den eigentlichen Fehler nicht ersetzen.
            pass

    def _emit(self, prefix, record):
        try:
            self._output(prefix + json.dumps(record, sort_keys=True), flush=True)
        except Exception:
            pass

    def invoke(self, stage, pipeline, action, revoke):
        try:
            value = action()
        except Exception as exc:
            # Vor jeder optionalen nativen Diagnose die Freigabe widerrufen.
            revoke()
            code = opus_error_code(exc)
            record = {
                "stage": stage,
                "code": code,
                "category": CODES.get(code, "unknown"),
                "elapsed_ns": self._clock() - self._origin,
                "details": safe_details(exc),
            }
            with self._lock:
                if stage == "close":
                    self._cleanup_error = record
                elif self._first_error is None:
                    self._first_error = record
            # Primärfehler vor optionaler Abfrage ausgeben.
            self._emit("D10c OPUS_FAILURE ", record)
            self._sample(pipeline, force=True)
            try:
                levels = pipeline.failure_queue_levels()
                if isinstance(levels, dict):
                    safe = {}
                    for key in ("appsrc_buffers", "appsrc_bytes", "appsink_buffers"):
                        v = levels.get(key)
                        safe[key] = v if type(v) is int and v >= 0 else None
                    with self._lock:
                        record["queue_levels_after_failure"] = safe
                    self._emit("D10c OPUS_QUEUE ", safe)
            except Exception:
                pass
            raise
        with self._lock:
            if stage == "push":
                self._counts["pcm_push_ok"] += 1
            elif stage == "pull":
                if value is None:
                    self._counts["empty_pulls"] += 1
                else:
                    self._counts["encoded_packets_pulled"] += 1
                    if self._first_packet_ns is None:
                        self._first_packet_ns = self._clock() - self._origin
        self._sample(pipeline, force=stage in ("start", "close"))
        return value

    def report(self):
        with self._lock:
            # Kopie auch für verschachtelte Fehlerdetails.
            return deepcopy(
                {
                    **self._counts,
                    "first_packet_elapsed_ns": self._first_packet_ns,
                    **self._peaks,
                    "first_error": self._first_error,
                    "cleanup_error": self._cleanup_error,
                }
            )
