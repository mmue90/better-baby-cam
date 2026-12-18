# SPDX-License-Identifier: GPL-3.0-or-later
"""AV2-Auswertung ohne reale Medien oder Netzwerk."""

from pathlib import Path
from runpy import run_path

analyze = run_path(str(Path(__file__).parents[1] / "scripts" / "av2_compare.py"))["analyze"]


def test_gap_and_freeze():
    sender = (
        "AV2 session sessions=1 sending=2 video_sr=1 audio_sr=1 receiving=1 rr=1 feedback=0\n"
        "AV2 audio second=3 packets=40 max_gap_ns=110000000 end_ns=3700000000\n"
        "runner exit=0 sender=0 tee=0 profile_s=60"
    )
    receiver = (
        "AV2 mode=B max_packets=12\n60-s-Labortest erfolgreich NORMAL_DONE\n"
        "AV1 t_ms=5000 sink=3 audio jb_ms=230 packets_delta=0 concealed_samples=500 "
        "video jb_ms=42 freezes_delta=1 packets_delta=42\n"
    )
    report = "\n".join(analyze(sender, receiver))
    assert "Modus B, Abschluss 60 s bestätigt=True" in report
    assert "110.0 ms in Sekunde 3" in report
    assert "Verdeckung 500.0, Freezes 1.0" in report
    assert "video_sr=1 audio_sr=1" in report


def test_unknown():
    report = "\n".join(analyze("", ""))
    assert "Modus ?, Abschluss 60 s bestätigt=False" in report
    assert "Paketpausen unbekannt" in report
    assert "Keine gemeinsamen Pufferwerte" in report
