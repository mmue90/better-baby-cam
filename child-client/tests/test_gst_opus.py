"""D8d: direkter Regressionstest der Caps-Prüfung ohne StructureWrapper-Zugriff."""

from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from babycam.media import gst_opus
from babycam.media.gst_opus import (
    FRAME_NS,
    REQUIRED_FACTORIES,
    GstOpusPipeline,
    GstPreparation,
    OpusPipelineError,
    PacketInfo,
)
from babycam.media.pcm_handoff import BLOCK_BYTES, PcmBlock


class CapsDouble:
    """Nur die öffentliche Caps-Schnittstelle, keine Gst.Structure-Methoden."""

    def __init__(self, *, fixed, subset):
        self.fixed = fixed
        self.subset = subset

    def is_fixed(self):
        return self.fixed

    def is_subset(self, expected):
        assert expected == "audio/x-opus,channels=(int)1"
        return self.subset


def pipeline_with_sample(sample):
    pipeline = GstOpusPipeline()
    pipeline.check = Mock()
    pipeline.expected_caps = "audio/x-opus,channels=(int)1"
    pipeline.sink = Mock()
    pipeline.sink.emit.return_value = sample
    return pipeline


def sample_with_caps(caps, *, buffer=True):
    data = SimpleNamespace(pts=0, duration=FRAME_NS, get_size=lambda: 80) if buffer else None
    return SimpleNamespace(get_caps=lambda: caps, get_buffer=lambda: data)


def test_pull_valid_caps_without_structure_wrapper():
    pipeline = pipeline_with_sample(sample_with_caps(CapsDouble(fixed=True, subset=True)))
    assert pipeline.pull() == PacketInfo(0, FRAME_NS, 80)
    pipeline.sink.emit.assert_called_once_with("try-pull-sample", 0)
    pipeline.check.assert_called_once_with()


@pytest.mark.parametrize(
    "caps",
    [
        None,
        CapsDouble(fixed=False, subset=True),
        CapsDouble(fixed=False, subset=False),
        CapsDouble(fixed=True, subset=False),
    ],
)
def test_pull_rejects_missing_unfixed_or_incompatible_caps(caps):
    pipeline = pipeline_with_sample(sample_with_caps(caps))
    with pytest.raises(OpusPipelineError, match="Ausgabeformat") as error:
        pipeline.pull()
    assert error.value.code == "opus_caps_invalid"


def test_pull_rejects_missing_buffer():
    sample = sample_with_caps(CapsDouble(fixed=True, subset=True), buffer=False)
    with pytest.raises(OpusPipelineError, match="Ausgabepuffer") as error:
        pipeline_with_sample(sample).pull()
    assert error.value.code == "opus_buffer_missing"


def test_pull_no_sample_is_not_progress():
    assert pipeline_with_sample(None).pull() is None


def test_full_appsrc_preserves_sampled_peak_and_specific_reason():
    pipeline = GstOpusPipeline()
    pipeline.check = Mock()
    pipeline.src = Mock()
    pipeline.src.get_property.return_value = 2
    with pytest.raises(OpusPipelineError) as error:
        pipeline.push(PcmBlock(1, 0, bytes(BLOCK_BYTES)))
    assert error.value.code == "opus_appsrc_full"
    assert error.value.details == {"appsrc_level": 2}
    assert pipeline.diagnostics()["appsrc_peak_sampled"] == 2
    pipeline.src.emit.assert_not_called()


def test_push_flow_error_records_numeric_code_only():
    pipeline = GstOpusPipeline()
    pipeline.check = Mock()
    pipeline.src = Mock()
    pipeline.src.get_property.return_value = 1
    pipeline.src.emit.return_value = -2
    buffer = Mock()
    buffer.fill.return_value = BLOCK_BYTES
    pipeline.gst = SimpleNamespace(
        Buffer=SimpleNamespace(new_allocate=lambda *args: buffer),
        FlowReturn=SimpleNamespace(OK=0),
    )
    with pytest.raises(OpusPipelineError) as error:
        pipeline.push(PcmBlock(1, 0, bytes(BLOCK_BYTES)))
    assert error.value.code == "opus_push_flow"
    assert error.value.details == {"flow_code": -2}
    assert pipeline.diagnostics()["appsrc_peak_sampled"] == 1


@pytest.mark.parametrize("kind", ["ERROR", "EOS"])
def test_bus_errors_are_distinct_and_do_not_include_debug_text(kind):
    pipeline = GstOpusPipeline()
    pipeline.gst = SimpleNamespace(MessageType=SimpleNamespace(ERROR=1, EOS=2))
    message = SimpleNamespace(
        type=getattr(pipeline.gst.MessageType, kind),
        parse_error=lambda: (
            SimpleNamespace(domain="gst-stream-error-quark", code=9, message="private"),
            "private debug data",
        ),
    )
    pipeline.bus = Mock()
    pipeline.bus.pop.return_value = message
    with pytest.raises(OpusPipelineError) as error:
        pipeline.check()
    assert error.value.code == ("opus_bus_error" if kind == "ERROR" else "opus_bus_eos")
    expected = {"bus_domain": "gst-stream-error-quark", "bus_code": 9} if kind == "ERROR" else {}
    assert error.value.details == expected
    assert "private" not in str(error.value)


