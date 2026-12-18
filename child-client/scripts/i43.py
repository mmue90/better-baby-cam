"""I4.3 – geführter Verbindungstest im beaufsichtigten Labor ohne Kind."""

import argparse
import json
import os
import re
import runpy
import signal
import subprocess
import sys
from itertools import pairwise
from pathlib import Path
from time import monotonic, sleep, strftime
from types import SimpleNamespace

diag = SimpleNamespace(**runpy.run_path(str(Path(__file__).with_name("i23.py"))))
CONTROL = "babycam-control@babycam.service"
NAMES = (*diag.UNITS, CONTROL)
MARKER = Path("/run/babycam-i43")
ACK = re.compile(r"i43_ack seq=(\d+) hb=(\d+) age_ms=(\d+) state=([A-Z_]+)$")
PLAN = (
    ("Start", 10, "Verbindung und Messwerte prüfen", None),
    ("A", 300, "Display an, Verbindung beobachten", None),
    ("B", 120, "Jetzt Display sperren, App weiterlaufen lassen", None),
    ("C", 20, "Jetzt Display entsperren und WLAN am Handy ausschalten. Alarm prüfen", None),
    ("D", 45, "Jetzt WLAN am Handy einschalten. Automatische Rückkehr prüfen", None),
    ("E", 15, "Media wird gestoppt. Sensoralarm bei bestehender Sitzung prüfen", diag.MEDIA),
    ("F", 30, "Media wird gestartet. Rückkehr zu MONITORING prüfen", None),
    ("G1", 15, "Control wird gestoppt. Verbindungsalarm prüfen", CONTROL),
    ("G2", 45, "Control wird gestartet. Wiederverbindung prüfen", None),
    ("H1", 12, "Core wird gestoppt. CORE_UNAVAILABLE prüfen", diag.CORE),
    ("H2", 30, "Core wird gestartet. Rückkehr zu MONITORING prüfen", None),
)


def events(start, end):
    raw = diag.command(
        "journalctl",
        "-b",
        "-u",
        CONTROL,
        "--no-pager",
        "-o",
        "json",
        "--output-fields=MESSAGE",
        "-g",
        "i43_ack|control_session=|control_ready",
        "-n",
        "500",
    )
    result = []
    for line in raw.splitlines():
        if not line.startswith("{"):
            continue
        row = json.loads(line)
        at = int(row["__MONOTONIC_TIMESTAMP"]) / 1e6
        if not start <= at <= end:
            continue
        message = row["MESSAGE"]
        match = ACK.search(message)
        if match:
            seq, hb, age, state = match.groups()
            result.append((at, "ack", int(seq), int(hb), int(age), state))
        elif "control_session=open" in message:
            result.append((at, "open"))
        elif "control_session=closed" in message:
            result.append((at, "closed"))
        elif "control_ready" in message:
            result.append((at, "ready"))
    return sorted(result)


def assess(phase, start, end, rows):
    kinds = [row[1] for row in rows]
    acks = [row for row in rows if row[1] == "ack"]
    times = [start, *(row[0] for row in acks), end]
    gap = max(b - a for a, b in pairwise(times))
    if phase == "C":
        return "closed" in kinds and not any(row[0] > end - 5 for row in acks)
    if phase == "G1":
        return not any(row[0] > start + 2 for row in acks)
    if len(acks) < 2 or end - acks[-1][0] >= 4:
        return False
    if phase in ("D", "G2"):
        if "open" not in kinds or kinds[-1] != "ack":
            return False
        if phase == "G2" and "ready" not in kinds:
            return False
    elif gap >= 4 or "closed" in kinds or "open" in kinds:
        return False
    checked = acks[-2:] if phase in ("D", "G2") else acks
    if phase in ("D", "G2") and rows[-2:] != checked:
        return False
    if any(row[4] >= 4000 for row in checked) or checked[-1][0] - checked[-2][0] >= 4:
        return False
    if any(b[2] <= a[2] or b[3] < a[3] for a, b in pairwise(checked)):
        return False
    if checked[-1][3] <= checked[0][3]:
        return False
    expected = {"E": "IPC_LOST", "H1": "CORE_UNAVAILABLE"}.get(phase, "MONITORING")
    if phase in ("E", "F") and any(row[5] == "CORE_UNAVAILABLE" for row in checked):
        return False
    if phase in ("E", "H1"):
        # Nach dem ersten bestätigten Ausfall darf die Ursache nicht mehr wechseln.
        first = next((i for i, row in enumerate(checked) if row[5] == expected), len(checked))
        return first <= len(checked) - 2 and all(row[5] == expected for row in checked[first:])
    states = checked if phase in ("Start", "A", "B") else checked[-2:]
    return all(row[5] == expected for row in states)


