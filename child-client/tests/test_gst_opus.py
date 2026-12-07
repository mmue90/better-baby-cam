"""D8d: direkter Regressionstest der Caps-Prüfung ohne StructureWrapper-Zugriff."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from babycam.media.gst_opus import FRAME_NS, GstOpusPipeline, OpusPipelineError, PacketInfo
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
