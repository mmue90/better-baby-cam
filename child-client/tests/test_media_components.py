"""D8b.1: unabhängige Fortschritts- und PCM-Bausteine ohne Hardware."""

from types import SimpleNamespace

import pytest

from babycam.media.component_health import ComponentGeneration, ComponentHealth
from babycam.media.pcm_handoff import BLOCK_BYTES, BLOCK_SAMPLES, PcmBlock, PcmHandoff


def monitor(clock, token):
    return ComponentHealth(token, startup_timeout=2, max_gap=0.5, clock=lambda: clock.now)


def block(index=0, source=1):
    return PcmBlock(source, index * BLOCK_SAMPLES, bytes(BLOCK_BYTES))


def test_component_requires_initialized_progress():
    clock = SimpleNamespace(now=10.0)
    token = ComponentGeneration(1, 1)
    health = monitor(clock, token)
    assert health.snapshot().state == "STARTING"
    clock.now += 0.1
    assert health.observe(token, clock.now, initialized=False)
    assert health.snapshot().state == "STARTING"
    clock.now += 0.1
    assert health.observe(token, clock.now, initialized=True)
    assert health.snapshot().state == "HEALTHY"
    assert health.snapshot().count == 2


def test_component_stale_cannot_revive_same_generation():
    clock = SimpleNamespace(now=10.0)
    token = ComponentGeneration(1, 1)
    health = monitor(clock, token)
    assert health.observe(token, clock.now, initialized=True)
    clock.now += 0.51
    assert health.snapshot().reason == "component_stale"
    assert not health.observe(token, clock.now, initialized=True)
    assert health.snapshot().state == "FAILED"


def test_component_initialization_timeout_without_data():
    clock = SimpleNamespace(now=10.0)
    token = ComponentGeneration(1, 1)
    health = monitor(clock, token)
    clock.now += 2.01
    assert health.snapshot().reason == "component_startup_timeout"
    assert not health.observe(token, clock.now, initialized=True)


def test_component_initialization_reset_is_fault():
    clock = SimpleNamespace(now=10.0)
    token = ComponentGeneration(1, 1)
    health = monitor(clock, token)
    assert health.observe(token, clock.now, initialized=True)
    clock.now += 0.1
    assert not health.observe(token, clock.now, initialized=False)
    assert health.snapshot().reason == "component_initialization_reset"


@pytest.mark.parametrize("timestamp", [9.0, 10.1, float("nan"), float("inf")])
def test_component_rejects_invalid_timestamps(timestamp):
    clock = SimpleNamespace(now=10.0)
    token = ComponentGeneration(1, 1)
    health = monitor(clock, token)
    assert not health.observe(token, timestamp, initialized=True)
    assert health.snapshot().reason == "component_progress_invalid"


def test_old_callbacks_do_not_change_new_component():
    clock = SimpleNamespace(now=10.0)
    old = ComponentGeneration(1, 1)
    new = ComponentGeneration(1, 2)
    health = monitor(clock, new)
    assert not health.observe(old, clock.now, initialized=True)
    assert not health.fail(old, "old_fault")
    assert health.snapshot().state == "STARTING"
    assert health.observe(new, clock.now, initialized=True)
    assert health.snapshot().count == 1


def test_analysis_fault_does_not_change_source_or_encoder():
    clock = SimpleNamespace(now=10.0)
    token = ComponentGeneration(1, 1)
    source, analysis, encoder = (monitor(clock, token) for _ in range(3))
    for health in (source, analysis, encoder):
        assert health.observe(token, clock.now, initialized=True)
    analysis.fail(token, "detector_error")
    clock.now += 0.1
    assert source.observe(token, clock.now, initialized=True)
    assert encoder.observe(token, clock.now, initialized=True)
    assert analysis.snapshot().state == "FAILED"
    assert source.snapshot().state == encoder.snapshot().state == "HEALTHY"


def test_pcm_fifo_and_sample_pts():
    token = ComponentGeneration(1, 1)
    handoff = PcmHandoff(token)
    for i in range(4):
        assert handoff.offer(token, block(i))
    for i in range(4):
        assert handoff.take(token) == block(i)
        assert block(i).pts_ns == i * 20_000_000
    assert handoff.take(token) is None
    assert handoff.offer(token, block(4))


def test_pcm_overflow_does_not_affect_other_consumer():
    token = ComponentGeneration(1, 1)
    slow, healthy = PcmHandoff(token), PcmHandoff(token)
    for i in range(4):
        pcm = block(i)
        assert slow.offer(token, pcm)
        assert healthy.offer(token, pcm)
        assert healthy.take(token) is pcm
    assert not slow.offer(token, block(4))
    assert slow.fault == "pcm_queue_overflow"
    assert slow.take(token) is None
    assert healthy.offer(token, block(4))
    assert healthy.take(token) == block(4)
    assert healthy.fault is None
    assert not slow.offer(token, block(5))


@pytest.mark.parametrize("index", [0, 2])
def test_pcm_duplicate_or_gap_invalidates_queue(index):
    token = ComponentGeneration(1, 1)
    handoff = PcmHandoff(token)
    assert handoff.offer(token, block())
    assert not handoff.offer(token, block(index))
    assert handoff.fault == "pcm_sequence_gap"
    assert handoff.take(token) is None


def test_pcm_close_and_new_generation_reject_old_data():
    old, new = ComponentGeneration(1, 1), ComponentGeneration(2, 1)
    prior = PcmHandoff(old)
    assert prior.offer(old, block())
    prior.close()
    assert prior.take(old) is None
    assert not prior.offer(old, block(1))
    current = PcmHandoff(new)
    assert not current.offer(old, block())
    assert not current.offer(new, block())
    assert current.offer(new, block(source=2))
    assert current.take(old) is None
    assert current.take(new) == block(source=2)


def test_pcm_consumer_restart_rejects_previous_token():
    old, new = ComponentGeneration(1, 1), ComponentGeneration(1, 2)
    current = PcmHandoff(new)
    assert not current.offer(old, block())
    assert current.offer(new, block(50))
    assert current.take(new) == block(50)


@pytest.mark.parametrize("data", [b"", bytearray(BLOCK_BYTES)])
def test_pcm_block_rejects_invalid_payload(data):
    with pytest.raises(ValueError):
        PcmBlock(1, 0, data)


def test_pcm_diagnostic_peak_survives_overflow_and_close():
    token = ComponentGeneration(1, 1)
    handoff = PcmHandoff(token)
    for index in range(4):
        assert handoff.offer(token, block(index))
    assert handoff.take(token) == block(0)
    assert handoff.offer(token, block(4))
    assert not handoff.offer(token, block(5))
    handoff.close()
    assert handoff.diagnostics() == {
        "pcm_peak_blocks": 4,
        "pcm_offered": 5,
        "pcm_taken": 1,
        "pcm_fault": "pcm_queue_overflow",
    }
