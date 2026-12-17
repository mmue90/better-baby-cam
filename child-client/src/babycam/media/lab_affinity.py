"""Optionale CPU-Bindung im einmaligen D10c-Laborprozess."""

import argparse
import logging
import os
from contextlib import contextmanager
from threading import get_native_id

LOG = logging.getLogger(__name__)
ROLES = ("video", "audio", "video-rtp", "audio-rtp")
_targets = {}
_bound = {}


def parse_affinity(value):
    result = {}
    for pair in value.split(","):
        role, _, number = pair.partition("=")
        if role not in ROLES or role in result or not number.isdecimal() or len(number) > 5:
            raise argparse.ArgumentTypeError("Ungültige oder doppelte Worker-Zuordnung")
        cpu = int(number)
        if cpu not in os.sched_getaffinity(0):
            raise argparse.ArgumentTypeError("CPU nicht verfügbar")
        result[role] = cpu
    return result


@contextmanager
def worker_affinity(targets):
    # Der Runner beendet sich nach einer Sitzung. Keine fremden TIDs setzen.
    _targets.update(targets)
    try:
        yield
    finally:
        if targets:
            LOG.info("v5_affinity requested=%s applied=%s", targets, _bound)
        _targets.clear()
        _bound.clear()


def bind_worker(role):
    cpu = _targets.get(role)
    if cpu is None:
        return
    tid = get_native_id()
    if _bound.get(role) == tid:
        return
    if tid in _bound.values():
        raise RuntimeError("Geteilter Worker kann nicht separat gebunden werden")
    os.sched_setaffinity(0, {cpu})
    if os.sched_getaffinity(0) != {cpu}:
        raise RuntimeError("CPU-Bindung nicht bestätigt")
    _bound[role] = tid
    LOG.info("v5_affinity_applied role=%s tid=%d cpu=%d", role, tid, cpu)
