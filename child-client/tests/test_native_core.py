"""Freigabekern und IPC-Fristen ohne GStreamer-Entwicklungsdateien."""

import subprocess
from pathlib import Path

from babycam.media.native.bindings import compare_age, expiry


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
    cases += " order size match capacity late other changed both"
    for case in cases.split():
        subprocess.run([exe, case], check=True, timeout=5)


def test_native_expiry():
    source = dict(observed_at=4, state="HEALTHY", progress_at=4)
    encoder = dict(observed_at=4, state="STARTING", state_since=3.5)
    status = dict(published_at=4, components=dict(camera=source, h264=encoder))
    assert expiry(status, "video", 10) == 4_500_000_000
    assert expiry(status, "video", 4.25) == 4_250_000_000


def test_shadow_age_boundary():
    for delta, expected in [(-1, False), (0, False), (1, True)]:
        sample = compare_age(400, 400 + delta, 100, 100, 300)
        assert sample["age_boundary_crossed"] is expected
        assert sample["python_age_at_c_ns"] == sample["c_age_ns"] == 300
        assert sample["delta_ns"] == delta
        assert sample["age_equal_at_reference"]
    assert not compare_age(401, 405, 100, 100, 300)["age_boundary_crossed"]
    assert not compare_age(400, 405, 100, 99, 300)["age_boundary_crossed"]
    assert compare_age(400, None, 100, None, 300)["age_boundary_crossed"] is None
