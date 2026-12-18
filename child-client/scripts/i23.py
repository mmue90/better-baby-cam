"""I2.3 – externe Messung und beaufsichtigte Ausfalltests der lokalen Dienste."""

import argparse
import json
import os
import signal
import subprocess
import sys
from pathlib import Path
from time import monotonic, sleep

UNITS = ("babycam-media.service", "babycam-core.service")
MEDIA, CORE = UNITS
HEALTHY = "Lokale Analyse aktiv, Übertragung gesperrt"
FIELDS = ("VmRSS", "VmHWM", "RssAnon", "RssFile", "RssShmem", "VmSwap")
PROPS = (
    "Id,ActiveState,MainPID,NRestarts,Result,WatchdogTimestampMonotonic,"
    "ControlGroup,CPUUsageNSec,StatusText,InvocationID,WatchdogUSec,ExecStart"
)


def emit(**data):
    print(json.dumps(data, ensure_ascii=False), flush=True)


def command(*args, timeout=8):
    return subprocess.check_output(args, timeout=timeout, text=True).strip()


def number(value):
    return int(value) if value and value.isdecimal() else None


def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ""


def memory(path, keys):
    result = dict.fromkeys(keys)
    for line in read(path).splitlines():
        key, _, value = line.partition(":")
        if key in result and value.endswith(" kB"):
            result[key] = number(value[:-3].strip())
    return result


def processes(unit, proc=Path("/proc"), groups=Path("/sys/fs/cgroup")):
    group = unit.get("ControlGroup", "")
    pid = number(unit.get("MainPID"))
    if not pid:
        return [], None
    ids = set()
    if group and group != "/" and group.endswith("/" + unit["Id"]):
        members = groups / group.lstrip("/") / "cgroup.procs"
        ids = {int(x) for x in read(members).split() if x.isdecimal()}
    complete = pid in ids
    ids.add(pid)
    rows = []
    for member in sorted(ids):
        root = proc / str(member)
        stats = memory(root / "status", FIELDS)
        stats.update(memory(root / "smaps_rollup", ("Pss",)))
        # Nur Prozessnamen, keine Argumente oder Umgebungsvariablen protokollieren.
        rows.append(dict(pid=member, name=read(root / "comm"), **stats))
    values = [row["Pss"] for row in rows]
    return rows, sum(values) if complete and None not in values else None


def system():
    stats = memory(Path("/proc/meminfo"), ("MemAvailable", "CmaFree", "CmaTotal", "SwapFree"))
    temp = number(read(Path("/sys/class/thermal/thermal_zone0/temp")))
    mask = None
    try:
        raw = command("vcgencmd", "get_throttled", timeout=2)
        if raw.startswith("throttled=0x"):
            mask = int(raw.split("=")[1], 16)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return dict(
        **stats,
        temperature_c=None if temp is None else temp / 1000,
        throttle_mask=mask,
        throttled=None if mask is None else bool(mask & 4),
        undervoltage=None if mask is None else bool(mask & 1),
    )


def units(names=UNITS):
    raw = command("systemctl", "show", *names, "--property=" + PROPS)
    result = {}
    for block in raw.split("\n\n"):
        row = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        result[row["Id"]] = row
    if set(result) != set(names):
        raise RuntimeError("Unvollständige Dienstabfrage")
    return result


def cpu(old, new):
    if old and old["invocation"] and old["invocation"] == new["invocation"]:
        if old["cpu_ns"] is not None and new["cpu_ns"] is not None:
            elapsed = new["time_s"] - old["time_s"]
            delta = new["cpu_ns"] - old["cpu_ns"]
            if elapsed > 0 and delta >= 0:
                return round(delta / elapsed / 1e7, 2)
    return None


def sample(previous, label, history=None, *, names=UNITS):
    state = units(names)
    now = monotonic()
    host = system()
    if history is not None:
        history.append(dict(time_s=now, host=host))
    emit(sample=label, time_s=now, system=host, memory_unit="KiB")
    for name, row in state.items():
        members, pss = processes(row)
        data = dict(
            unit=name,
            time_s=now,
            invocation=row.get("InvocationID"),
            pid=number(row.get("MainPID")),
            restarts=number(row.get("NRestarts")),
            cpu_ns=number(row.get("CPUUsageNSec")),
            pss_kib=pss,
        )
        old = previous.get(name)
        usage = cpu(old, data)
        change = None
        if old and old["invocation"] and old["invocation"] == data["invocation"]:
            if pss is not None and old["pss_kib"] is not None:
                change = pss - old["pss_kib"]
        emit(**data, cpu_pct=usage, pss_delta_kib=change, processes=members)
        if history is not None:
            history[-1][name] = dict(data, cpu_pct=usage)
        previous[name] = data
    return state


