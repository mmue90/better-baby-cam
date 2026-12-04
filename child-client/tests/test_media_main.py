import pytest

from babycam.media.main import main


def test_check_config_does_not_open_hardware(tmp_path):
    config = tmp_path / "config.yaml"
    config.write_text("config_version: 1\n", encoding="utf-8")
    assert main(["--check-config", "--config", str(config)]) == 0
    config.write_text("config_version: 2\n", encoding="utf-8")
    assert main(["--check-config", "--config", str(config)]) == 2


def test_lab_events_explicit_mode(tmp_path, monkeypatch):
    config = tmp_path / "config.yaml"
    config.write_text("config_version: 1\n", encoding="utf-8")
    calls = []

    def fake_run(config, stop, duration, *, event_encoding):
        calls.append((config.hold_seconds, duration, event_encoding))
        return 0

    monkeypatch.setattr("babycam.media.main.run_monitor", fake_run)
    assert main(["--lab-events", "--duration", "10", "--config", str(config)]) == 0
    assert main(["--lab-monitor", "--duration", "10", "--config", str(config)]) == 0
    assert main([]) == 1
    assert calls == [(30, 10, True), (30, 10, False)]
    with pytest.raises(SystemExit) as exc:
        main(["--lab-events", "--lab-monitor"])
    assert exc.value.code == 2
