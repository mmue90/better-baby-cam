"""D8b.2: echte Worker-Threads, ausschließlich simulierte Hardware."""

from threading import Event, Thread
from time import monotonic, sleep
from types import SimpleNamespace

import numpy as np
import pytest

from babycam.common.config import SoundConfig
from babycam.media.audio_components import AudioComponents
from babycam.media.component_health import ComponentGeneration
from babycam.media.pcm_handoff import BLOCK_BYTES, PcmBlock, PcmHandoff
from babycam.media.recovery import BACKOFF


class Capture:
    def __init__(self, owner):
        self.owner = owner
        self.fail = False

    def __enter__(self):
        if self.owner.fail_open:
            raise OSError("simulierter Öffnungsfehler")
        self.owner.opened += 1
        self.owner.live += 1
        assert self.owner.live == 1
        return self

    def read(self):
        sleep(0.01)
        if self.fail:
            raise OSError("simulierter Quellfehler")
        amplitude = self.owner.amplitude
        return np.tile(np.array([amplitude, -amplitude], dtype="<i4"), 480)

    def __exit__(self, *exc):
        if self.owner.fail_cleanup:
            raise OSError("simulierter Cleanup-Fehler")
        self.owner.live -= 1
        self.owner.closed += 1


class Captures:
    def __init__(self):
        self.instances = []
        self.opened = self.closed = self.live = 0
        self.fail_open = self.fail_cleanup = False
        self.amplitude = 1 << 19

    def __call__(self, device, channel):
        instance = Capture(self)
        self.instances.append(instance)
        return instance


class Detectors:
    def __init__(self):
        self.created = 0
        self.fail = False
        self.fail_init = False
        self.active = True
        self.block = False
        self.entered = Event()
        self.release = Event()

    def __call__(self, *, absolute_dbfs):
        assert absolute_dbfs == -55
        self.created += 1
        if self.fail_init:
            raise RuntimeError("simulierter Initialisierungsfehler")
        return SimpleNamespace(update=self.update)

    def update(self, samples):
        assert samples.shape == (960,) and not samples.flags.writeable
        if self.block:
            self.entered.set()
            if not self.release.wait(5):
                raise RuntimeError("Testfreigabe fehlt")
        if self.fail:
            raise RuntimeError("simulierter Detektorfehler")
        return SimpleNamespace(initialized=True, active=self.active)


def until(predicate, timeout=4):
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        value = predicate()
        if value:
            return value
        sleep(0.005)
    raise AssertionError("Erwarteter Zustand nicht erreicht")


def report(audio, predicate):
    def check():
        value = audio.poll()
        return value if predicate(value) else None

    return until(check)


def setup_audio(*, real_detector=False):
    captures = Captures()
    detectors = Detectors()
    clock = SimpleNamespace(now=10.0)
    kwargs = {} if real_detector else {"detector_factory": detectors}
    audio = AudioComponents(
        SoundConfig(absolute_dbfs=-55),
        source_factory=captures,
        recovery_clock=lambda: clock.now,
        **kwargs,
    )
    audio.start()
    return audio, captures, detectors, clock


def healthy(audio, source=1, vox=1):
    return report(
        audio,
        lambda r: (
            r.source.generation == source
            and r.source.recovery_phase == "HEALTHY"
            and r.vox is not None
            and r.vox.generation == vox
            and r.vox_phase == "HEALTHY"
            and r.active is not None
        ),
    )


def test_split_audio_real_vox_and_source_cleanup():
    audio, captures, _, _ = setup_audio(real_detector=True)
    try:
        initial = healthy(audio)
        assert initial.active is False and initial.last_event is None
        captures.amplitude = 1 << 25
        triggered = report(audio, lambda r: r.active is True)
        assert triggered.last_event is not None
        assert triggered.source.snapshot.count > initial.source.snapshot.count
        assert captures.opened == 1
    finally:
        audio.close()
    assert captures.live == 0 and captures.closed == 1
    audio.close()


def test_vox_failure_recovers_without_reopening_source():
    audio, captures, detectors, clock = setup_audio()
    try:
        original = healthy(audio)
        assert original.active is True
        source = audio._source.worker
        prior = audio._vox.worker
        detectors.fail = True
        failed = report(audio, lambda r: r.vox_phase == "BACKOFF")
        assert failed.vox.snapshot.reason == "vox_analysis_error"
        assert failed.active is None and failed.last_event is None
        assert failed.vox.retry_in == 1
        until(lambda: prior.finished and prior.cleanup_safe.is_set())
        detectors.fail = False
        detectors.active = False
        clock.now += 0.99
        pending = audio.poll()
        assert pending.vox.generation == 1
        assert pending.active is None
        report(audio, lambda r: r.source.snapshot.count > failed.source.snapshot.count + 3)
        clock.now += 0.02
        recovered = healthy(audio, vox=2)
        assert recovered.active is False and recovered.last_event is None
        assert audio._source.worker is source
        assert captures.opened == 1 and detectors.created == 2
        assert prior.handoff.closed
    finally:
        audio.close()


