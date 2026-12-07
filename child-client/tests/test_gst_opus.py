"""D8d: direkter Regressionstest der Caps-Prüfung ohne StructureWrapper-Zugriff."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from babycam.media.gst_opus import FRAME_NS, GstOpusPipeline, PacketInfo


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
    with pytest.raises(RuntimeError, match="Ausgabeformat"):
        pipeline.pull()


def test_pull_rejects_missing_buffer():
    sample = sample_with_caps(CapsDouble(fixed=True, subset=True), buffer=False)
    with pytest.raises(RuntimeError, match="Ausgabepuffer"):
        pipeline_with_sample(sample).pull()


def test_pull_no_sample_is_not_progress():
    assert pipeline_with_sample(None).pull() is None
