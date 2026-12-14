"""Opus-Fehlerdetails, getrennte Freigabe und Metadaten ohne GStreamer."""

import json
from unittest.mock import Mock

import pytest

from babycam.media.gst_opus import GstOpusPipeline, OpusPipelineError
from babycam.media.real_media_sources import source_error_code
from babycam.media.real_opus_diagnostics import OpusDiagnostics


def test_successful_push_and_valid_packet_counts_are_not_call_counts():
    pipeline = Mock()
    pipeline.diagnostics.return_value = {
        "appsrc_peak_sampled": 1,
        "appsink_peak_sampled": None,
        "appsink_level_supported": False,
    }
    diag = OpusDiagnostics(clock=lambda: 0)
    revoke = Mock()
    diag.invoke("start", pipeline, pipeline.start, revoke)
    diag.invoke("push", pipeline, pipeline.push, revoke)
    diag.invoke("pull", pipeline, lambda: None, revoke)
    packet = object()
    assert diag.invoke("pull", pipeline, lambda: packet, revoke) is packet
    diag.invoke("close", pipeline, pipeline.close, revoke)
    report = diag.report()
    assert report["pcm_push_ok"] == 1
    assert report["encoded_packets_pulled"] == 1
    assert report["empty_pulls"] == 1
    assert report["first_packet_elapsed_ns"] == 0
    assert report["appsrc_peak_sampled"] == 1
    assert report["appsink_peak_sampled"] is None
    assert report["first_error"] is None
    revoke.assert_not_called()
    pipeline.failure_queue_levels.assert_not_called()


@pytest.mark.parametrize(
    "code,category,details",
    [
        ("opus_appsrc_full", "capacity", {"appsrc_level": 2}),
        ("opus_push_flow", "flow", {"flow_code": -2}),
        ("opus_caps_invalid", "format", {}),
        ("opus_bus_error", "bus", {"bus_domain": "gst-stream-error-quark", "bus_code": 9}),
    ],
)
def test_failure_revokes_before_queue_snapshot_and_keeps_safe_details(code, category, details):
    events = []
    pipeline = Mock()
    pipeline.failure_queue_levels.side_effect = lambda: (
        events.append("snapshot") or {"appsrc_buffers": 2, "appsrc_bytes": 7680}
    )
    output = Mock()
    diag = OpusDiagnostics(clock=lambda: 0, output=output)
    exc = OpusPipelineError(code, "private text", **details, private="secret")
    assert source_error_code(exc) == code
    with pytest.raises(OpusPipelineError) as error:
        diag.invoke("push", pipeline, Mock(side_effect=exc), lambda: events.append("revoke"))
    assert error.value is exc
    assert events == ["revoke", "snapshot"]
    report = diag.report()
    assert report["pcm_push_ok"] == 0
    record = report["first_error"]
    assert record["code"] == code
    assert record["category"] == category
    assert record["details"] == details
    assert record["queue_levels_after_failure"]["appsrc_buffers"] == 2
    assert "private" not in json.dumps(report)
    assert "secret" not in json.dumps(report)
    assert output.call_args_list[0].args[0].startswith("D10c OPUS_FAILURE ")


def test_cleanup_failure_does_not_replace_first_error_even_if_diagnosis_fails():
    pipeline = Mock()
    pipeline.diagnostics.side_effect = RuntimeError("private")
    pipeline.failure_queue_levels.side_effect = RuntimeError("private")
    diag = OpusDiagnostics(output=Mock(side_effect=OSError()))
    for stage, code in (("pull", "opus_caps_invalid"), ("close", "opus_null_failed")):
        error = OpusPipelineError(code, "private")
        with pytest.raises(OpusPipelineError) as captured:
            diag.invoke(stage, pipeline, Mock(side_effect=error), Mock())
        assert captured.value is error
    report = diag.report()
    assert report["first_error"]["code"] == "opus_caps_invalid"
    assert report["cleanup_error"]["code"] == "opus_null_failed"
    assert report["encoded_packets_pulled"] == 0


def test_queue_snapshot_optional_and_owner_thread_only():
    pipeline = GstOpusPipeline()
    assert pipeline.failure_queue_levels() == {
        "appsrc_buffers": None,
        "appsrc_bytes": None,
        "appsink_buffers": None,
    }
    pipeline.src = Mock()
    pipeline.src.get_property.side_effect = [2, 7680]
    pipeline.sink = Mock()
    assert pipeline.failure_queue_levels()["appsrc_bytes"] == 7680
    pipeline.sink.get_property.assert_not_called()
