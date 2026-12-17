"""Freigabekern und IPC-Fristen ohne GStreamer-Entwicklungsdateien."""

import subprocess
from pathlib import Path

from babycam.media.native.bindings import expiry


def test_native_decisions(tmp_path):
    root = Path(__file__).resolve().parents[1] / "native"
    exe = tmp_path / "test_gate"
    subprocess.run(
        [
            "cc",
            "-std=c11",
            "-pthread",
            "-Wall",
            "-Werror",
            "-I",
            root / "include",
            root / "src/authorization.c",
            root / "tests/test_gate.c",
            "-o",
            exe,
        ],
        check=True,
    )
    cases = "valid expired revoke stale unknown group wrong zero mismatch queue lease"
    for case in cases.split():
        subprocess.run([exe, case], check=True, timeout=5)


def test_native_expiry():
    source = dict(observed_at=4, state="HEALTHY", progress_at=4)
    encoder = dict(observed_at=4, state="STARTING", state_since=3.5)
    status = dict(published_at=4, components=dict(camera=source, h264=encoder))
    assert expiry(status, "video", 10) == 4_500_000_000
    assert expiry(status, "video", 4.25) == 4_250_000_000
