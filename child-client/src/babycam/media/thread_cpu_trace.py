"""Optionale Linux-Labordiagnose: Thread-CPU-Zeit und beobachtete CPU-Kerne.

Der Sampler läuft in einem separaten Prozess und verändert weder Scheduling
noch Affinitäten. last_cpu ist eine Stichprobe, keine CPU-Zeit pro Kern.
"""

import argparse
import json
import logging
import os
import signal
import subprocess
import sys
import threading
from contextlib import contextmanager
from pathlib import Path
from time import monotonic_ns, process_time_ns

LOG = logging.getLogger(__name__)
DEFAULT_INTERVAL_MS = 100
MAX_SAMPLES = 6000
MAX_TASKS = 256
BATCH_SIZE = 10
THREAD_COLUMNS = (
    "tid",
    "start_ticks",
    "comm",
    "last_cpu",
    "state",
    "cpu_source",
    "cpu_ns",
    "cpu_delta_ns",
    "runqueue_ns",
    "runqueue_delta_ns",
)
CORE_COLUMNS = ("cpu", "busy_ticks", "idle_ticks", "iowait_ticks", "busy_percent")


def parse_task_stat(raw, clock_ticks, schedstat=None, *, wait_enabled=False):
    # comm kann Leerzeichen und Klammern enthalten; Felder nach der letzten Klammer.
    opening, closing = raw.index("("), raw.rindex(")")
    tid = int(raw[:opening].strip())
    comm = raw[opening + 1 : closing]
    fields = raw[closing + 1 :].split()
    cpu_ns = (int(fields[11]) + int(fields[12])) * 1_000_000_000 // clock_ticks
    source = "stat_ticks"
    wait_ns = None
    if schedstat is not None:
        try:
            runtime, wait, _ = map(int, schedstat.split()[:3])
            if runtime >= 0:
                cpu_ns, source = runtime, "schedstat"
                if wait_enabled and wait >= 0:
                    wait_ns = wait
        except ValueError:
            pass
    return (tid, int(fields[19]), comm, int(fields[36]), fields[0], source, cpu_ns, wait_ns)


def read_proc(path):
    # Kurze procfs-Einträge ohne TextIO-Wrapper und zusätzliche Metadatenabfragen.
    fd = os.open(path, os.O_RDONLY)
    try:
        return os.read(fd, 4096).decode(errors="replace")
    finally:
        os.close(fd)


def read_task(path, clock_ticks, wait_enabled):
    base = os.fspath(path)
    raw = read_proc(base + "/stat")
    try:
        schedstat = read_proc(base + "/schedstat")
    except OSError:
        schedstat = None
    return parse_task_stat(raw, clock_ticks, schedstat, wait_enabled=wait_enabled)


def read_cores(raw):
    result = {}
    for line in raw.splitlines():
        fields = line.split()
        if not fields or not fields[0].startswith("cpu") or not fields[0][3:].isdigit():
            continue
        ticks = list(map(int, fields[1:9]))
        if len(ticks) < 8:
            continue
        # guest/guest_nice sind bereits in user/nice enthalten.
        result[int(fields[0][3:])] = (sum(ticks[:3]) + sum(ticks[5:8]), ticks[3], ticks[4])
    return result


def nonnegative_delta(current, previous):
    if current is None or previous is None or current < previous:
        return None
    return current - previous


def thread_rows(current, previous):
    rows = []
    for key, task in sorted(current.items()):
        old = previous.get(key)
        cpu_delta = None
        wait_delta = None
        if old is not None and task[5] == old[5]:
            cpu_delta = nonnegative_delta(task[6], old[6])
            wait_delta = nonnegative_delta(task[7], old[7])
        rows.append([*task[:7], cpu_delta, task[7], wait_delta])
    return rows


def core_rows(current, previous):
    rows = []
    for cpu, counters in sorted(current.items()):
        old = previous.get(cpu)
        delta = (
            [nonnegative_delta(a, b) for a, b in zip(counters, old, strict=True)]
            if old is not None
            else [None, None, None]
        )
        total = sum(delta) if None not in delta else 0
        percent = round(100 * delta[0] / total, 1) if total else None
        rows.append([cpu, *delta, percent])
    return rows


def emit(kind, payload):
    print("v5_thread_cpu_" + kind + " " + json.dumps(payload, separators=(",", ":")), flush=True)


