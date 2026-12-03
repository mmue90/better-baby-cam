"""Smoke-Tests: Platzhalter dürfen keine Betriebsbereitschaft vortäuschen."""

from importlib.metadata import version

import pytest

from babycam.core.main import main as core_main
from babycam.media.main import main as media_main


@pytest.mark.parametrize("entrypoint", [core_main, media_main])
def test_unimplemented_service_fails(entrypoint, capsys):
    assert entrypoint([]) == 1
    assert "noch nicht implementiert" in capsys.readouterr().err


@pytest.mark.parametrize("entrypoint", [core_main, media_main])
def test_version(entrypoint, capsys):
    with pytest.raises(SystemExit) as exc:
        entrypoint(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == version("better-baby-cam-child")