def test_vox_overflow_blocks_retry_until_cleanup_and_latches_blocked():
    audio, captures, detectors, clock = setup_audio()
    try:
        healthy(audio)
        prior = audio._vox.worker
        detectors.block = True
        assert detectors.entered.wait(2)
        failed = report(audio, lambda r: r.vox_phase == "BACKOFF")
        assert failed.vox.snapshot.reason == "pcm_queue_overflow"
        assert failed.active is None
        assert not prior.finished
        clock.now += 1.1
        assert audio.poll().vox.generation == 1
        report(audio, lambda r: r.source.snapshot.count > failed.source.snapshot.count + 3)
        clock.now += 5.0
        assert audio.poll().vox_phase == "BLOCKED"
        detectors.block = False
        detectors.release.set()
        until(lambda: prior.finished and prior.cleanup_safe.is_set())
        clock.now += 100
        assert audio.poll().vox_phase == "BLOCKED"
        assert audio.poll().active is None
        assert captures.opened == detectors.created == 1
        assert audio.poll().source.recovery_phase == "HEALTHY"
    finally:
        detectors.release.set()
        audio.close()


def test_source_failure_invalidates_vox_and_restarts_new_generation():
    audio, captures, detectors, clock = setup_audio()
    try:
        healthy(audio)
        old_source = audio._source.worker
        old_vox = audio._vox.worker
        captures.instances[0].fail = True
        failed = report(audio, lambda r: r.source.recovery_phase == "BACKOFF")
        assert failed.source.snapshot.reason == "audio_source_error"
        assert failed.active is None and failed.last_event is None
        assert old_vox.handoff.closed
        until(lambda: old_source.finished and old_source.cleanup_safe.is_set())
        until(lambda: old_vox.finished and old_vox.cleanup_safe.is_set())
        detectors.active = False
        clock.now += 1.1
        recovered = healthy(audio, source=2)
        assert recovered.vox.snapshot.generation == ComponentGeneration(2, 1)
        assert recovered.active is False and recovered.last_event is None
        assert captures.opened == 2 and captures.closed == 1 and captures.live == 1
    finally:
        audio.close()
    assert captures.live == 0 and captures.closed == 2


def test_source_cleanup_failure_prevents_reopening():
    audio, captures, _, clock = setup_audio()
    try:
        healthy(audio)
        captures.fail_cleanup = True
        captures.instances[0].fail = True
        failed = report(audio, lambda r: r.source.recovery_phase == "BLOCKED")
        assert failed.active is None
        clock.now += 100
        assert audio.poll().source.recovery_phase == "BLOCKED"
        assert captures.opened == 1
    finally:
        with pytest.raises(RuntimeError, match="Cleanup"):
            audio.close()
    with pytest.raises(RuntimeError, match="Cleanup"):
        audio.close()


def test_source_open_failure_without_cleanup_proof_blocks():
    captures = Captures()
    captures.fail_open = True
    clock = SimpleNamespace(now=10.0)
    audio = AudioComponents(
        SoundConfig(), source_factory=captures, recovery_clock=lambda: clock.now
    )
    audio.start()
    try:
        failed = report(audio, lambda r: r.source.recovery_phase == "BLOCKED")
        assert failed.source.snapshot.reason == "audio_source_open_error"
        assert failed.vox is None and failed.active is None
        clock.now += 100
        assert audio.poll().source.generation == 1
        assert len(captures.instances) == 1
    finally:
        with pytest.raises(RuntimeError, match="Cleanup"):
            audio.close()


def test_vox_initialization_failure_can_retry_independently():
    captures = Captures()
    detectors = Detectors()
    detectors.fail_init = True
    clock = SimpleNamespace(now=10.0)
    audio = AudioComponents(
        SoundConfig(absolute_dbfs=-55),
        source_factory=captures,
        detector_factory=detectors,
        recovery_clock=lambda: clock.now,
    )
    audio.start()
    try:
        failed = report(audio, lambda r: r.vox_phase == "BACKOFF")
        assert failed.active is None
        prior = audio._vox.worker
        until(lambda: prior.finished and prior.cleanup_safe.is_set())
        detectors.fail_init = False
        clock.now += 1.1
        healthy(audio, vox=2)
        assert captures.opened == 1
        assert detectors.created == 2
    finally:
        audio.close()


