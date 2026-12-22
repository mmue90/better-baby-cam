"""I4.5.1 – lokale Sitzungsprüfung ohne Encoder- oder Transportrecht."""

import json
import logging
import os
from pathlib import Path
from uuid import UUID

LEASE = Path("/run/babycam-session/candidate.json")
TTL = 1.0
LOG = logging.getLogger(__name__)


class SessionLease:
    """Ein Schreiber im Control-Dienst, derzeit höchstens eine Laborsitzung."""

    def __init__(self, path=LEASE, *, standby=False):
        self.standby = standby
        self.path = path
        self.failed = False

    def clear(self):
        try:
            self.path.unlink(missing_ok=True)
        except OSError:
            self._warn()

    def _warn(self):
        if not self.failed:
            LOG.warning("Sitzungsdatei nicht aktualisierbar")
        self.failed = True

    def renew(self, peer, sid, event, now, last_hb, last_ack):
        # Auch eine kurz vor der Warnschwelle erzeugte Datei darf diese nicht überleben.
        until = min(now + TTL, last_hb + 4, last_ack + 4)
        if (not event and not self.standby) or until <= now:
            self.clear()
            return
        data = dict(peer=peer, session=sid, event=event, issued=now, until=until)
        tmp = self.path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(data, allow_nan=False), encoding="ascii")
            tmp.chmod(0o640)
            os.replace(tmp, self.path)
            self.failed = False
        except OSError:
            self._warn()
            self.clear()


def candidate(event, now, path=LEASE, *, with_expiry=False, transport=False, snapshot=False):
    if not event and not transport:
        return None
    try:
        with path.open(encoding="ascii") as source:
            raw = source.read(1025)
        if len(raw) > 1024:
            return None
        data = json.loads(raw)
        if set(data) != {"peer", "session", "event", "issued", "until"}:
            return None
        if not transport and data["event"] != event:
            return None
        keys = ("peer", "session")
        if data["event"] is not None:
            keys += ("event",)
        for key in keys:
            value = data[key]
            if not isinstance(value, str) or str(UUID(value, version=4)) != value:
                return None
        # Beim atomaren Dateitausch kann der Schreiber den Leser überholen.
        # Die Prüfzeit erst hinter dem Lesen erfassen, niemals Toleranz addieren.
        now = now() if callable(now) else now
        start, end = data["issued"], data["until"]
        if type(start) is float and type(end) is float and 0 <= start <= now < end <= start + TTL:
            owner = data["peer"], data["session"]
            if snapshot:
                return (*owner, end, data["event"])
            return (*owner, end) if with_expiry else owner
    except (OSError, KeyError, ValueError, TypeError, RecursionError):
        pass
    return None


def slots():
    return tuple(LEASE.with_name(f"standby-{index}.json") for index in range(2))


class SessionProbe:
    def __init__(self, *, network=False):
        self.network = network
        self.previous = None

    def update(self, event, now):
        if os.getenv("BABYCAM_I46") == "1":
            from time import monotonic

            owner = next(
                filter(None, (candidate(event, monotonic, path) for path in slots())), None
            )
        else:
            owner = candidate(event, now)
        state = "CANDIDATE" if owner else "BLOCKED"
        current = (state, owner, event)
        if current != self.previous:
            mode = "GATED" if self.network else "LOCKED"
            LOG.info("session_probe=%s transmission=%s", state, mode)
            self.previous = current
        return owner
