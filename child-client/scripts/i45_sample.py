"""Intervallmessung ohne Zugriff auf Medien, Zertifikate oder Sitzungsdateien."""

import argparse
import csv
import re
import subprocess
import sys
from pathlib import Path
from time import monotonic, sleep

UNITS = ("babycam-core", "babycam-media", "babycam-control@babycam")


def read_number(path):
    try:
        return int(Path(path).read_text().strip())
    except (OSError, ValueError):
        return None


def sample(unit, history, clock=monotonic):
    result = subprocess.run(
        ["systemctl", "show", unit, "-p", "MainPID,CPUUsageNSec,NRestarts,ActiveState"],
        capture_output=True,
        text=True,
        check=True,
        timeout=5,
    )
    fields = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    now = clock()
    pid = int(fields["MainPID"])
    raw = fields.get("CPUUsageNSec", "")
    cpu = int(raw) if raw.isdigit() else None
    load = None
    old = history.get(unit)
    if old and pid and old[0] == pid and cpu is not None and old[1] is not None:
        if now > old[2] and cpu >= old[1]:
            load = round((cpu - old[1]) / (now - old[2]) / 1e7, 2)
    history[unit] = pid, cpu, now
    mem = {}
    if pid:
        try:
            for line in Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines():
                if line.startswith(("Rss:", "Pss:", "Swap:")):
                    name, amount, _ = line.split()
                    mem[name] = int(amount)
        except OSError:
            pass
    return [
        round(now, 3),
        unit,
        fields["ActiveState"],
        pid,
        fields["NRestarts"],
        load,
        mem.get("Rss:"),
        mem.get("Pss:"),
        mem.get("Swap:"),
        read_number("/sys/class/thermal/thermal_zone0/temp"),
    ]


WIFI = {
    "signal": "rssi_dbm",
    "signal avg": "avg_dbm",
    "tx bitrate": "tx_mbps",
    "rx bitrate": "rx_mbps",
    "tx retries": "retries",
    "tx failed": "failed",
    "tx packets": "tx_packets",
    "rx packets": "rx_packets",
    "beacon loss": "beacon_loss",
    "freq": "mhz",
    "Power save": "power_save",
}


def wifi_fields(raw):
    values = {}
    for line in raw.splitlines():
        key, _, value = line.strip().partition(":")
        if key not in WIFI:
            continue
        token = value.strip().split()
        if token and re.fullmatch(r"-?\d+(?:\.\d+)?|on|off", token[0]):
            values[WIFI[key]] = token[0]
    return values


def wifi_sample():
    values = {}
    for args in (["link"], ["station", "dump"], ["get", "power_save"]):
        try:
            raw = subprocess.check_output(
                ["iw", "dev", "wlan0", *args], stderr=subprocess.DEVNULL, text=True, timeout=1
            )
            values.update(wifi_fields(raw))
        except (OSError, UnicodeError, subprocess.SubprocessError):
            pass
    return [values.get(name, "") for name in WIFI.values()] + [
        read_number("/sys/class/net/wlan0/statistics/" + field)
        for field in ("rx_dropped", "tx_dropped", "rx_errors", "tx_errors")
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--minutes", type=int, default=120)
    parser.add_argument("--interval", type=int, default=30)
    args = parser.parse_args()
    if not 1 <= args.minutes <= 1440 or not 5 <= args.interval <= 300:
        parser.error("Dauer 1–1440 min, Intervall 5–300 s")
    writer = csv.writer(sys.stdout)
    columns = "mono_s unit state pid restarts cpu_pct rss_kib pss_kib swap_kib temp_mc"
    errors = ["rx_drop", "tx_drop", "rx_err", "tx_err"]
    writer.writerow(columns.split() + list(WIFI.values()) + errors)
    start = monotonic()
    history = {}
    for offset in range(0, args.minutes * 60 + 1, args.interval):
        sleep(max(0, start + offset - monotonic()))
        wifi = wifi_sample()
        for unit in UNITS:
            try:
                writer.writerow(sample(unit, history) + wifi)
            except (KeyError, OSError, ValueError, subprocess.SubprocessError):
                history.pop(unit, None)
                writer.writerow([round(monotonic(), 3), unit, "missing"] + [""] * 7 + wifi)
        sys.stdout.flush()


if __name__ == "__main__":
    main()