def interruptions(row):
    prefix = HEALTHY + " interruptions="
    text = row["StatusText"]
    return number(text[len(prefix) :]) if text.startswith(prefix) else None


def healthy(row):
    return (
        row["ActiveState"] == "active"
        and (row["StatusText"] == HEALTHY or interruptions(row) is not None)
        and row["Result"] == "success"
        and int(row["MainPID"]) > 1
        and bool(row.get("InvocationID"))
        and row.get("WatchdogTimestampMonotonic") not in (None, "", "0", "n/a")
    )


def changed(before, after):
    return {n for n in UNITS if before[n]["InvocationID"] != after[n]["InvocationID"]}


def recovered(case, before, after, evidence):
    if not all(healthy(row) for row in after.values()):
        return False
    if any(
        before[n]["WatchdogTimestampMonotonic"] == after[n]["WatchdogTimestampMonotonic"]
        for n in UNITS
    ):
        return False
    replaced = changed(before, after)
    expected = set() if case == "ipc" else {target_for(case)}
    if replaced != expected:
        return False
    for name in UNITS:
        delta = int(after[name]["NRestarts"]) - int(before[name]["NRestarts"])
        if name not in replaced and delta != 0:
            return False
        if name in replaced and case.endswith("watchdog") and delta != 1:
            return False
    if case in ("ipc", "media", "watchdog"):
        old = interruptions(before[CORE])
        new = interruptions(after[CORE])
        if old is None or new != old + 1:
            return False
    return case == "core" or evidence


def target_for(case):
    return CORE if case in ("ipc", "core", "core_watchdog") else MEDIA


def disconnected(start):
    raw = command("journalctl", "-b", "-u", CORE, "-n", "100", "--no-pager", "-o", "json")
    for line in raw.splitlines():
        entry = json.loads(line)
        if int(entry["__MONOTONIC_TIMESTAMP"]) >= start * 1e6:
            if "IPC getrennt oder ungültig" in entry.get("MESSAGE", ""):
                return True
    return False


def resume(fd):
    try:
        signal.pidfd_send_signal(fd, signal.SIGCONT)
    except ProcessLookupError:
        pass


def exercise(case):
    previous = {}
    before = sample(previous, case + "_before")
    for name, row in before.items():
        role = "media" if name == MEDIA else "core"
        if not healthy(row) or f"-m babycam.local_service {role}" not in row["ExecStart"]:
            raise RuntimeError("Lokale I2-Dienste müssen gesund laufen")
        if row["WatchdogUSec"] not in ("10s", "10000000"):
            raise RuntimeError("Unerwartete Watchdog-Frist")
    if interruptions(before[CORE]) is None:
        raise RuntimeError("Core mit I2.3.1 erforderlich")
    target = target_for(case)
    fd = None
    evidence = False
    ipc_loss = False
    start = monotonic()
    try:
        if case in ("core", "media"):
            command("systemctl", "restart", "--no-block", target)
        else:
            fd = os.pidfd_open(int(before[target]["MainPID"]))
            current = units()[target]
            if current["MainPID"] != before[target]["MainPID"] or not healthy(current):
                raise RuntimeError("Dienst während der Vorbereitung gewechselt")
            start = monotonic()
            signal.pidfd_send_signal(fd, signal.SIGSTOP)
            if case == "ipc":
                sleep(4)
                resume(fd)
        baseline = None
        while monotonic() - start < 100:
            sleep(0.5)
            state = units()
            if case.endswith("watchdog") and state[target]["Result"] == "watchdog":
                evidence = True
            if case in ("media", "ipc", "watchdog") and not ipc_loss:
                ipc_loss = disconnected(start)
                if case != "watchdog":
                    evidence = ipc_loss
            if case == "watchdog" and not ipc_loss:
                continue
            if not recovered(case, before, state, evidence):
                baseline = None
                continue
            if baseline is None or changed(baseline, state):
                baseline = state
                elapsed = monotonic() - start
                continue
            if all(
                baseline[n]["WatchdogTimestampMonotonic"] != state[n]["WatchdogTimestampMonotonic"]
                for n in UNITS
            ):
                sample(previous, case + "_recovered")
                sleep(3)
                confirmed = units()
                if changed(state, confirmed) or not recovered(case, before, confirmed, evidence):
                    raise RuntimeError(f"{case} nach Wiederanlauf instabil")
                emit(
                    case=case,
                    result="OK",
                    recovery_s=round(elapsed, 3),
                    replaced=sorted(changed(before, state)),
                )
                return
        raise RuntimeError(f"{case} ohne bestätigte Erholung innerhalb von 100 s")
    finally:
        if fd is not None:
            resume(fd)
            os.close(fd)
        sample(previous, case + "_after")


