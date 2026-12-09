"""Explizite, einmalige D8e.3-Laborinjektion in reale Komponentengesundheit."""

import logging
from time import monotonic

from babycam.common.protocol_v5 import ENCODERS, NAMES, fresh

LOG = logging.getLogger(__name__)
TARGETS = (*NAMES, "preparation")
STABLE_BEFORE_FAULT = 2.0
REASON = "lab_component_fault"


def target_health(runtime, name):
    """Nur der aktuelle Besitzerthread löst die aktuelle Health-Instanz auf."""
    camera = runtime.video._source.worker
    capture = runtime.audio._source.worker
    if name == "camera":
        worker = camera
    elif name == "motion":
        worker = camera.motion.worker if camera and camera.motion else None
    elif name == "h264":
        worker = camera.encoder._session if camera and camera.encoder else None
    elif name == "capture":
        worker = capture
    elif name == "vox":
        worker = runtime.audio._vox.worker if runtime.audio._vox else None
    elif name == "opus":
        worker = runtime.opus.worker if runtime.opus else None
    else:
        raise ValueError("Unbekannte Komponente")
    return worker.health if worker is not None else None


class LabFault:
    def __init__(self, target, *, clock=monotonic):
        if target not in TARGETS:
            raise ValueError("Unbekanntes Injektionsziel")
        self.target = target
        self.clock = clock
        self.armed_at = None
        self.signature = None
        self.injected = False

    def prepare(self):
        # Absichtlicher Fehler am Vorbereitungs-Einstieg, kein nativer Pluginfehler.
        from babycam.media.gst_opus import OpusPipelineError

        self.injected = True
        LOG.warning("lab_v5_fault target=preparation generation=None epoch=None")
        raise OpusPipelineError("lab_prepare_fault", "Labor-Vorbereitungsfehler")

    def poll(self, runtime, status):
        if self.injected or self.target == "preparation":
            return
        records = status["components"]
        now = self.clock()
        epoch, video, audio, link = runtime.bridge.desired()
        ready = (
            link == "CONNECTED"
            and all(
                records[name]["state"] == ("ACTIVE" if name in ENCODERS else "HEALTHY")
                and fresh(records[name], name, now)
                for name in NAMES
            )
            and video == tuple(records["h264"]["generation"])
            and audio == tuple(records["opus"]["generation"])
        )
        if not ready:
            self.armed_at = self.signature = None
            return
        signature = (epoch, *(tuple(records[name]["generation"]) for name in NAMES))
        if self.signature != signature:
            self.signature = signature
            self.armed_at = now
            return
        if now - self.armed_at < STABLE_BEFORE_FAULT:
            return
        health = target_health(runtime, self.target)
        if health is None:
            return
        snapshot = health.snapshot()
        generation = snapshot.generation
        if (
            snapshot.state != "HEALTHY"
            or [generation.source, generation.component] != records[self.target]["generation"]
        ):
            return
        # Keine manipulierten Statusfelder; normaler Fehler-/Cleanup-/Recovery-Pfad.
        health.fail(generation, REASON)
        self.injected = True
        LOG.warning(
            "lab_v5_fault target=%s generation=%s epoch=%d",
            self.target,
            (generation.source, generation.component),
            epoch,
        )