def sample_process(pid, *, proc=Path("/proc"), interval_ms=DEFAULT_INTERVAL_MS):
    interval_ns = interval_ms * 1_000_000
    task_root = str(proc / str(pid) / "task") + "/"
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    clock_ticks = os.sysconf("SC_CLK_TCK")
    try:
        wait_enabled = (proc / "sys/kernel/sched_schedstats").read_text().strip() == "1"
    except OSError:
        wait_enabled = None
    emit(
        "start",
        {
            "version": 1,
            "pid": pid,
            "sampler_pid": os.getpid(),
            "interval_ns": interval_ns,
            "clock_ticks": clock_ticks,
            "schedstats_enabled": wait_enabled,
            "max_samples": MAX_SAMPLES,
            "max_tasks": MAX_TASKS,
            "thread_columns": THREAD_COLUMNS,
            "core_columns": CORE_COLUMNS,
            "core_busy_includes_steal": True,
        },
    )
    previous_tasks, previous_cores = {}, {}
    previous_time = None
    batch = []
    count = 0
    reason = "stop"
    deadline = monotonic_ns()
    try:
        while not stop.is_set() and count < MAX_SAMPLES:
            # Der Sampler ist ein direktes Kind des Medienprozesses.
            if os.getppid() != pid:
                reason = "parent_gone"
                break
            started = monotonic_ns()
            paths = sorted(os.listdir(task_root), key=int)
            tasks = {}
            missing = 0
            for path in paths[:MAX_TASKS]:
                try:
                    task = read_task(task_root + path, clock_ticks, wait_enabled is True)
                    tasks[task[:2]] = task
                except (OSError, ValueError, IndexError):
                    # Threads können während des Lesens enden.
                    missing += 1
            cores = read_cores((proc / "stat").read_text())
            sampler_cpu = int(read_proc("/proc/thread-self/stat").rsplit(")", 1)[1].split()[36])
            batch.append(
                {
                    "monotonic_ns": started,
                    "interval_ns": None if previous_time is None else started - previous_time,
                    "sampler_last_cpu": sampler_cpu,
                    "sampler_cpu_ns": process_time_ns(),
                    "threads": thread_rows(tasks, previous_tasks),
                    "cores": core_rows(cores, previous_cores),
                    "missing_tasks": missing,
                    "omitted_tasks": max(0, len(paths) - MAX_TASKS),
                    "collection_ns": monotonic_ns() - started,
                }
            )
            count += 1
            previous_tasks, previous_cores, previous_time = tasks, cores, started
            if len(batch) >= BATCH_SIZE:
                emit("samples", batch)
                batch = []
            deadline += interval_ns
            now = monotonic_ns()
            # Keine Nachhol-Bursts, falls die Messung selbst länger dauert.
            if deadline <= now:
                deadline = now + interval_ns
            stop.wait(max(0, deadline - now) / 1_000_000_000)
        if count >= MAX_SAMPLES:
            reason = "sample_limit"
    except (OSError, ValueError, IndexError):
        reason = "proc_read_error"
    finally:
        if batch:
            emit("samples", batch)
        emit(
            "end",
            {
                "samples": count,
                "reason": reason,
                "sampler_cpu_ns": process_time_ns(),
            },
        )
    return 0 if reason == "stop" else 1


@contextmanager
def thread_cpu_monitor(enabled, interval_ms=DEFAULT_INTERVAL_MS):
    """Diagnosefehler ändern das Ergebnis des eigentlichen Medientests nicht."""
    process = None
    if enabled:
        try:
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "babycam.media.thread_cpu_trace",
                    str(os.getpid()),
                    str(interval_ms),
                ]
            )
        except OSError:
            LOG.warning("v5_thread_cpu_unavailable reason=start_failed")
    try:
        yield
    finally:
        if process is not None:
            try:
                if process.poll() is None:
                    process.terminate()
                try:
                    code = process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    code = process.wait(timeout=2)
                if code != 0:
                    LOG.warning("v5_thread_cpu_unavailable reason=sampler_exit code=%s", code)
            except (OSError, subprocess.TimeoutExpired):
                LOG.warning("v5_thread_cpu_unavailable reason=cleanup_failed")


class PythonThreadNames:
    """Python-Namen zusätzlich zu den vom Kernel gekürzten Thread-Namen."""

    def __init__(self, enabled):
        self.enabled = enabled
        self.previous = None

    def observe(self):
        if not self.enabled:
            return
        names = sorted(
            (thread.native_id, thread.name)
            for thread in threading.enumerate()
            if thread.native_id is not None
        )
        if names != self.previous:
            self.previous = names
            LOG.info(
                "v5_thread_cpu_names %s",
                json.dumps(
                    {
                        "monotonic_ns": monotonic_ns(),
                        "threads": names,
                    }
                ),
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid", type=int)
    parser.add_argument("interval_ms", type=int, nargs="?", default=DEFAULT_INTERVAL_MS)
    args = parser.parse_args()
    if not 40 <= args.interval_ms <= 1000:
        parser.error("Messintervall außerhalb 40 bis 1000 ms")
    if args.pid <= 0 or args.pid != os.getppid():
        parser.error("Sampler muss direktes Kind des Medienprozesses sein")
    return sample_process(args.pid, interval_ms=args.interval_ms)


if __name__ == "__main__":
    raise SystemExit(main())
