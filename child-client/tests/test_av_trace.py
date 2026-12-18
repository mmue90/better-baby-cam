"""Zeitachsen und Datenschutz ohne Kamera oder Mikrofon."""

from types import SimpleNamespace

from babycam.media.av_trace import AvTrace, same_stream


def test_stream():
    offer = "m=video 9\na=ssrc:18 msid:group v\nm=audio 9\na=msid:group a"
    assert same_stream(offer) is True
    assert same_stream(offer.replace("group a", "other a")) is False
    assert same_stream(offer.replace("group a", "- a")) is None
    assert same_stream(offer + "\na=msid:other b") is None


def test_samples(caplog):
    trace = AvTrace.__new__(AvTrace)
    trace.rows = {"video": []}
    trace.stream = None
    trace.pads = 0
    trace.rtp_pads = 1
    trace.signals = [3]
    trace.lib = SimpleNamespace(
        bc_av_session_counts=lambda counts: counts.__setitem__(2, 7),
        bc_av_gap=lambda k, i, out: 0,
        bc_av_cname=lambda: -1,
        bc_av_copy=lambda i, row: 0,
        bc_av_counts=lambda counts: counts.__setitem__(4, 3),
    )
    unit = SimpleNamespace(
        capture_ns=101,
        received_ns=107,
        codec_pts_ns=4,
        sensor_ns=987654321,
        sequence=0,
        data=b"private",
    )
    for i in range(200):
        trace.push("video", unit, 11, 120 + i * 500_000_000, False)
    assert len(trace.rows["video"]) == 80
    assert trace.rows["video"][1][0] == 120 + 10**9
    with caplog.at_level("INFO"):
        trace.export(100, 10)
    assert "capture=1 encoded=7 codec_pts=4 app_pts=1 push=20" in caplog.text
    assert "rtp_pads=1 buffers=0 lists=0 packets=0 invalid=0 sr=3" in caplog.text
    assert "AV2 session masks=[3] sending=0 receiving=0 rr=7" in caplog.text
    assert "private" not in caplog.text
    assert "987654321" not in caplog.text