def switch(action, unit):
    diag.command("systemctl", action, unit, timeout=90)


def interrupt(signum, frame):
    raise KeyboardInterrupt


def run(*, short=False):
    initial = diag.units(NAMES)
    if not all(diag.healthy(initial[name]) for name in diag.UNITS):
        raise RuntimeError("Core und Media müssen gesund laufen")
    if initial[CONTROL]["ActiveState"] != "active":
        raise RuntimeError("Control zuerst starten")
    ids = {name: row["InvocationID"] for name, row in initial.items()}
    previous = {}
    failed = []
    stopped = None
    MARKER.mkdir(mode=0o755)
    try:
        for phase, duration, prompt, target in PLAN:
            if short and phase not in ("Start", "E", "F", "H1", "H2"):
                continue
            start = monotonic()
            print(f"\n{strftime('%H:%M:%S')} [{phase}] {prompt} ({duration} s)", flush=True)
            if target:
                stopped = target
                switch("stop", target)
            elif stopped:
                switch("start", stopped)
                new = diag.units(NAMES)[stopped]
                if not new["InvocationID"] or new["InvocationID"] == ids[stopped]:
                    raise RuntimeError("Keine neue Dienstinstanz")
                ids[stopped] = new["InvocationID"]
                stopped = None
            history = []
            previous.clear()
            deadline = monotonic() + duration
            while True:
                state = diag.sample(previous, phase, history, names=NAMES)
                for name, row in state.items():
                    if name == target:
                        if row["ActiveState"] != "inactive":
                            raise RuntimeError(f"{name} nicht angehalten")
                    elif row["ActiveState"] != "active" or row["InvocationID"] != ids[name]:
                        raise RuntimeError(f"Unerwarteter Ausfall oder Neustart von {name}")
                remaining = deadline - monotonic()
                if remaining <= 0:
                    break
                sleep(min(10 if phase in ("A", "B") else 5, remaining))
            end = monotonic()
            rows = events(start, end)
            ok = assess(phase, start, end, rows)
            diag.emit(
                phase=phase,
                start_s=start,
                end_s=end,
                control_events=rows,
                resources=diag.summary(history, NAMES),
                pi_ok=ok,
            )
            if not ok:
                failed.append(phase)
                if phase in ("Start", "D", "F", "G2"):
                    raise RuntimeError(f"Phase {phase}: Verbindung nicht bestätigt")
        diag.emit(failed=failed, android="manuell prüfen")
        return 2 if failed else 0
    finally:
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, signal.SIG_IGN)
        try:
            if stopped:
                switch("start", stopped)
        finally:
            MARKER.rmdir()


if __name__ == "__main__":
    if os.geteuid() != 0:
        sys.exit("Über bash scripts/test_i43.sh starten")
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, interrupt)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--short", action="store_true", help="Nur Start, E/F und H")
    args = parser.parse_args()
    try:
        sys.exit(run(short=args.short))
    except KeyboardInterrupt:
        sys.exit("I4.3 abgebrochen")
    except (OSError, RuntimeError, subprocess.SubprocessError, KeyError, ValueError) as exc:
        sys.exit(f"I4.3 fehlgeschlagen: {exc}")
