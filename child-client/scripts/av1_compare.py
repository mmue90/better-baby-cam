# SPDX-License-Identifier: GPL-3.0-or-later
"""AV1.9: Anfang und Ende eines Android-Laborlaufs ohne Rohdaten vergleichen."""

import argparse
import re
from pathlib import Path
from statistics import mean


def windows(lines):
    rows = []
    for line in lines:
        if not line.startswith("AV1 t_ms=") or " audio " not in line or " video " not in line:
            continue
        header, rest = line.split(" audio ", 1)
        audio, video = rest.split(" video ", 1)

        def fields(part):
            return {k: float(v) for k, v in re.findall(r"(\w+)=([0-9]+(?:\.[0-9]+)?)", part)}

        h, a, v = map(fields, (header, audio, video))
        if not h.get("sink") or not h.get("dt_ms"):
            continue
        rows.append((h["t_ms"], h["dt_ms"], a, v))
    if len(rows) < 2:
        raise ValueError("Zu wenige AV1-Messpunkte")
    start, end = rows[0][0], rows[-1][0]
    yield f"Beobachtung {(end - start) / 1000:.1f} s"
    if end - start < 55000:
        yield "Kurzlauf – kein vollständiger 60-s-Vergleich"
    for label, lo, hi in (("Anfang", start, start + 10000), ("Ende", end - 10000, end)):
        selected = [(a, v) for t, dt, a, v in rows if lo <= t - dt and t <= hi]
        yield f"{label} – {len(selected)} vollständige Intervalle"
        for index, key in (
            (0, "jb_ms"),
            (1, "jb_ms"),
            (0, "target_ms"),
            (0, "inserted_samples"),
            (0, "removed_samples"),
            (0, "concealed_samples"),
            (1, "device_playout_ms"),
        ):
            values = [pair[index][key] for pair in selected if key in pair[index]]
            operation = mean if key.endswith("_ms") else sum
            result = f"{operation(values):.2f}" if values else "?"
            name = "Ausgabe" if key == "device_playout_ms" else ("Audio", "Video")[index]
            yield f"{name} {key} {result} (n={len(values)})"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("android", type=Path)
    args = parser.parse_args()
    with args.android.open(encoding="utf-8") as source:
        for summary in windows(source):
            print(summary)
