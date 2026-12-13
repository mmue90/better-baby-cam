"""D10b.4a: Primärfehler und Bereinigungsfehler getrennt erhalten."""

import json

import pytest

from babycam.media import d10b_handoff_probe, d10b_rtp_local, d10b_timing
from babycam.media.d10b_clock import TimingError


def test_consumer_error_survives_cleanup_failure(monkeypatch, capsys):
    class Decoder:
        def __init__(self, gst, kind, video_decoder):
            self.kind = kind

        def start(self):
            pass

        def check(self):
            raise TimingError("local_rtp_injected")

        def close(self):
            raise TimingError("local_cleanup_injected")

        def report(self):
            return {"submitted": 0, "cleanup_confirmed": False}

    monkeypatch.setattr(d10b_rtp_local, "prepare_gst", lambda decoder: object())
    monkeypatch.setattr(d10b_rtp_local, "LocalRtpDecoder", Decoder)
    probe = d10b_handoff_probe.HandoffProbe(10, local_rtp=True)
    try:
        # Der erste check kann vor oder nach Rückkehr aus start() fehlschlagen.
        try:
            probe.start()
        except TimingError as exc:
            assert str(exc) == "handoff_consumer_start_failed"
    finally:
        probe.close(success=False)
    report = probe.diagnostics()
    for kind in ("video", "audio"):
        assert report["consumers"][kind] == {"stage": "check", "reason": "local_rtp_injected"}
        assert report["consumer_cleanup"][kind]["reason"] == "local_cleanup_injected"
        assert report["handoff"][kind]["closed"]
    assert "local_rtp_injected" in capsys.readouterr().out


def test_parallel_failure_reports_producers_consumer_and_close(monkeypatch):
    class Probe:
        def __init__(self, *args, **kwargs):
            self.gate = self

        def start(self):
            pass

        def revoke(self):
            pass

        def close(self, *, success):
            assert not success
            raise TimingError("close_injected")

        def diagnostics(self):
            return {"consumers": {"video": {"stage": "dispatch", "reason": "primary_injected"}}}

    def producer(*args, **kwargs):
        raise TimingError("handoff_closed")

    monkeypatch.setattr(d10b_handoff_probe, "HandoffProbe", Probe)
    monkeypatch.setattr(d10b_timing, "probe_video", producer)
    monkeypatch.setattr(d10b_timing, "probe_audio", producer)
    with pytest.raises(TimingError) as error:
        d10b_timing.run_parallel(10, "hw:0,0", 0, 80, local_rtp=True)
    report = json.loads(str(error.value))
    assert report["producers"] == {"audio": "handoff_closed", "video": "handoff_closed"}
    assert report["consumers"]["video"]["reason"] == "primary_injected"
    assert report["close_failure"] == "close_injected"