def test_missing_appsink_counter_is_unknown_not_zero():
    pipeline = pipeline_with_sample(None)
    assert pipeline.pull() is None
    assert pipeline.diagnostics()["appsink_peak_sampled"] is None
    assert not pipeline.diagnostics()["appsink_level_supported"]
    pipeline.sink.get_property.assert_not_called()


def test_optional_appsink_counter_failure_does_not_interrupt_pipeline():
    pipeline = pipeline_with_sample(None)
    pipeline.appsink_level_supported = True
    pipeline.sink.get_property.side_effect = [2, RuntimeError("unsupported")]
    assert pipeline.pull() is None
    assert pipeline.pull() is None
    assert pipeline.diagnostics()["appsink_peak_sampled"] == 2
    assert not pipeline.diagnostics()["appsink_level_supported"]


def test_prepare_loads_plugins_without_pipeline_or_pcm(monkeypatch):
    feature = Mock()
    gst = Mock()
    gst.is_initialized.return_value = False
    gst.init_check.return_value = (True, [])
    gst.ElementFactory.find.return_value = feature
    monkeypatch.setattr(gst_opus, "_import_gst", lambda: gst)
    gst_opus.prepare_gstreamer()
    gst.init_check.assert_called_once_with(None)
    assert [call.args[0] for call in gst.ElementFactory.find.call_args_list] == list(
        REQUIRED_FACTORIES
    )
    assert feature.load.call_count == len(REQUIRED_FACTORIES)
    gst.parse_launch.assert_not_called()


@pytest.mark.parametrize("init_ok", [False, True])
def test_preparation_reports_initialization_or_plugin_failure(monkeypatch, init_ok):
    gst = Mock()
    gst.is_initialized.return_value = False
    gst.init_check.return_value = (init_ok, [])
    gst.ElementFactory.find.return_value = None
    monkeypatch.setattr(gst_opus, "_import_gst", lambda: gst)
    with pytest.raises(OpusPipelineError) as error:
        gst_opus.prepare_gstreamer()
    expected = "opus_gst_plugin_missing" if init_ok else "opus_gst_init_failed"
    assert error.value.code == expected
    gst.parse_launch.assert_not_called()


def test_preparation_timeout_cannot_become_ready_after_late_success():
    entered, release = Event(), Event()
    clock = SimpleNamespace(now=10.0)

    def prepare():
        entered.set()
        release.wait(5)

    preparation = GstPreparation(prepare, clock=lambda: clock.now, timeout=5.0)
    try:
        assert preparation.poll(start_allowed=False) == "NEW"
        assert preparation.poll(start_allowed=True) == "RUNNING"
        assert entered.wait(1)
        clock.now = 15.0
        assert preparation.poll(start_allowed=True) == "FAILED"
        assert preparation.reason == "opus_prepare_timeout"
    finally:
        release.set()
        preparation.close()
    assert preparation.poll(start_allowed=True) == "FAILED"


def test_preparation_success_is_once_per_process():
    prepare = Mock()
    preparation = GstPreparation(prepare)
    preparation.poll(start_allowed=True)
    preparation.close()
    assert preparation.poll(start_allowed=True) == "READY"
    assert preparation.poll(start_allowed=True) == "READY"
    prepare.assert_called_once_with()


def test_pull_encoded_explicitly_copies_bounded_payload():
    sample = sample_with_caps(CapsDouble(fixed=True, subset=True))
    buffer = sample.get_buffer()
    buffer.extract_dup = Mock(return_value=b"x" * 80)
    pipeline = pipeline_with_sample(sample)
    pipeline.origin = 40_000_000
    assert pipeline.pull() == PacketInfo(0, FRAME_NS, 80)
    buffer.extract_dup.assert_not_called()
    packet = pipeline.pull_encoded()
    assert packet.info == PacketInfo(0, FRAME_NS, 80)
    assert packet.pcm_origin_ns == 40_000_000
    assert packet.data == b"x" * 80
    assert "data=" not in repr(packet)
    buffer.extract_dup.assert_called_once_with(0, 80)


@pytest.mark.parametrize("size", [0, 4097])
def test_pull_encoded_rejects_size_before_copy(size):
    sample = sample_with_caps(CapsDouble(fixed=True, subset=True))
    buffer = sample.get_buffer()
    buffer.get_size = lambda: size
    buffer.extract_dup = Mock()
    pipeline = pipeline_with_sample(sample)
    pipeline.origin = 0
    with pytest.raises(OpusPipelineError) as error:
        pipeline.pull_encoded()
    assert error.value.code == "opus_payload_invalid"
    buffer.extract_dup.assert_not_called()


def test_pull_encoded_rejects_short_copy():
    sample = sample_with_caps(CapsDouble(fixed=True, subset=True))
    sample.get_buffer().extract_dup = Mock(return_value=b"x")
    pipeline = pipeline_with_sample(sample)
    pipeline.origin = 0
    with pytest.raises(OpusPipelineError) as error:
        pipeline.pull_encoded()
    assert error.value.code == "opus_payload_copy"


def test_pull_encoded_requires_pcm_origin():
    sample = sample_with_caps(CapsDouble(fixed=True, subset=True))
    sample.get_buffer().extract_dup = Mock()
    pipeline = pipeline_with_sample(sample)
    with pytest.raises(OpusPipelineError) as error:
        pipeline.pull_encoded()
    assert error.value.code == "opus_payload_invalid"
    sample.get_buffer().extract_dup.assert_not_called()
