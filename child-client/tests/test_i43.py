"""I4.3 ohne Eingriffe in die echten Dienste des Testrechners."""

import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest

testbed = SimpleNamespace(**runpy.run_path(str(Path(__file__).parents[1] / "scripts/i43.py")))


def pulses(state="MONITORING"):
    return [(i * 2, "ack", i, i, 50, state) for i in range(1, 6)]


def test_progress():
    check = testbed.assess
    assert check("A", 0, 11, pulses())
    assert not check("B", 0, 11, pulses()[1:])
    assert not check("B", 0, 11, [(1, "closed"), *pulses()])
    assert not check("A", 0, 11, [(t, k, seq, 1, age, s) for t, k, seq, _, age, s in pulses()])
    assert check("C", 0, 20, [(9, "closed")])
    assert not check("C", 0, 20, [])
    assert not check("D", 0, 11, pulses())
    assert check("D", 0, 11, [(1, "open"), *pulses()])
    assert check("E", 0, 11, pulses("IPC_LOST"))
    assert not check("E", 0, 11, pulses())
    for phase, state in (("E", "IPC_LOST"), ("F", "MONITORING")):
        mixed = pulses(state)
        mixed[1] = pulses("CORE_UNAVAILABLE")[1]
        assert not check(phase, 0, 11, mixed)
    assert check("F", 0, 11, pulses())
    assert not check("G1", 0, 11, pulses())
    assert check("G2", 0, 11, [(0, "ready"), (1, "open"), *pulses()])
    assert check("H1", 0, 11, pulses("CORE_UNAVAILABLE"))
    assert check("H2", 0, 11, pulses())


@pytest.mark.parametrize(
    "short,abort",
    [(False, case) for case in (None, "E", "G1", "H1")]
    + [(True, case) for case in (None, "E", "H1")],
)
def test_sequence(monkeypatch, tmp_path, abort, short):
    phases = []
    env = testbed.run.__globals__
    marker = tmp_path / "trace"
    now = [0]
    calls = []
    state = {name: dict(ActiveState="active", InvocationID=name) for name in testbed.NAMES}

    def switch(action, unit):
        calls.append((action, unit))
        state[unit]["ActiveState"] = "active" if action == "start" else "inactive"
        if action == "start":
            state[unit]["InvocationID"] += "-new"

    def sample(previous, phase, history, names):
        if phase not in phases:
            phases.append(phase)
        if phase == abort:
            raise KeyboardInterrupt
        return state

    fake = SimpleNamespace(
        UNITS=testbed.diag.UNITS,
        units=lambda names: state,
        healthy=lambda row: True,
        sample=sample,
        summary=lambda *args: {},
        emit=lambda **kwargs: None,
    )
    monkeypatch.setitem(env, "diag", fake)
    monkeypatch.setitem(env, "MARKER", marker)
    monkeypatch.setitem(env, "switch", switch)
    monkeypatch.setitem(env, "monotonic", lambda: now[0])
    monkeypatch.setitem(env, "sleep", lambda delay: now.__setitem__(0, now[0] + delay))
    monkeypatch.setitem(env, "events", lambda *args: [])
    monkeypatch.setitem(env, "assess", lambda *args: True)
    signals = SimpleNamespace(SIGINT=2, SIGTERM=15, SIGHUP=1, SIG_IGN=1, signal=lambda *args: None)
    monkeypatch.setitem(env, "signal", signals)
    if abort:
        with pytest.raises(KeyboardInterrupt):
            testbed.run(short=short)
    else:
        assert testbed.run(short=short) == 0
        targets = [testbed.diag.MEDIA, testbed.diag.CORE]
        if short:
            assert phases == ["Start", "E", "F", "H1", "H2"]
        else:
            targets.insert(1, testbed.CONTROL)
        assert calls == [(action, name) for name in targets for action in ("stop", "start")]
    assert not marker.exists()
    assert all(row["ActiveState"] == "active" for row in state.values())
