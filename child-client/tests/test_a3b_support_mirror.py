"""Die eigenständig kopierbare A3b-Laborhilfe bleibt bytegleich zum Simulator."""

from pathlib import Path

import pytest

MODULES = ("__init__.py", "protocol.py", "security.py", "pki.py", "webrtc_sender.py")


@pytest.mark.parametrize("name", MODULES)
def test_a3b_support_mirror(name):
    child = Path(__file__).resolve().parents[1]
    mirror = child / "scripts" / "a3b_support" / "lab" / name
    assert mirror.is_file()
    source = child.parent / "simulator" / "lab" / name
    if not (child.parent / "simulator").is_dir():
        pytest.skip("Nur child-client synchronisiert; Quellvergleich im vollständigen Repo")
    assert mirror.read_bytes() == source.read_bytes()
