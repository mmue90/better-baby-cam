"""Optionale, redigierte GStreamer-Zustandsdiagnose des realen Laborsenders."""

import json
from time import monotonic

STATES = {
    "connection-state": {"new", "connecting", "connected", "disconnected", "failed", "closed"},
    "ice-connection-state": {
        "new",
        "checking",
        "connected",
        "completed",
        "disconnected",
        "failed",
        "closed",
    },
    "ice-gathering-state": {"new", "gathering", "complete"},
    "signaling-state": {
        "stable",
        "closed",
        "have-local-offer",
        "have-remote-offer",
        "have-local-pranswer",
        "have-remote-pranswer",
    },
    "dtls": {"new", "connecting", "connected", "closed", "failed"},
}


def state_of(obj, prop, allowed):
    try:
        value = obj.get_property(prop).value_nick
        return value if value in allowed else "unknown"
    except Exception:
        return "unavailable"


def snapshot(peer):
    element = peer.peer
    result = {}
    for name, allowed in STATES.items():
        if name != "dtls":
            result[name] = state_of(element, name, allowed)
    # Je nach GStreamer-Version kann die Transportreferenz noch fehlen.
    # Keine get-stats-Promise, keine Adressen/SDP, kein zusätzlicher Netzwerkzugriff.
    for index, kind in enumerate(("video", "audio")):
        try:
            transceiver = element.get_static_pad(f"sink_{index}").get_property("transceiver")
            sender = transceiver.get_property("sender")
            transport = sender.get_property("transport")
            result[f"dtls_{kind}"] = state_of(transport, "state", STATES["dtls"])
        except Exception:
            result[f"dtls_{kind}"] = "unavailable"
    return result


class RealIceDiagnostics:
    def __init__(self, *, clock=monotonic, output=print):
        self.clock = clock
        self.output = output
        self.start = clock()
        self.last_at = float("-inf")
        self.last = None
        self.events = 0
        self.dropped = 0

    def observe(self, peer, *, phase="poll", force=False, final=False):
        # Diagnose darf weder den primären Fehler verdecken noch die Freigabe ändern.
        try:
            now = self.clock()
            if not force and not final and now - self.last_at < 0.25:
                return
            self.last_at = now
            current = snapshot(peer)
            changed = current != self.last
            self.last = current
            if not (changed or force or final):
                return
            if self.events >= 128 and not final:
                self.dropped += 1
                return
            self.events += 1
            row = {
                "t_s": round(now - self.start, 3),
                "phase": phase,
                "changed": changed,
                "final": final,
                "suppressed": self.dropped,
                **current,
            }
            self.output("D10c ICE " + json.dumps(row, separators=(",", ":")), flush=True)
        except Exception:
            # Messung ist best effort, nicht Bestandteil des Sicherheitsvertrags.
            pass
