"""Laborversuch: Lores-Analyse unabhängig von Encoder-Start und -Stopp."""

from argparse import ArgumentParser
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Event, Thread
from time import monotonic, monotonic_ns

from babycam.media.camera import Camera
from babycam.media.motion_detector import MotionDetector
from babycam.media.video_encoder import VideoEncoder


class DetachedVideoEncoder(VideoEncoder):
    """Nur Labor: Encoder vor dem blockierenden Stopp aus der Kamera austragen."""

    def stop(self):
        codec = self._encoder
        if codec is None:
            return

        device = self.camera.device
        try:
            # Versionsabhängig: encoders muss die lebende Registry sein.
            # Dieselbe Sperre muss Picamera2.process_requests beim Encoden halten.
            registered = device.encoders
            if not isinstance(registered, set) or registered is not device.encoders:
                raise RuntimeError("Picamera2-Encoderregistry inkompatibel")
            started = monotonic_ns()
            with device.lock:
                if codec not in registered:
                    raise RuntimeError("Encoder nicht in Kamera registriert")
                registered.remove(codec)
            detached = monotonic_ns()
            # Nicht unter Kamerasperre stoppen: sonst blockieren alle Requests.
            codec.stop()
            stopped = monotonic_ns()
            if codec.running:
                raise RuntimeError("Encoder nach Stopp noch aktiv")
            print(
                f"detach_ms={(detached-started)/1e6:.1f} "
                f"codec_stop_ms={(stopped-detached)/1e6:.1f}",
                flush=True,
            )
        except BaseException:
            self.failed.set()
            raise
        finally:
            self._encoder = None
            self._clear()


