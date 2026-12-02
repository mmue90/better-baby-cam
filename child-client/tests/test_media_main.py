from babycam.media.main import main


def test_check_config_does_not_open_hardware(tmp_path):
    config = tmp_path / "config.yaml"
    config.write_text("config_version: 1\n", encoding="utf-8")
    assert main(["--check-config", "--config", str(config)]) == 0
    config.write_text("config_version: 2\n", encoding="utf-8")
    assert main(["--check-config", "--config", str(config)]) == 2
