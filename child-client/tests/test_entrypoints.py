"""Smoke-Tests: Kein produktiver Dienst ohne implementierte Freigabe."""

from importlib.metadata import version
from unittest.mock import Mock

import pytest

from babycam.core.main import main as core_main
from babycam.media.main import main as media_main


def test_unimplemented_core_fails(capsys):
    assert core_main([]) == 1
    assert "noch nicht implementiert" in capsys.readouterr().err


def test_media_requires_explicit_mode(capsys, monkeypatch):
    monitor = Mock()
    monkeypatch.setattr("babycam.media.main.run_monitor", monitor)
    assert media_main([]) == 1
    assert "Kein produktiver Dienst verfügbar" in capsys.readouterr().out
    monitor.assert_not_called()


@pytest.mark.parametrize("entrypoint", [core_main, media_main])
def test_version(entrypoint, capsys):
    with pytest.raises(SystemExit) as exc:
        entrypoint(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == version("better-baby-cam-child")
