"""Optionale Diagnose ohne echte WLAN-/GStreamer-Hardware."""

import json
import struct
from types import SimpleNamespace
from unittest.mock import Mock

from babycam.media.real_network_diagnostics import (
    NetworkDiagnostics,
    gst_stats,
    parse_wifi,
    tcp_info,
    wifi_event,
)


def test_wifi_uses_matching_station_and_no_identifiers_in_metrics():
    link = "Connected to 00:11:22:33:44:55 (on wlan0)\n\tSSID: private\n\tfreq: 2412\n"
    station = (
        "Station aa:bb:cc:dd:ee:ff (on wlan0)\n\tsignal: -99 dBm\n"
        "Station 00:11:22:33:44:55 (on wlan0)\n\tsignal: -53 dBm\n"
        "\ttx bitrate: 72.2 MBit/s\n\ttx retries: 12\n"
    )
    ap, row = parse_wifi(link, station)
    assert ap == "00:11:22:33:44:55"
    assert row == {
        "status": "connected",
        "frequency_mhz": 2412,
        "rssi_dbm": -53,
        "tx_mbit_s": 72.2,
        "tx_retries": 12,
    }
    assert parse_wifi("Not connected.", "") == (None, {"status": "disconnected"})
    assert parse_wifi("", "") == (None, {"status": "unavailable"})


def test_passive_wifi_event_redaction_and_interface_filter():
    assert wifi_event("wlan0 (phy #0): disconnected (by AP) reason: 3", "wlan0") == "disconnected"
    assert wifi_event("wlan0: connected to 00:11:22:33:44:55", "wlan0") == "connected"
    assert wifi_event("wlan1: connected to 00:11:22:33:44:55", "wlan0") is None
    assert wifi_event("wlan0: scan finished", "wlan0") is None
    assert wifi_event("wlan0 (phy #0): channel switch", "wlan0") == "channel_switch"


def test_tcp_info_short_prefix():
    conn = Mock()
    data = bytearray(104)
    struct.pack_into("=I", data, 68, 1234)
    struct.pack_into("=I", data, 100, 17)
    conn.getsockopt.return_value = bytes(data)
    assert tcp_info(conn)["rtt_us"] == 1234
    assert tcp_info(conn)["total_retrans"] == 17
    conn.getsockopt.return_value = bytes(data[:72])
    assert tcp_info(conn)["total_retrans"] is None
    conn.getsockopt.side_effect = OSError()
    assert tcp_info(conn) is None


class Structure:
    def __init__(self, **fields):
        self.fields = fields

    def n_fields(self):
        return len(self.fields)

    def nth_field_name(self, i):
        return list(self.fields)[i]

    def get_value(self, key):
        return self.fields.get(key)


def test_gst_stats_allowlist_and_codec_association():
    codec = Structure(**{"payload-type": 96})
    outbound = Structure(
        type=SimpleNamespace(value_nick="outbound-rtp"),
        **{"codec-id": "secret_codec", "packets-sent": 99, "address": "secret"},
    )
    remote = Structure(
        type=SimpleNamespace(value_nick="remote-inbound-rtp"),
        **{"local-id": "secret_out", "packets-lost": 2},
    )
    pair = Structure(type=SimpleNamespace(value_nick="candidate-pair"), state="succeeded")
    transport = Structure(
        type=SimpleNamespace(value_nick="transport"),
        **{"selected-candidate-pair-id": "secret_pair"},
    )
    reply = Structure(
        secret_codec=codec,
        secret_out=outbound,
        remote=remote,
        secret_pair=pair,
        transport=transport,
    )
    stats = gst_stats(reply)
    assert stats["outbound-rtp/video"][0]["packets-sent"] == 99
    assert stats["remote-inbound-rtp/video"][0]["packets-lost"] == 2
    assert stats["candidate-pair/all"][0]["selected"]
    assert "secret" not in json.dumps(stats)


def test_ring_time_bound_freeze_and_pending_promise():
    now = [0.0]
    output = Mock()
    diag = NetworkDiagnostics("wlan0", clock=lambda: now[0], output=output)
    for i in range(45):
        now[0] = float(i)
        diag.record("alive_received", {})
    promise = Mock()
    diag.pending = promise
    diag.pending_since = 43.0
    diag.finish()
    diag.record("late", {})
    diag.emit()
    data = json.loads(output.call_args.args[0].removeprefix("D10c NETWORK_TAIL "))
    assert data["rows"][0]["t_s"] == 14.0
    assert data["rows"][-1]["t_s"] == 44.0
    assert data["stats_pending_age_ms"] == 1000
    promise.interrupt.assert_called_once()
    assert len(data["rows"]) == 31


def test_native_stats_request_is_not_waited_on_or_repeated_while_pending():
    now = [0.0]
    diag = NetworkDiagnostics("wlan0", clock=lambda: now[0])
    peer = Mock()
    conn = Mock()
    conn.getsockopt.return_value = bytes(104)
    gate = Mock()
    gate.report.return_value = {"admitted_buffer_events": {"video": 1, "audio": 1}}
    promise = peer.gst.Promise.new_with_change_func.return_value
    diag.poll(peer, conn, gate, 0)
    now[0] = 2.0
    diag.poll(peer, conn, gate, 0)
    peer.peer.emit.assert_called_once_with("get-stats", None, promise)
    promise.wait.assert_not_called()
    diag.finish()
    promise.interrupt.assert_called_once()