def metrics(values):
    data = [v for v in values if v is not None]
    if not data:
        return None
    return dict(
        minimum=min(data),
        maximum=max(data),
        mean=round(sum(data) / len(data), 2),
        delta=data[-1] - data[0],
        samples=len(data),
    )


def summary(history, names=UNITS):
    result = {}
    for unit in names:
        result[unit] = {
            field: metrics([sample[unit][field] for sample in history])
            for field in ("pss_kib", "cpu_pct")
        }
    for field in ("MemAvailable", "CmaFree", "temperature_c"):
        result[field] = metrics([sample["host"][field] for sample in history])
    return result


def check_interval(first, previous, current):
    if changed(first, current):
        raise RuntimeError("Dienstinstanz gewechselt")
    if any(not healthy(row) for row in current.values()):
        raise RuntimeError("Überwachung oder Dienst gestört")
    count = interruptions(current[CORE])
    if count is None or count != interruptions(first[CORE]):
        raise RuntimeError("Unterbrechungszähler verändert oder fehlt")
    for name in UNITS:
        if current[name]["NRestarts"] != first[name]["NRestarts"]:
            raise RuntimeError(f"{name} neu gestartet")
        if previous is not None:
            key = "WatchdogTimestampMonotonic"
            if previous[name][key] == current[name][key]:
                raise RuntimeError(f"{name} ohne Watchdog-Fortschritt")


def soak(seconds):
    history = []
    data = {}
    previous = None
    started = monotonic()
    emit(result="START", duration_s=seconds)
    for offset in range(0, seconds + 1, 30):
        sleep(max(0, started + offset - monotonic()))
        current = sample(data, "soak", history)
        if previous is None:
            first = current
        if monotonic() - started - offset >= 30:
            raise RuntimeError("Messintervall überschritten")
        check_interval(first, previous, current)
        host = history[-1]["host"]
        if host["undervoltage"] or host["throttled"]:
            raise RuntimeError("Unterspannung oder Drosselung aktiv")
        previous = current
    missing = set()
    for i, row in enumerate(history):
        for unit in UNITS:
            if row[unit]["pss_kib"] is None:
                missing.add(unit + ".pss_kib")
            if i and row[unit]["cpu_pct"] is None:
                missing.add(unit + ".cpu_pct")
        for field in ("MemAvailable", "CmaFree", "temperature_c", "throttle_mask"):
            if row["host"][field] is None:
                missing.add(field)
    emit(
        result="OK" if not missing else "INCOMPLETE",
        missing=sorted(missing),
        samples=len(history),
        duration_s=round(monotonic() - started, 2),
        summary=summary(history),
    )
    if missing:
        raise SystemExit(2)


def terminate(signum, frame):
    raise SystemExit(128 + signum)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("sample", "monitor", "faults", "soak30", "soak120"))
    args = parser.parse_args()
    if args.action in ("soak30", "soak120"):
        soak(1800 if args.action == "soak30" else 7200)
    elif args.action == "faults":
        signal.signal(signal.SIGTERM, terminate)
        signal.signal(signal.SIGHUP, terminate)
        for case in ("core", "ipc", "media", "watchdog", "core_watchdog"):
            emit(case=case, result="START")
            exercise(case)
        emit(result="OK", tests=5)
    else:
        previous = {}
        while True:
            sample(previous, args.action)
            if args.action == "sample":
                break
            sleep(30)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.SubprocessError, KeyError, ValueError) as exc:
        emit(result="FAILED", error=str(exc))
        sys.exit(1)
