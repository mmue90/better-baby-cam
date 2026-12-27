"""Intervallmessung ohne Zugriff auf Medien, Zertifikate oder Sitzungsdateien."""

import argparse
import csv
import os
import re
import subprocess
import sys
from pathlib import Path
from time import monotonic, process_time, sleep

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


TICKS = os.sysconf("SC_CLK_TCK")


def process(pid):
    root = Path(f"/proc/{pid}")
    fields = (root / "stat").read_text().rsplit(")", 1)[1].split()
    if fields[0] in ("Z", "X"):
        raise ValueError("Prozess beendet")
    return int(fields[19]), int(fields[11]) + int(fields[12])


def discover(unit):
    result = subprocess.check_output(
        ["systemctl", "show", unit, "-p", "MainPID,NRestarts"], text=True, timeout=3
    )
    fields = dict(line.split("=", 1) for line in result.splitlines())
    pid = int(fields["MainPID"])
    return pid, process(pid)[0], int(fields["NRestarts"])


def lightweight(unit, cache, history, pss):
    pid, born, restarts = cache[unit]
    identity, ticks = process(pid)
    if identity != born:
        raise ValueError("PID neu vergeben")
    now = monotonic()
    previous = history.get(unit)
    load = None
    if previous and now > previous[0] and ticks >= previous[1]:
        load = round(100 * (ticks - previous[1]) / TICKS / (now - previous[0]), 2)
    history[unit] = now, ticks
    root = Path(f"/proc/{pid}")
    mem = {}
    for filename in (["status", "smaps_rollup"] if pss else ["status"]):
        try:
            for line in (root / filename).read_text().splitlines():
                if line.startswith(("VmRSS:", "VmSwap:", "Pss:")):
                    name, amount, _ = line.split()
                    mem[name] = int(amount)
        except OSError:
            pass
    return [
        round(now, 3),
        unit,
        "running",
        pid,
        restarts,
        load,
        mem.get("VmRSS:"),
        mem.get("Pss:"),
        mem.get("VmSwap:"),
        read_number("/sys/class/thermal/thermal_zone0/temp"),
    ]


def wireless():
    values = {}
    try:
        for line in Path("/proc/net/wireless").read_text().splitlines():
            if line.strip().startswith("wlan0:"):
                level = int(line.split()[3].rstrip("."))
                if -127 <= level < 0:
                    values["rssi_dbm"] = level
    except (OSError, ValueError, IndexError):
        pass
    base = "/sys/class/net/wlan0/statistics/"
    for name in ("tx_packets", "rx_packets"):
        values[name] = read_number(base + name)
    return [values.get(name) for name in WIFI.values()] + [
        read_number(base + name) for name in ("rx_dropped", "tx_dropped", "rx_errors", "tx_errors")
    ]


def refresh(cache, unit):
    try:
        cache[unit] = discover(unit)
    except (KeyError, OSError, ValueError, IndexError, subprocess.SubprocessError):
        cache.pop(unit, None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--minutes", type=int, default=120)
    parser.add_argument("--interval", type=int, default=30)
    parser.add_argument("--legacy", action="store_true")
    parser.add_argument("--pss", action="store_true", help="PSS höchstens einmal pro Minute")
    args = parser.parse_args()
    if not 1 <= args.minutes <= 1440 or not 5 <= args.interval <= 300:
        parser.error("Dauer 1–1440 min, Intervall 5–300 s")
    writer = csv.writer(sys.stdout)
    columns = "mono_s unit state pid restarts cpu_pct rss_kib pss_kib swap_kib temp_mc"
    errors = ["rx_drop", "tx_drop", "rx_err", "tx_err"]
    extra = ["mode", "sample_ms", "cpu_ms", "sampler_pct", "late_ms", "pss_read"]
    writer.writerow(columns.split() + list(WIFI.values()) + errors + extra)
    cache = {}
    if not args.legacy:
        os.nice(10)
        for unit in UNITS:
            refresh(cache, unit)
    start = monotonic()
    cpu_start = process_time()
    next_pss = start
    history = {}
    retry = {}
    for offset in range(0, args.minutes * 60 + 1, args.interval):
        sleep(max(0, start + offset - monotonic()))
        before = monotonic()
        cpu = process_time()
        pss = args.pss and before >= next_pss
        if pss:
            next_pss = before + 60
        wifi = wifi_sample() if args.legacy else wireless()
        rows = []
        mode = "legacy" if args.legacy else "light"
        for unit in UNITS:
            try:
                if args.legacy:
                    row = sample(unit, history)
                else:
                    if unit not in cache and before >= retry.get(unit, 0):
                        mode = "rediscover"
                        refresh(cache, unit)
                        retry[unit] = before + 30
                    row = lightweight(unit, cache, history, pss)
            except (KeyError, IndexError, OSError, ValueError, subprocess.SubprocessError):
                cache.pop(unit, None)
                history.pop(unit, None)
                row = [round(monotonic(), 3), unit, "missing"] + [""] * 7
            rows.append(row)
        end = monotonic()
        used = process_time()
        pct = round(100 * (used - cpu_start) / (end - start), 4) if offset else None
        timing = [
            mode,
            round((end - before) * 1000, 3),
            round((used - cpu) * 1000, 3),
            pct,
            round((before - start - offset) * 1000, 3),
            int(pss or args.legacy),
        ]
        for row in rows:
            writer.writerow(row + wifi + timing)
        sys.stdout.flush()


if __name__ == "__main__":
    main()
