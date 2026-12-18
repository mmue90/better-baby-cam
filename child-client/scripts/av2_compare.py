# SPDX-License-Identifier: GPL-3.0-or-later
"""AV2 – je Lauf Pi- und Android-Log in dieser Reihenfolge übergeben."""

import argparse
import re
from pathlib import Path
from statistics import median


def number(line, key):
    match = re.search(rf"\b{key}=([0-9]+(?:\.[0-9]+)?)(?=\s|$)", line)
    return float(match[1]) if match else None


def analyze(sender, receiver):
    mode = re.search(r"AV2 mode=([AB]) ", receiver)
    label = mode[1] if mode else "?"
    complete = "runner exit=0 sender=0 tee=0 profile_s=60" in sender and (
        "60-s-Labortest erfolgreich" in receiver and "NORMAL_DONE" in receiver
    )
    yield f"Modus {label}, Abschluss 60 s bestätigt={complete}"
    for line in sender.splitlines():
        if "AV2 session " in line:
            keys = ("sessions", "sending", "video_sr", "audio_sr", "receiving", "rr", "feedback")
            yield "RTCP " + " ".join(
                f"{key}={int(v) if (v := number(line, key)) is not None else '?'}" for key in keys
            )
    for kind in ("audio", "video"):
        gaps = [
            (int(gap) / 1e6, int(sec))
            for sec, gap in re.findall(
                rf"AV2 {kind} second=(\d+) packets=\d+ max_gap_ns=(\d+)", sender
            )
        ]
        if gaps:
            peak, second = max(gaps)
            yield f"Pi {kind} größte Paketpause {peak:.1f} ms in Sekunde {second}"
        else:
            yield f"Pi {kind} Paketpausen unbekannt"
    start = None
    samples = []
    for line in receiver.splitlines():
        if not line.startswith("AV1 t_ms=") or " audio " not in line or " video " not in line:
            continue
        header, rest = line.split(" audio ", 1)
        audio, video = rest.split(" video ", 1)
        t = number(header, "t_ms")
        if t is None or not number(header, "sink"):
            continue
        if start is None:
            start = t
        a, v = number(audio, "jb_ms"), number(video, "jb_ms")
        if a is not None and v is not None:
            samples.append((t, a, v))
        concealed = number(audio, "concealed_samples")
        freezes = number(video, "freezes_delta")
        ap = number(audio, "packets_delta")
        vp = number(video, "packets_delta")
        if concealed or freezes or ap == 0 or vp == 0:
            yield (
                f"Android bis {(t - start) / 1000:.2f} s, Pakete A/V {ap}/{vp}, "
                f"Verdeckung {concealed}, Freezes {freezes}, Audio-JB {a} ms"
            )
    if samples:
        duration = (samples[-1][0] - samples[0][0]) / 1000
        yield f"Gemeinsame Intervalle {len(samples)}, Spanne {duration:.1f} s"
        for name, col in (("Audio", 1), ("Video", 2)):
            values = [row[col] for row in samples]
            yield f"{name} JB Median {median(values):.1f} ms, Maximum {max(values):.1f} ms"
    else:
        yield "Keine gemeinsamen Pufferwerte"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path)
    args = parser.parse_args()
    if len(args.logs) % 2:
        parser.error("Je Lauf ein Paar aus Pi- und Android-Log angeben")
    for idx in range(0, len(args.logs), 2):
        print(f"Lauf {idx // 2 + 1}")
        for result in analyze(*(p.read_text(encoding="utf-8") for p in args.logs[idx : idx + 2])):
            print(result)