def hardware_encoder_open():
    # Nur die Deskriptoren dieses Prozesses prüfen, keine fremden Prozesse.
    for fd in Path("/proc/self/fd").iterdir():
        try:
            if str(fd.readlink()) == "/dev/video11":
                return True
        except FileNotFoundError:
            continue
    return False


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--detach-before-stop", action="store_true")
    args = parser.parse_args()
    print(f"detach_before_stop={args.detach_before_stop}", flush=True)
    detector = MotionDetector()
    luma = Queue(maxsize=2)
    shutdown = Event()
    faults = Queue(maxsize=1)
    records = []
    transitions = []
    period_ns = 100_000_000
    next_sensor_ns = None
    last_sensor_ns = None
    origin = monotonic()

    def fail(exc):
        try:
            faults.put_nowait(exc)
        except Full:
            pass
        shutdown.set()

    def check():
        if shutdown.is_set():
            raise RuntimeError("Fehler im Analyse-/Ausgabethread") from faults.get_nowait()

    def on_frame(request):
        nonlocal next_sensor_ns, last_sensor_ns
        if shutdown.is_set():
            return
        try:
            sensor = int(request.get_metadata()["SensorTimestamp"])
            if last_sensor_ns is not None and sensor <= last_sensor_ns:
                raise RuntimeError("Sensorzeitstempel nicht monoton")
            last_sensor_ns = sensor
            if next_sensor_ns is None:
                next_sensor_ns = sensor
            if sensor < next_sensor_ns:
                return
            # 10 Hz im Mittel; keine nachträgliche Aufarbeitung alter Frames.
            next_sensor_ns += ((sensor - next_sensor_ns) // period_ns + 1) * period_ns
            received = monotonic_ns()
            pixels = request.make_array("lores")[:180, :320].copy()
            luma.put_nowait((received, sensor, pixels))
        except Exception as exc:
            fail(exc)

    def analyze():
        previous = None
        try:
            while not shutdown.is_set():
                try:
                    received, sensor, pixels = luma.get(timeout=0.1)
                except Empty:
                    continue
                result = detector.update(pixels, received / 1e9)
                finished = monotonic_ns()
                records.append((received, sensor, finished, result.initialized, result.active))
                state = (result.initialized, result.active)
                if state != previous:
                    print(
                        f"t={finished/1e9-origin:.3f}s "
                        f"initialized={state[0]} active={state[1]}",
                        flush=True,
                    )
                    previous = state
        except Exception as exc:
            fail(exc)

    def wait(seconds):
        deadline = monotonic() + seconds
        while monotonic() < deadline:
            check()
            shutdown.wait(min(0.05, max(0, deadline - monotonic())))
        check()

    with Camera() as camera:
        encoder_type = DetachedVideoEncoder if args.detach_before_stop else VideoEncoder
        encoder = encoder_type(camera)
        if hardware_encoder_open():
            raise RuntimeError("Hardwareencoder bereits vor Test geöffnet")
        worker = Thread(target=analyze, daemon=True)
        worker.start()
        camera.device.post_callback = on_frame
        try:
            wait(4)
            if not records or not records[-1][3]:
                raise RuntimeError("Einschwingphase nicht abgeschlossen")
            for cycle in range(1, 4):
                wait(10)
                stop_consumer = Event()
                frames = []

                def consume(stop, output):
                    try:
                        while not stop.is_set():
                            try:
                                frame = encoder.read(timeout=0.1)
                            except Empty:
                                continue
                            output.append((frame.timestamp_us, frame.keyframe))
                    except Exception as exc:
                        fail(exc)

                consumer = None
                begin = monotonic_ns()
                try:
                    encoder.start()
                    if not hardware_encoder_open():
                        raise RuntimeError("Hardwareencoder nicht geöffnet")
                    started = monotonic_ns()
                    transitions.append(("start", cycle, begin, started))
                    consumer = Thread(
                        target=consume, args=(stop_consumer, frames), daemon=True
                    )
                    consumer.start()
                    wait(10)
                finally:
                    stop_consumer.set()
                    if consumer is not None:
                        consumer.join(timeout=1)
                    begin = monotonic_ns()
                    encoder.stop()
                    if hardware_encoder_open():
                        raise RuntimeError("Hardwareencoder nach Stopp noch geöffnet")
                    stopped = monotonic_ns()
                    transitions.append(("stop", cycle, begin, stopped))
                check()
                if consumer is not None and consumer.is_alive():
                    raise RuntimeError("Consumer nicht beendet")
                if encoder.failed.is_set():
                    raise RuntimeError("Encoder-Ausgabefehler")
                gaps = [b[0] - a[0] for a, b in zip(frames, frames[1:])]
                if len(frames) < 240 or not frames[0][1] or min(gaps) <= 0:
                    raise RuntimeError("Ungültige Encoderausgabe")
                fps = 1e6 * len(gaps) / sum(gaps)
                if not 24.5 <= fps <= 25.5 or max(gaps) > 60000:
                    raise RuntimeError("Encoder-Zeitstempel außerhalb des Laborziels")
                print(
                    f"cycle={cycle} frames={len(frames)} fps={fps:.3f} "
                    f"max_gap_us={max(gaps)}", flush=True,
                )
            # Auch nach dem letzten Stopp weiter analysieren.
            wait(3)
            if not records or monotonic_ns() - records[-1][2] > 350_000_000:
                raise RuntimeError("Analyse am Testende nicht aktuell")
        finally:
            camera.device.post_callback = None
            shutdown.set()
            worker.join(timeout=2)
            if worker.is_alive():
                raise RuntimeError("Analysethread nicht beendet")

    if not faults.empty():
        raise RuntimeError("Hintergrundfehler") from faults.get_nowait()
    first_valid = next((i for i, row in enumerate(records) if row[3]), None)
    if first_valid is None:
        raise RuntimeError("Bewegungserkennung nie initialisiert")
    valid_period = records[first_valid:]
    if len(valid_period) < 2:
        raise RuntimeError("Zu wenige Analysen")
    # Sensor-, Empfangs- und Fertigstellungsabstände getrennt bewerten.
    timing_failed = False
    for index, name in enumerate(("received", "sensor", "completed")):
        gaps = [
            (b[index] - a[index]) / 1e6
            for a, b in zip(valid_period, valid_period[1:])
        ]
        print(
            f"{name}_gap_max_ms={max(gaps):.1f} "
            f"{name}_gaps_over_350ms={sum(g > 350 for g in gaps)}",
            flush=True,
        )
        if max(gaps) > 350 or min(gaps) <= 0:
            timing_failed = True
    for kind, cycle, begin, end in transitions:
        during = sum(begin <= row[2] <= end for row in valid_period)
        print(
            f"cycle={cycle} encoder_{kind}_ms={(end-begin)/1e6:.1f} "
            f"analyses_during={during}", flush=True,
        )
        if kind == "stop" and end - begin > 350_000_000 and during == 0:
            timing_failed = True
    invalid = sum(not row[3] for row in valid_period)
    active = sum(row[4] for row in valid_period)
    print(
        f"samples={len(records)} valid_after_warmup={len(valid_period)-invalid} "
        f"invalid_after_warmup={invalid} motion_active={active}", flush=True,
    )
    if invalid or timing_failed:
        raise RuntimeError("Kontinuierliche Analyse nicht nachgewiesen")
    print("Paralleltest abgeschlossen; keine Betriebsfreigabe.")


if __name__ == "__main__":
    main()
