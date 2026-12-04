"""Die IPC-Labormodi müssen ausdrücklich gewählt werden."""

from babycam.core.main import main as core_main
from babycam.media.main import main as media_main


def test_media_ipc_cli(tmp_path, monkeypatch):
    config = tmp_path / "config.yaml"
    config.write_text("config_version: 1\n", encoding="utf-8")
    calls = []

    def fake_run(config, stop, duration, *, ipc_socket):
        calls.append((duration, ipc_socket))
        return 0

    monkeypatch.setattr("babycam.media.main.run_monitor", fake_run)
    assert (
        media_main(
            [
                "--lab-ipc",
                "--config",
                str(config),
                "--ipc-socket",
                "/tmp/test.sock",
                "--duration",
                "10",
            ]
        )
        == 0
    )
    assert calls == [(10, "/tmp/test.sock")]


def test_core_ipc_cli(tmp_path, monkeypatch):
    config = tmp_path / "config.yaml"
    config.write_text("config_version: 1\n", encoding="utf-8")
    calls = []

    async def fake_run(config, path, stop, duration):
        calls.append((path, duration, config.hold_seconds))
        return 0

    monkeypatch.setattr("babycam.core.main.run_core", fake_run)
    assert (
        core_main(
            [
                "--lab-ipc",
                "--config",
                str(config),
                "--ipc-socket",
                "/tmp/test.sock",
                "--duration",
                "10",
            ]
        )
        == 0
    )
    assert calls == [("/tmp/test.sock", 10, 30)]
