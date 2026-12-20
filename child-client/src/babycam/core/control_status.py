"""Einseitige Übergabe des Core-Zustands über das flüchtige Laufzeitverzeichnis."""

import json
import logging
import os
from pathlib import Path
from time import monotonic
from uuid import uuid4

from babycam.common.protocol_v5 import GAPS

STATE = Path("/run/babycam-status/state.json")
STATES = {"MONITORING", "VERIFYING", "IPC_LOST", "MEDIA_UNHEALTHY"}


class Publisher:
    def __init__(self, path=STATE, *, window=False):
        self.window = window
        self.path = path
        self.last = None
        self.event_id = None
        self.next_write = 0.0
        self.failed = False

    def publish(self, state, records, now, sources=()):
        key_state = (state, frozenset(sources) if state == "MONITORING" else frozenset())
        if self.last == key_state and now < self.next_write:
            return
        # Im integrierten Modus bleibt die Kennung während desselben Fensters stabil.
        if self.last != key_state and not (self.window and self.event_id and key_state[1]):
            self.event_id = str(uuid4()) if key_state[1] else None
        self.last = key_state
        self.next_write = now + 0.25
        data = {"state": state, "at": now}
        if state == "MONITORING":
            data["event_id"] = self.event_id
            data["sources"] = sorted(key_state[1])
            for key in ("camera", "capture"):
                data[key] = records[key]["progress_at"]
        tmp = self.path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(data, allow_nan=False), encoding="ascii")
            tmp.chmod(0o640)
            os.replace(tmp, self.path)
            self.failed = False
        except OSError:
            if not self.failed:
                logging.warning("Core-Status nicht publizierbar")
            self.failed = True


def snapshot(path=STATE, *, local=False):
    state = "CORE_UNAVAILABLE"
    frame = audio = None
    sources = []
    try:
        data = json.loads(path.read_text(encoding="ascii"))
        now = monotonic()
        if data["state"] in STATES and 0 <= now - data["at"] <= 1:
            state = data["state"]
            if state == "MONITORING":
                sources = data["sources"]
                if not isinstance(sources, list) or not set(sources) <= {"motion", "vox"}:
                    raise ValueError("Ungültige Ereignisquellen")
                video_age = now - data["camera"]
                audio_age = now - data["capture"]
                if 0 <= video_age <= GAPS["camera"] and 0 <= audio_age <= GAPS["capture"]:
                    frame, audio = int(video_age * 1000), int(audio_age * 1000)
                else:
                    state = "MEDIA_UNHEALTHY"
    except (OSError, KeyError, ValueError, TypeError, OverflowError, RecursionError):
        state = "CORE_UNAVAILABLE"
    # Erst nach der gemeinsamen Fortschrittsprüfung gelten alle vier Quellen als bestätigt.
    ok = state == "MONITORING"
    health = dict(
        camera=ok,
        microphone=ok,
        motion_detector=ok,
        sound_detector=ok,
        last_frame_age_ms=frame,
        last_audio_age_ms=audio,
    )
    result = dict(
        supervision=state,
        simulated=False,
        health=health,
        battery=dict(percent=None, measurement_valid=False, external_power=None, charging=None),
        event=dict(motion=ok and "motion" in sources, sound=ok and "vox" in sources),
    )
    if local:
        result["_event_id"] = data.get("event_id") if ok and sources else None
    return result
