"""ALSA-Laborschnittstelle: Cleanup und Teilreads ohne Hardware prüfen."""

import ctypes
from unittest.mock import Mock

import pytest

from babycam.media import d10b_alsa_clock
from babycam.media.d10b_alsa_clock import AlsaClockCapture, TimingError


def test_failed_configuration_closes_without_drop(monkeypatch):
    lib = Mock()
    capture = AlsaClockCapture("hw:0,0")

    def open_pcm(handle, *args):
        ctypes.cast(handle, ctypes.POINTER(ctypes.c_void_p))[0] = 123
        return 0

    lib.snd_pcm_open.side_effect = open_pcm
    lib.snd_pcm_close.return_value = 0
    monkeypatch.setattr(d10b_alsa_clock, "load_alsa", lambda: lib)
    capture._configure = Mock(side_effect=TimingError("alsa_geometry_mismatch"))
    with pytest.raises(TimingError, match="geometry_mismatch"):
        capture.__enter__()
    lib.snd_pcm_drop.assert_not_called()
    lib.snd_pcm_close.assert_called_once()
    assert not capture.handle


def test_started_capture_drops_then_closes_even_if_drop_fails():
    lib = Mock()
    lib.snd_pcm_drop.return_value = -5
    lib.snd_pcm_close.return_value = 0
    capture = AlsaClockCapture("hw:0,0")
    capture.handle = ctypes.c_void_p(123)
    capture.lib = lib
    capture.started = True
    with pytest.raises(TimingError, match="alsa_drop_5"):
        capture.close()
    lib.snd_pcm_close.assert_called_once()
    assert not capture.handle
    assert not capture.started
    capture.close()
    lib.snd_pcm_close.assert_called_once()
