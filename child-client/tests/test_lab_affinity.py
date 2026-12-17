"""Laboroptionen ohne Eingriff in die reale Kernzuordnung prüfen."""

import argparse
import os

import pytest

from babycam.media.lab_affinity import bind_worker, parse_affinity, worker_affinity


@pytest.mark.parametrize("value", ["", "x=0", "video=-1", "video=4", "audio=1,audio=2"])
def test_invalid_assignment(monkeypatch, value):
    monkeypatch.setattr(os, "sched_getaffinity", lambda tid: {0, 1, 2, 3})
    with pytest.raises(argparse.ArgumentTypeError):
        parse_affinity(value)


def test_opt_in_and_readback(monkeypatch):
    calls = []
    monkeypatch.setattr(os, "sched_getaffinity", lambda tid: {2})
    monkeypatch.setattr(os, "sched_setaffinity", lambda tid, mask: calls.append((tid, mask)))
    with worker_affinity(parse_affinity("video-rtp=2")):
        bind_worker("audio")
        bind_worker("video-rtp")
        bind_worker("video-rtp")
    bind_worker("video-rtp")
    assert calls == [(0, {2})]


def test_wrong_mask(monkeypatch):
    monkeypatch.setattr(os, "sched_getaffinity", lambda tid: {1})
    monkeypatch.setattr(os, "sched_setaffinity", lambda tid, mask: None)
    with worker_affinity({"audio": 2}), pytest.raises(RuntimeError):
        bind_worker("audio")
