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

            def consume():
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
                        worker = Thread(target=consume, daemon=True)
                        worker.start()
                    start = monotonic()
                    deadline = start
                    samples = 0
                    events = 0
                    while monotonic() - start < 10:
                        frame = camera.capture_luma()
                        result = detector.update(frame.pixels, frame.received_ns / 1e9)
                        samples += 1
                        events += int(result.active)
                        if errors or encoder.failed.is_set():
                            raise RuntimeError("Encoderfehler")
                        deadline += 0.1
                        sleep(max(0, deadline - monotonic()))
                    print(
                        f"cycle={cycle + 1} encoding={active} "
                        f"samples={samples} motion_active={events}",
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
                    print(f"frames={len(counts)} max_gap_us={max(gaps)}", flush=True)
    print("Laborlauf abgeschlossen; keine Betriebsfreigabe.")


if __name__ == "__main__":
    main()
