"""Optionale numerische Labor-Telemetrie; keine Medieninhalte oder IPC-Erweiterung."""

import json
import logging
from pathlib import Path
from threading import Event, Thread
from time import monotonic, process_time

LOG = logging.getLogger(__name__)
DEFAULT_START_ORDER = "dynamic"


def emit(kind, **values):
    LOG.info(
        "diagnostics %s", json.dumps({"kind": kind, **values}, allow_nan=False, sort_keys=True)
    )


def path_metrics(path, stage):
    if path.health is None:
        return
    try:
        emit(
            "path",
            path=path.name,
            generation=path.generation,
            phase=path.phase,
            stage=stage,
            retry_count=path.retry_count,
            cleanup_safe=path.worker.cleanup_safe.is_set(),
            worker_finished=path.worker.finished,
            **path.health.diagnostics(),
        )
    except Exception:
        # Diagnose darf keinen Medienpfad neu starten oder freigeben.
        LOG.exception("Diagnosewerte nicht verfügbar: %s", path.name)


def cpu_totals(line):
    fields = line.split()
    if fields[0] != "cpu" or len(fields) < 9:
        raise ValueError("Ungültige CPU-Zeile")
    # guest/guest_nice sind bereits in user/nice enthalten.
    values = [int(value) for value in fields[1:9]]
    if any(value < 0 for value in values):
        raise ValueError("Ungültige CPU-Zähler")
    return sum(values), values[3] + values[4]


def cpu_percent(previous, current):
    if previous is None or current is None:
        return None
    total, idle = (b - a for a, b in zip(previous, current, strict=True))
    if not 0 <= idle <= total or total <= 0:
        return None
    return round(100 * (total - idle) / total, 2)


def read_kib(path, wanted):
    result = {}
    try:
        for line in path.read_text().splitlines():
            key, _, value = line.partition(":")
            if key in wanted:
                fields = value.split()
                if len(fields) == 2 and fields[1] == "kB":
                    result[key] = int(fields[0])
    except (OSError, ValueError):
        return {}
    return result


class ResourceSampler:
    """Ein eigener Thread; keine Dateizugriffe im IPC- oder Medien-Steuerpfad."""

    def __init__(self, *, interval=1.0, proc=Path("/proc"), thermal=Path("/sys/class/thermal")):
        self.interval = interval
        self.proc = proc
        self.thermal = thermal
        self.stop = Event()
        self.thread = Thread(target=self._run, name="babycam-diagnostics", daemon=True)
        self.previous_cpu = None
        self.previous_time = None
        self.previous_process = None
        self.started = monotonic()

    def sample(self):
        now, used = monotonic(), process_time()
        try:
            cpu = cpu_totals((self.proc / "stat").read_text().splitlines()[0])
        except (OSError, ValueError, IndexError):
            cpu = None
        memory = read_kib(self.proc / "meminfo", {"MemAvailable", "SwapTotal", "SwapFree"})
        rss = read_kib(self.proc / "self/status", {"VmRSS"}).get("VmRSS")
        try:
            temperature = int((self.thermal / "thermal_zone0/temp").read_text()) / 1000
        except (OSError, ValueError):
            temperature = None
        process_cpu = None
        if self.previous_time is not None and now > self.previous_time:
            process_cpu = round(
                100 * (used - self.previous_process) / (now - self.previous_time), 2
            )
        swap = None
        if "SwapTotal" in memory and "SwapFree" in memory:
            swap = memory["SwapTotal"] - memory["SwapFree"]
        result = {
            "elapsed_s": round(now - self.started, 3),
            "system_cpu_pct": cpu_percent(self.previous_cpu, cpu),
            "media_cpu_one_core_pct": process_cpu,
            "media_rss_kib": rss,
            "mem_available_kib": memory.get("MemAvailable"),
            "swap_used_kib": swap,
            "thermal_zone0_c": temperature,
        }
        self.previous_cpu, self.previous_time, self.previous_process = cpu, now, used
        return result

    def _run(self):
        while not self.stop.is_set():
            try:
                emit("resources", **self.sample())
            except Exception:
                LOG.exception("Ressourcendiagnose nicht verfügbar")
            # Feinere Abtastung der ersten zehn Sekunden, danach geringe Dauerlast.
            interval = self.interval
            if monotonic() - self.started < 10:
                interval = min(interval, 0.25)
            self.stop.wait(interval)

    def start(self):
        self.thread.start()

    def close(self):
        self.stop.set()
        if self.thread.ident is not None:
            self.thread.join(timeout=2)
            if self.thread.is_alive():
                LOG.warning("Ressourcendiagnose nicht rechtzeitig beendet")


def start_paths(
    audio,
    video,
    stop,
    order,
    *,
    timeout=4.0,
    deadline=None,
    clock=monotonic,
    before_video_poll=None,
):
    """Initiale Startkoordination; Recovery bleibt anschließend unabhängig."""
    if order == "dynamic":
        if stop.is_set():
            return False
        started = clock()
        video.start()
        limit = started + timeout
        while not stop.is_set():
            now = clock()
            if deadline is not None and now >= deadline:
                return False
            if before_video_poll is not None:
                before_video_poll(now)
            snapshot = video.poll().snapshot
            now = clock()
            if snapshot.state == "FAILED":
                reason = "video_failed"
            elif (
                snapshot.state == "MONITORING"
                and snapshot.initialized
                and snapshot.samples > 0
                and snapshot.camera_age is not None
                and snapshot.analysis_age is not None
            ):
                reason = "motion_healthy"
            elif now >= limit:
                reason = "timeout"
            else:
                wait_until = limit if deadline is None else min(limit, deadline)
                stop.wait(max(0.0, min(0.05, wait_until - now)))
                continue
            if stop.is_set() or (deadline is not None and clock() >= deadline):
                return False
            emit(
                "startup",
                audio_start_reason=reason,
                video_wait_ms=round((now - started) * 1000, 3),
                video_state=snapshot.state,
                video_reason=snapshot.reason,
                audio_start_timeout_s=timeout,
            )
            if reason != "motion_healthy":
                LOG.warning("Audiostart ohne gesunde Bewegungsanalyse: %s", reason)
            audio.start()
            return not stop.is_set()
        return False
    if order == "parallel":
        audio.start()
        video.start()
    elif order in ("audio-first", "video-first"):
        first, second = (audio, video) if order == "audio-first" else (video, audio)
        first.start()
        if stop.wait(4):
            return False
        second.start()
    else:
        raise ValueError("Ungültige Labor-Startreihenfolge")
    return not stop.is_set()
