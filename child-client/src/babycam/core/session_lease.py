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

    def __init__(self, path=LEASE):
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
        if not event or until <= now:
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


def candidate(event, now, path=LEASE, *, with_expiry=False):
    if not event:
        return None
    try:
        with path.open(encoding="ascii") as source:
            raw = source.read(1025)
        if len(raw) > 1024:
            return None
        data = json.loads(raw)
        if set(data) != {"peer", "session", "event", "issued", "until"}:
            return None
        if data["event"] != event:
            return None
        for key in ("peer", "session", "event"):
            value = data[key]
            if not isinstance(value, str) or str(UUID(value, version=4)) != value:
                return None
        start, end = data["issued"], data["until"]
        if type(start) is float and type(end) is float and 0 <= start <= now < end <= start + TTL:
            owner = data["peer"], data["session"]
            return (*owner, end) if with_expiry else owner
    except (OSError, KeyError, ValueError, TypeError, RecursionError):
        pass
    return None


class SessionProbe:
    def __init__(self, *, network=False):
        self.network = network
        self.previous = None

    def update(self, event, now):
        owner = candidate(event, now)
        state = "CANDIDATE" if owner else "BLOCKED"
        current = (state, owner, event)
        if current != self.previous:
            mode = "GATED" if self.network else "LOCKED"
            LOG.info("session_probe=%s transmission=%s", state, mode)
            self.previous = current
        return owner
