"""Lokaler Labortest ohne Netzwerk und ohne Speicherung von Medien."""

from queue import Empty
from threading import Event, Thread
from time import monotonic, sleep

from babycam.media.camera import Camera
from babycam.media.motion_detector import MotionDetector
from babycam.media.video_encoder import VideoEncoder


def main():
    detector = MotionDetector()
    last_sample = None
    last_state = None
    with Camera() as camera:
        encoder = VideoEncoder(camera)
        for cycle in range(3):
            stop = Event()
            counts = []
            errors = []

            def consume(stop, counts, errors):
                while not stop.is_set():
                    try:
                        frame = encoder.read()
                    except Empty:
                        continue
                    except Exception as exc:
                        errors.append(exc)
                        return
                    counts.append((frame.timestamp_us, frame.keyframe))

            for active in (False, True):
                worker = None
                try:
                    if active:
                        transition_start = monotonic()
                        encoder.start()
                        print(
                            f"encoder_start_ms={(monotonic() - transition_start) * 1000:.1f}",
                            flush=True,
                        )
                        worker = Thread(target=consume, args=(stop, counts, errors), daemon=True)
                        worker.start()
                    start = monotonic()
                    deadline = start
                    samples = 0
                    events = 0
                    valid = 0
                    temporal_max = 0.0
                    background_max = 0.0
                    max_analysis_gap = 0.0
                    gap_count = 0
                    while monotonic() - start < 10:
                        frame = camera.capture_luma()
                        now = frame.received_ns / 1e9
                        if last_sample is not None:
                            gap = now - last_sample
                            max_analysis_gap = max(max_analysis_gap, gap)
                            if gap > detector.max_gap:
                                gap_count += 1
                                print(
                                    f"analysis_gap_ms={gap * 1000:.1f} "
                                    f"cycle={cycle + 1} encoding={active}",
                                    flush=True,
                                )
                        last_sample = now
                        result = detector.update(frame.pixels, now)
                        state = (result.initialized, result.active)
                        if state != last_state:
                            print(
                                f"cycle={cycle + 1} encoding={active} "
                                f"t={monotonic() - start:.3f}s "
                                f"initialized={state[0]} active={state[1]}",
                                flush=True,
                            )
                            last_state = state
                        samples += 1
                        events += int(result.active)
                        valid += int(result.initialized)
                        temporal_max = max(temporal_max, result.temporal_score)
                        background_max = max(background_max, result.background_score)
                        if errors or encoder.failed.is_set():
                            raise RuntimeError("Encoderfehler")
                        deadline += 0.1
                        sleep(max(0, deadline - monotonic()))
                    print(
                        f"cycle={cycle + 1} encoding={active} "
                        f"samples={samples} valid={valid} motion_active={events} "
                        f"temporal_max={temporal_max:.5f} "
                        f"background_max={background_max:.5f} "
                        f"analysis_gap_max_ms={max_analysis_gap * 1000:.1f} "
                        f"analysis_gaps={gap_count}",
                        flush=True,
                    )
                finally:
                    if active:
                        transition_start = monotonic()
                        stop.set()
                        if worker is not None:
                            worker.join(timeout=2)
                        join_ms = (monotonic() - transition_start) * 1000
                        transition_start = monotonic()
                        encoder.stop()
                        print(
                            f"consumer_join_ms={join_ms:.1f} "
                            f"encoder_stop_ms={(monotonic() - transition_start) * 1000:.1f}",
                            flush=True,
                        )
                if active:
                    if errors or not counts or not counts[0][1]:
                        raise RuntimeError("Ausgabe fehlt oder beginnt nicht mit Keyframe")
                    gaps = [b[0] - a[0] for a, b in zip(counts, counts[1:], strict=False)]
                    if not gaps or min(gaps) <= 0 or max(gaps) > 60000:
                        raise RuntimeError("Unregelmäßige Encoder-Zeitstempel")
                    fps = 1_000_000 * len(gaps) / sum(gaps)
                    if len(counts) < 240 or not 24.5 <= fps <= 25.5:
                        raise RuntimeError("Bildrate oder Framezahl außerhalb des Laborziels")
                    print(
                        f"frames={len(counts)} fps={fps:.3f} max_gap_us={max(gaps)}",
                        flush=True,
                    )
    print("Laborlauf abgeschlossen; keine Betriebsfreigabe.")


if __name__ == "__main__":
    main()
