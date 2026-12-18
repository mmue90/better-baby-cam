"""I2.3 ohne Eingriffe in die Dienste des Testrechners."""

import runpy
import signal
from pathlib import Path
from types import SimpleNamespace

import pytest

diag = SimpleNamespace(**runpy.run_path(str(Path(__file__).parents[1] / "scripts/i23.py")))


def test_proc_accounting(tmp_path):
    group = tmp_path / diag.MEDIA
    group.mkdir()
    (group / "cgroup.procs").write_text("12\n14\n")
    unit = {"MainPID": "12", "ControlGroup": "/" + diag.MEDIA, "Id": diag.MEDIA}
    for pid in ("12", "14"):
        root = tmp_path / pid
        root.mkdir()
        (root / "comm").write_text("arecord" if pid == "14" else "python")
        (root / "status").write_text("VmRSS:\t34 kB\nVmHWM: 42 kB\n")
        (root / "smaps_rollup").write_text("Pss: 25 kB\n")
    rows, total = diag.processes(unit, tmp_path, tmp_path)
    assert total == 50
    assert rows[1]["name"] == "arecord"
    assert rows[0]["VmHWM"] == 42
    assert rows[1]["VmSwap"] is None
    (tmp_path / "14/smaps_rollup").unlink()
    assert diag.processes(unit, tmp_path, tmp_path)[1] is None
    (group / "cgroup.procs").unlink()
    assert diag.processes(unit, tmp_path, tmp_path)[1] is None


def test_cpu_boundaries():
    old = dict(invocation="a", time_s=1, cpu_ns=100)
    new = dict(invocation="a", time_s=3, cpu_ns=1000000100)
    assert diag.cpu(old, new) == 50
    assert diag.cpu(old, old) is None
    assert diag.cpu(old, dict(new, invocation="b")) is None
    assert diag.cpu(old, dict(new, cpu_ns=None)) is None


def state(tick, replaced=(), losses=0):
    result = {}
    for i, unit in enumerate(diag.UNITS):
        role = ("media", "core")[i]
        result[unit] = dict(
            MainPID=str(100 + i + 10 * (unit in replaced)),
            ActiveState="active",
            Result="success",
            StatusText=diag.HEALTHY + (f" interruptions={losses}" if i else ""),
            InvocationID="new" if unit in replaced else "old",
            WatchdogTimestampMonotonic=str(tick),
            NRestarts=str(int(unit in replaced)),
            WatchdogUSec="10s",
            ExecStart=f"python -I -m babycam.local_service {role}",
        )
    return result


def test_evidence():
    before, after = state(1), state(2, [diag.MEDIA], 1)
    assert not diag.recovered("watchdog", before, after, False)
    assert not diag.recovered("ipc", before, after, True)
    assert not diag.recovered("ipc", before, before, True)
    assert not diag.recovered("media", before, after, False)
    assert not diag.recovered("core", before, after, True)
    assert diag.recovered("watchdog", before, after, True)
    after[diag.MEDIA]["NRestarts"] = "0"
    assert not diag.recovered("watchdog", before, after, True)


@pytest.mark.parametrize("case", ["core", "media", "ipc", "watchdog", "core_watchdog"])
def test_fault_sequence(monkeypatch, case):
    env = diag.exercise.__globals__
    now = 0
    signals = []
    results = []

    def advance(seconds):
        nonlocal now
        now += seconds

    def snapshot():
        if now == 0:
            return state(1)
        target = diag.target_for(case)
        if case.endswith("watchdog") and now < 2:
            rows = state(1)
            rows[target]["Result"] = "watchdog"
            return rows
        losses = int(case in ("ipc", "media", "watchdog"))
        return state(now + 2, [] if case == "ipc" else [target], losses)

    monkeypatch.setitem(env, "os", SimpleNamespace(pidfd_open=int, close=lambda fd: None))
    fake = SimpleNamespace(
        SIGSTOP=signal.SIGSTOP,
        SIGCONT=signal.SIGCONT,
        pidfd_send_signal=lambda fd, sig: signals.append(sig),
    )
    monkeypatch.setitem(env, "signal", fake)
    monkeypatch.setitem(env, "monotonic", lambda: now)
    monkeypatch.setitem(env, "sleep", advance)
    monkeypatch.setitem(env, "sample", lambda *args: snapshot())
    monkeypatch.setitem(env, "units", snapshot)
    monkeypatch.setitem(env, "command", lambda *args: None)
    monkeypatch.setitem(env, "disconnected", lambda start: True)
    monkeypatch.setitem(env, "emit", lambda **row: results.append(row))
    diag.exercise(case)
    assert results[-1]["result"] == "OK"
    if case in ("ipc", "watchdog", "core_watchdog"):
        assert signals[0] == signal.SIGSTOP and signals[-1] == signal.SIGCONT
        monkeypatch.setitem(env, "units", lambda: state(1))
        monkeypatch.setitem(env, "sample", lambda *args: state(1))
        with pytest.raises(RuntimeError, match="Erholung"):
            diag.exercise(case)
        assert signals[-1] == signal.SIGCONT


def test_cascading_restart_rejected():
    old, both = state(1), state(2, diag.UNITS, 1)
    for case in ("media", "watchdog", "core_watchdog"):
        assert not diag.recovered(case, old, both, True)
    assert not diag.recovered("media", old, state(2, [diag.MEDIA]), True)


def test_interval_rejects_transient_outage_and_stall():
    first = state(1)
    diag.check_interval(first, first, state(2))
    with pytest.raises(RuntimeError, match="Unterbrechungszähler"):
        diag.check_interval(first, first, state(2, losses=1))
    with pytest.raises(RuntimeError, match="Watchdog"):
        diag.check_interval(first, first, first)
    with pytest.raises(RuntimeError, match="Dienstinstanz"):
        diag.check_interval(first, first, state(2, [diag.CORE]))


@pytest.mark.parametrize("duration", [1800, 7200])
def test_soak(monkeypatch, duration):
    env = diag.soak.__globals__
    now = 0
    logs = []

    def advance(seconds):
        nonlocal now
        now += seconds

    def snapshot(previous, label, history):
        entry = dict(MemAvailable=1000, CmaFree=100, temperature_c=45, throttle_mask=0)
        entry.update(throttled=False, undervoltage=False)
        row = dict(host=entry)
        for unit in diag.UNITS:
            row[unit] = dict(pss_kib=100 + now, cpu_pct=5 if now else None)
        history.append(row)
        return state(now + 1)

    monkeypatch.setitem(env, "monotonic", lambda: now)
    monkeypatch.setitem(env, "sleep", advance)
    monkeypatch.setitem(env, "sample", snapshot)
    monkeypatch.setitem(env, "emit", lambda **row: logs.append(row))
    diag.soak(duration)
    assert logs[-1]["result"] == "OK"
    assert logs[-1]["samples"] == duration // 30 + 1
    assert logs[-1]["summary"][diag.MEDIA]["pss_kib"]["delta"] == duration
    assert logs[-1]["summary"][diag.CORE]["cpu_pct"]["samples"] == duration // 30
