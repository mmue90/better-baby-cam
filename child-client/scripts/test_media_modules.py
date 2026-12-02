"""Lokaler Labortest ohne Netzwerk und ohne Speicherung von Medien."""
from queue import Empty
from threading import Event, Thread
from time import monotonic, sleep

from babycam.media.camera import Camera
from babycam.media.motion_detector import MotionDetector
from babycam.media.video_encoder import VideoEncoder


def main():
    detector = MotionDetector()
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
                        encoder.start()
                        worker = Thread(
                            target=consume, args=(stop, counts, errors), daemon=True
                        )
                        worker.start()
                    start = monotonic()
                    deadline = start
                    samples = 0
                    events = 0
                    valid = 0
                    temporal_max = 0.0
                    background_max = 0.0
                    while monotonic() - start < 10:
                        frame = camera.capture_luma()
                        result = detector.update(frame.pixels, frame.received_ns / 1e9)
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
                        f"background_max={background_max:.5f}",
                        flush=True,
                    )
                finally:
                    if active:
                        stop.set()
                        if worker is not None:
                            worker.join(timeout=2)
                        encoder.stop()
                if active:
                    if errors or not counts or not counts[0][1]:
                        raise RuntimeError("Ausgabe fehlt oder beginnt nicht mit Keyframe")
                    gaps = [
                        b[0] - a[0] for a, b in zip(counts, counts[1:])
                    ]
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
