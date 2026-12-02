"""H.264-Hardwareencoder mit begrenzter Ausgabequeue im RAM."""
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from queue import Empty, Full, Queue
from threading import Event


@dataclass(frozen=True)
class EncodedFrame:
    data: bytes
    timestamp_us: int
    keyframe: bool


class VideoEncoder:
    def __init__(self, camera, queue_size=8, *, detach_before_stop=True):
        if queue_size < 1:
            raise ValueError("Queue muss begrenzt und positiv sein")
        self.camera = camera
        self.frames = Queue(maxsize=queue_size)
        self.failed = Event()
        self._encoder = None
        self._accepting = Event()
        self._broken = False
        self._detach_before_stop = detach_before_stop

    def _validated_registry(self):
        # Nur die auf Zielhardware geprüfte Picamera2-Version zulassen.
        try:
            installed = version("picamera2")
        except PackageNotFoundError as exc:
            raise RuntimeError("Picamera2-Version nicht ermittelbar") from exc
        if installed != "0.3.39":
            raise RuntimeError(f"Detach für Picamera2 {installed} nicht validiert")
        device = self.camera.device
        registered = device.encoders
        if not isinstance(registered, set) or registered is not device.encoders:
            raise RuntimeError("Picamera2-Encoderregistry inkompatibel")
        return registered

    def _clear(self):
        while True:
            try:
                self.frames.get_nowait()
            except Empty:
                return

    def start(self):
        if self._broken:
            raise RuntimeError("Encoderfehler: Medienprozess neu starten")
        if self._encoder is not None:
            raise RuntimeError("Encoder bereits aktiv")
        if self._detach_before_stop:
            self._validated_registry()
        from picamera2.encoders import H264Encoder
        from picamera2.outputs import Output

        self._clear()
        self.failed.clear()
        owner = self

        class QueueOutput(Output):
            def outputframe(
                self, frame, keyframe=True, timestamp=None, packet=None, audio=False
            ):
                # Callback niemals blockieren; Überlauf ist ein Sitzungsfehler.
                if not self.recording or not owner._accepting.is_set() or owner.failed.is_set():
                    return
                try:
                    if audio or timestamp is None or len(frame) > 2 * 1024 * 1024:
                        raise ValueError("Ungültiger Encoderframe")
                    owner.frames.put_nowait(
                        EncodedFrame(bytes(frame), int(timestamp), bool(keyframe))
                    )
                except (Full, ValueError, TypeError):
                    owner.failed.set()

        encoder = H264Encoder(
            bitrate=3000000, repeat=True, iperiod=25, profile="baseline"
        )
        self._encoder = encoder
        self._accepting.set()
        try:
            self.camera.device.start_encoder(encoder, QueueOutput(), name="main")
        except BaseException:
            self.failed.set()
            self._accepting.clear()
            self._broken = True
            # Teilweise gestarteter Encoder wird durch close/stop bereinigt.
            raise

    def read(self, timeout=0.2):
        if not self._accepting.is_set() or self.failed.is_set():
            raise RuntimeError("Encoder nicht verfügbar oder Ausgabequeue überlaufen")
        frame = self.frames.get(timeout=timeout)
        if not self._accepting.is_set() or self.failed.is_set():
            raise RuntimeError("Encoder-Ausgabefehler oder Stopp")
        return frame

    def stop(self):
        # Steuerthread: Consumer vorher beenden; keine Medien mehr annehmen.
        self._accepting.clear()
        encoder = self._encoder
        if encoder is None:
            return
        try:
            if self._detach_before_stop:
                registered = self._validated_registry()
                # Kamera nicht während der V4L2-Bereinigung sperren.
                with self.camera.device.lock:
                    if encoder not in registered:
                        raise RuntimeError("Encoder nicht in Kamera registriert")
                    registered.remove(encoder)
                encoder.stop()
                if encoder.running:
                    raise RuntimeError("Encoder nach Stopp noch aktiv")
            else:
                # Ausschließlich Vergleichsmessung im Labor.
                self.camera.device.stop_encoder(encoder)
        except BaseException:
            self.failed.set()
            self._broken = True
            raise
        else:
            self._encoder = None
        finally:
            self._clear()