def test_vox_retry_budget_exhaustion_preserves_capture():
    captures = Captures()
    detectors = Detectors()
    detectors.fail_init = True
    clock = SimpleNamespace(now=10.0)
    audio = AudioComponents(
        SoundConfig(absolute_dbfs=-55),
        source_factory=captures,
        detector_factory=detectors,
        recovery_clock=lambda: clock.now,
    )
    audio.start()
    try:
        for index, delay in enumerate(BACKOFF, 1):
            failed = report(
                audio,
                lambda r, index=index: r.vox_phase == "BACKOFF" and r.vox.generation == index,
            )
            assert failed.vox.retry_in == delay
            assert failed.active is None
            prior = audio._vox.worker
            until(lambda prior=prior: prior.finished and prior.cleanup_safe.is_set())
            clock.now += delay + 0.01
        exhausted = report(audio, lambda r: r.vox_phase == "EXHAUSTED")
        assert exhausted.vox.generation == 6
        clock.now += 100
        report(audio, lambda r: r.source.snapshot.count > exhausted.source.snapshot.count + 3)
        assert audio.poll().vox_phase == "EXHAUSTED"
        assert captures.opened == 1 and detectors.created == 6
    finally:
        audio.close()


def test_source_restart_does_not_reopen_blocked_old_vox():
    audio, captures, detectors, clock = setup_audio()
    try:
        healthy(audio)
        old_vox = audio._vox.worker
        detectors.block = True
        assert detectors.entered.wait(2)
        captures.instances[0].fail = True
        report(audio, lambda r: r.source.recovery_phase == "BACKOFF")
        old_source = audio._source.worker
        until(lambda: old_source.finished and old_source.cleanup_safe.is_set())
        clock.now += 1.1
        new_source = report(
            audio, lambda r: r.source.generation == 2 and r.source.recovery_phase == "HEALTHY"
        )
        assert new_source.vox_phase == "STOPPING" and new_source.active is None
        clock.now += 5.0
        assert audio.poll().vox_phase == "BLOCKED"
        detectors.block = False
        detectors.release.set()
        until(lambda: old_vox.finished and old_vox.cleanup_safe.is_set())
        clock.now += 100
        final = audio.poll()
        assert final.vox_phase == "BLOCKED" and final.active is None
        assert final.source.generation == 2
        assert captures.opened == 2 and detectors.created == 1
    finally:
        detectors.release.set()
        audio.close()


@pytest.mark.parametrize("close", [False, True])
def test_pcm_waiting_consumer_wakes_on_offer_or_close(close):
    token = ComponentGeneration(1, 1)
    handoff = PcmHandoff(token)
    values = []
    thread = Thread(target=lambda: values.append(handoff.take(token, timeout=1)))
    thread.start()
    block = PcmBlock(1, 0, bytes(BLOCK_BYTES))
    if close:
        handoff.close()
    else:
        assert handoff.offer(token, block)
    thread.join(timeout=2)
    assert not thread.is_alive()
    assert values == [None if close else block]


def test_vox_attaches_only_after_constructor(caplog):
    entered, release = Event(), Event()
    detectors = Detectors()

    def delayed(**kwargs):
        entered.set()
        assert release.wait(5)
        return detectors(**kwargs)

    audio = AudioComponents(
        SoundConfig(absolute_dbfs=-55), source_factory=Captures(), detector_factory=delayed
    )
    caplog.set_level("INFO")
    audio.start()
    try:
        report(audio, lambda r: entered.is_set())
        worker = audio._vox.worker
        count = audio.poll().source.snapshot.count
        report(audio, lambda r: r.source.snapshot.count > count + 12)
        assert worker.handoff.diagnostics()["pcm_offered"] == 0
        assert worker.snapshot().state == "STARTING"
        release.set()
        healthy(audio)
        assert worker.handoff.fault is None
    finally:
        release.set()
        audio.close()
    assert "I1.1 vox" in caplog.text
    assert "queue_peak=" in caplog.text


@pytest.mark.parametrize("vox,capacity", [(False, 4), (True, 10)])
def test_independent_queue_limits(vox, capacity):
    token = ComponentGeneration(1, 1)
    queue = PcmHandoff(token, vox=vox)
    for i in range(capacity):
        assert queue.offer(token, PcmBlock(1, i * 960, bytes(BLOCK_BYTES)))
    assert not queue.offer(token, PcmBlock(1, capacity * 960, bytes(BLOCK_BYTES)))
    assert queue.fault == "pcm_queue_overflow"
    assert queue.take(token) is None


def test_vox_warmup_median_matches_numpy():
    from babycam.media.sound_detector import SoundDetector

    detector = SoundDetector()
    levels = []
    rng = np.random.default_rng(42)
    for i in range(100):
        result = detector.update(rng.integers(-100000, 100000, size=960, dtype="<i4"))
        assert not result.initialized
        if i >= 10:
            levels.append(result.rms_dbfs)
            assert result.noise_dbfs == float(np.median(levels))
