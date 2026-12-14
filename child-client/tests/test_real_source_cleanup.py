"""Quellfehler, Cleanup-Fehler und Überlauf unabhängig testen (ohne Hardware)."""

from threading import Thread
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from babycam.media.real_media_sources import RealSources, SourceCleanupError
from babycam.media.webrtc_lab import LabError


def make_sources():
    gate = Mock()
    return RealSources(None, "42c028", "hw:0,0", 0, 80, gate, 0)


def test_processing_failure_does_not_invalidate_successful_resource_cleanup():
    sources = make_sources()
    release = Mock()

    def video():
        with sources._resource("video", "camera", lambda: None, release):
            raise LabError("REAL_APPSRC_FULL")

    sources.workers[0] = Thread(target=sources._run, args=("video", video))
    sources.workers[0].start()
    sources.workers[0].join()
    sources.close()
    status = sources.cleanup_report()
    assert status["resources"]["camera"] == "confirmed"
    assert status["source_errors"] == {"video": "REAL_APPSRC_FULL"}
    assert status["cleanup_errors"] == {}
    release.assert_called_once()
    with pytest.raises(LabError, match="REAL_APPSRC_FULL"):
        sources.raise_if_failed()


def test_both_failures_retained():
    sources = make_sources()

    def video():
        with sources._resource(
            "video", "camera", lambda: None, Mock(side_effect=RuntimeError("secret"))
        ):
            raise LabError("REAL_APPSRC_FULL")

    sources._run("video", video)
    status = sources.cleanup_report()
    assert status["source_errors"] == {"video": "REAL_APPSRC_FULL"}
    assert status["cleanup_errors"] == {"camera": "RuntimeError"}
    assert status["resources"]["camera"] == "unverified"
    with pytest.raises(SourceCleanupError):
        sources.close()


def test_failed_start_cannot_claim_cleanup_on_noop_close():
    sources = make_sources()
    close = Mock()

    def audio():
        with sources._resource("audio", "alsa", Mock(side_effect=RuntimeError()), close):
            pass

    sources._run("audio", audio)
    assert sources.cleanup_report()["resources"]["alsa"] == "unverified"
    close.assert_not_called()


@pytest.mark.parametrize("kind,items", [("video", 4), ("audio", 8)])
def test_full_appsrc_is_rejected_without_push(kind, items):
    sources = make_sources()
    src = Mock()
    src.get_property.side_effect = lambda name: items if name == "current-level-buffers" else 100
    sources.peer = SimpleNamespace(gst=Mock(), pipeline=Mock())
    sources.peer.pipeline.get_by_name.return_value = src
    unit = SimpleNamespace(
        data=b"x", capture_ns=sources.started, clock_low_ns=None, sequence=12, keyframe=False
    )
    with pytest.raises(LabError, match="REAL_APPSRC_FULL"):
        sources._submit(kind, unit, None)
    assert sources.stop.is_set()
    assert sources.rejected[kind]["queued_items"] == items
    assert sources.rejected[kind]["incoming_bytes"] == 1
    assert sources.rejected[kind]["reason"] == "items"
    src.emit.assert_not_called()
