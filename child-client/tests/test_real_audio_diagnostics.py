"""Startentkopplung, Zeitmessungen und XRUN-Abbruch ohne Medienhardware."""

from threading import Event
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest

from babycam.media.d10b_clock import TimingError
from babycam.media.real_audio_diagnostics import AudioDiagnostics, wait_video_start
from babycam.media.real_media_sources import RealSources
from babycam.media.webrtc_lab import LabError


class Clock:
    def __init__(self):
        self.now = 0

    def __call__(self):
        return self.now


def test_read_intervals_and_failed_read_preserved():
    clock = Clock()
    diagnostics = AudioDiagnostics(160, clock=clock)
    diagnostics.confirmed_geometry(7680)
    source = Mock()

    def read():
        clock.now += 20_000_000
        return None, SimpleNamespace(avail_frames=480)

    source.read.side_effect = read
    diagnostics.read(source)
    clock.now += 5_000_000
    diagnostics.read(source)
    clock.now += 100_000_000

    def fail():
        clock.now += 1_000_000
        raise TimingError("alsa_read_32")

    source.read.side_effect = fail
    with pytest.raises(TimingError, match="alsa_read_32"):
        diagnostics.read(source)
    report = diagnostics.report()
    assert report["confirmed_buffer_frames"] == 7680
    assert report["read_blocks"] == 2
    assert report["max_read_start_gap_ns"] == 120_000_000
    assert report["max_between_reads_ns"] == 100_000_000
    assert report["post_read_avail_frames_peak_sampled"] == 480
    assert report["xrun_count"] == 1
    assert report["read_failure"]["since_last_success_ns"] == 101_000_000
    assert report["stages"]["alsa_read"]["calls"] == 3
    assert report["stages"]["alsa_read"]["max_ns"] == 20_000_000
    assert source.read.call_count == 3
    # Keine Recovery und keine neuen Medien nach dem XRUN.


@pytest.mark.parametrize(
    "code,xrun",
    [
        ("alsa_wait_32", True),
        ("alsa_htimestamp_32", True),
        ("alsa_status_xrun", True),
        ("alsa_read_timeout", False),
    ],
)
def test_xrun_classification(code, xrun):
    diagnostics = AudioDiagnostics(80)
    source = Mock()
    source.read.side_effect = TimingError(code)
    with pytest.raises(TimingError, match=code):
        diagnostics.read(source)
    assert diagnostics.report()["xrun_count"] == int(xrun)
    assert diagnostics.report()["read_failure"]["xrun"] is xrun


def test_wait_stops_on_video_ready():
    clock = Clock()
    ready = Event()
    stop = Mock()
    stop.is_set.return_value = False

    def wait(seconds):
        clock.now += round(seconds * 1e9)
        ready.set()

    stop.wait.side_effect = wait
    assert wait_video_start(ready, stop, lambda: True, 100_000_000, clock=clock)
    stop.wait.assert_called_once_with(0.02)


def test_wait_does_not_extend_deadline_or_ignore_revocation():
    ready, stop = Event(), Event()
    assert not stop.is_set()
    with pytest.raises(LabError, match="REAL_SOURCE_START_TIMEOUT"):
        wait_video_start(ready, stop, lambda: True, 0, clock=lambda: 0)
    with pytest.raises(LabError, match="REAL_REVOKED"):
        wait_video_start(ready, stop, lambda: False, 100, clock=lambda: 0)
    stop.set()
    ready.set()
    assert not wait_video_start(ready, stop, lambda: True, 100, clock=lambda: 0)


def test_audio_worker_never_opens_alsa_if_stopped_waiting_for_video(monkeypatch):
    from babycam.media import d10b_alsa_clock, gst_opus

    pipeline = Mock()
    alsa = Mock()
    monkeypatch.setattr(gst_opus, "GstOpusPipeline", lambda: pipeline)
    monkeypatch.setattr(d10b_alsa_clock, "AlsaClockCapture", alsa)
    gate = Mock()
    sources = RealSources(None, "42c028", "hw:0,0", 0, 160, gate, 0)

    def start():
        sources.stop.set()

    pipeline.start.side_effect = start
    sources._audio()
    alsa.assert_not_called()
    pipeline.close.assert_called_once()
    assert sources.cleanup_report()["resources"]["alsa"] == "not_started"


def test_audio_worker_starts_after_video_and_fails_closed_on_xrun(monkeypatch):
    from babycam.media import d10b_alsa_clock, gst_opus

    pipeline = Mock()
    source = MagicMock(buffer_frames=7680)
    source.read.side_effect = TimingError("alsa_read_32")
    monkeypatch.setattr(gst_opus, "GstOpusPipeline", lambda: pipeline)
    gate = Mock()
    gate.is_set.return_value = True
    sources = RealSources(None, "42c028", "hw:0,0", 0, 160, gate, 0)
    sources.video_ready.set()

    def open_source(*args, **kwargs):
        assert sources.video_ready.is_set()
        assert kwargs["buffer_ms"] == 160
        return source

    monkeypatch.setattr(d10b_alsa_clock, "AlsaClockCapture", open_source)
    sources._run("audio", sources._audio)
    assert sources.stop.is_set()
    gate.clear.assert_called()
    source.close.assert_called_once()
    pipeline.close.assert_called_once()
    assert sources.cleanup_report()["source_errors"] == {"audio": "alsa_read_32"}
    assert sources.cleanup_report()["cleanup_errors"] == {}
    assert sources.audio_diagnostics.report()["xrun_count"] == 1
    pipeline.push.assert_not_called()
