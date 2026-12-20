"""Begrenzte WebRTC-Diagnose ohne fremde Meldungstexte oder Verbindungsdaten."""

import json
import logging
import re
import ssl

LOG = logging.getLogger(__name__)


def error_code(exc):
    from babycam.media.webrtc_lab import LabError

    if exc is None:
        return "OK"
    if isinstance(exc, LabError):
        from babycam.media.runtime_webrtc_lab import diagnostic_code

        bus = getattr(exc, "bus_code", "")
        pattern = r"GST_(EOS|ERROR)|gst-(stream|resource|core|library)-error-quark_\d+"
        if re.fullmatch(pattern, bus):
            return bus
        code = str(exc)
        if re.fullmatch(r"[A-Z][A-Z0-9_]{1,95}", code):
            return code
        mapped = diagnostic_code(exc)
        if re.fullmatch(r"[A-Za-z0-9_]{1,96}", mapped):
            return mapped
        return "LAB_ERROR"
    if isinstance(exc, ssl.SSLCertVerificationError):
        return f"TLS_VERIFY_{getattr(exc, 'verify_code', 0)}"
    if isinstance(exc, OSError) and exc.errno is not None:
        return f"{type(exc).__name__}_{exc.errno}"
    return type(exc).__name__


def log_report(number, session):
    try:
        for name, value in session.report().items():
            if value is None:
                continue
            data = json.dumps(value, separators=(",", ":"))
            for offset in range(0, min(len(data), 48000), 2400):
                LOG.info(
                    "i45_diag attempt=%d field=%s offset=%d length=%d data=%s",
                    number,
                    name,
                    offset,
                    len(data),
                    data[offset : offset + 2400],
                )
    except Exception as exc:
        LOG.warning("i45_diag incomplete=%s", type(exc).__name__)
