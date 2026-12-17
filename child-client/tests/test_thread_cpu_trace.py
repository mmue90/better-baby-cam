"""Thread- und Kernmessung ohne Medienhardware."""

from types import SimpleNamespace

from babycam.media import thread_cpu_trace as trace


def task_stat(tid=42, start=900, cpu=2, user=3, system=2):
    fields = ["0"] * 50
    fields[0] = "S"
    fields[11] = str(user)
    fields[12] = str(system)
    fields[19] = str(start)
    fields[36] = str(cpu)
    return f"{tid} (gst) worker (v)) " + " ".join(fields)


def test_stat_parsing_and_last_cpu():
    task = trace.parse_task_stat(task_stat(), 100)
    assert task == (42, 900, "gst) worker (v)", 2, "S", "stat_ticks", 50_000_000, None)


def test_schedstat_runtime_and_wait_availability():
    raw = task_stat()
    assert trace.parse_task_stat(raw, 100, "12345 678 4", wait_enabled=True)[5:] == (
        "schedstat",
        12345,
        678,
    )
    assert trace.parse_task_stat(raw, 100, "12345 0 4")[5:] == ("schedstat", 12345, None)
    assert trace.parse_task_stat(raw, 100, "invalid")[5:] == (
        "stat_ticks",
        50_000_000,
        None,
    )


def test_deltas_and_tid_reuse():
    old = trace.parse_task_stat(task_stat(cpu=1), 100, "1000 100 2", wait_enabled=True)
    new = trace.parse_task_stat(task_stat(cpu=3), 100, "2500 400 3", wait_enabled=True)
    assert trace.thread_rows({new[:2]: new}, {old[:2]: old}) == [
        [42, 900, "gst) worker (v)", 3, "S", "schedstat", 2500, 1500, 400, 300],
    ]
    reused = trace.parse_task_stat(task_stat(start=901), 100)
    assert trace.thread_rows({reused[:2]: reused}, {old[:2]: old})[0][7:] == [
        None,
        None,
        None,
    ]
    assert trace.thread_rows({old[:2]: old}, {new[:2]: new})[0][7:] == [
        None,
        100,
        None,
    ]


def test_source_change_has_no_delta():
    old = trace.parse_task_stat(task_stat(), 100)
    new = trace.parse_task_stat(task_stat(), 100, "123456789 0 1")
    assert trace.thread_rows({new[:2]: new}, {old[:2]: old})[0][7] is None


def test_per_core_busy_without_guest_double_counting():
    before = trace.read_cores("cpu 0 0 0 0 0 0 0 0\ncpu0 10 2 3 80 4 1 0 0 7 1\n")
    after = trace.read_cores("cpu0 12 2 4 81 4 1 0 0 9 1\ncpu1 1 0 0 9 0 0 0 0\n")
    assert trace.core_rows(after, before) == [
        [0, 3, 1, 0, 75.0],
        [1, None, None, None, None],
    ]
    assert trace.core_rows(before, before) == [[0, 0, 0, 0, None]]


def test_optional_schedstat_file(tmp_path):
    (tmp_path / "stat").write_text(task_stat())
    assert trace.read_task(tmp_path, 100, True)[5:] == ("stat_ticks", 50_000_000, None)
    (tmp_path / "schedstat").write_text("111 22 3")
    assert trace.read_task(tmp_path, 100, True)[5:] == ("schedstat", 111, 22)


def test_disabled_monitor_does_not_spawn(monkeypatch):
    def unexpected(*_args, **_kwargs):
        raise AssertionError("Diagnose ist deaktiviert")

    monkeypatch.setattr(trace.subprocess, "Popen", unexpected)
    with trace.thread_cpu_monitor(False):
        trace.PythonThreadNames(False).observe()


def test_monitor_cleanup(monkeypatch):
    calls = []
    process = SimpleNamespace(
        poll=lambda: None,
        terminate=lambda: calls.append("terminate"),
        wait=lambda timeout: calls.append(timeout) or 0,
    )
    monkeypatch.setattr(trace.subprocess, "Popen", lambda args: process)
    with trace.thread_cpu_monitor(True):
        calls.append("runtime")
    assert calls == ["runtime", "terminate", 2]


def test_interval_forwarded(monkeypatch):
    commands = []
    process = SimpleNamespace(poll=lambda: 0, wait=lambda timeout: 0)
    monkeypatch.setattr(trace.subprocess, "Popen", lambda args: commands.append(args) or process)
    with trace.thread_cpu_monitor(True):
        pass
    with trace.thread_cpu_monitor(True, 250):
        pass
    assert [cmd[-1] for cmd in commands] == ["100", "250"]
