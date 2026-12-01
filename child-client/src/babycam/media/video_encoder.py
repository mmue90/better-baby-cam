"""H.264-Hardwareencoder mit begrenzter Ausgabequeue im RAM."""
from dataclasses import dataclass
from queue import Empty, Full, Queue
from threading import Event


@dataclass(frozen=True)
class EncodedFrame:
    data: bytes
    timestamp_us: int
    keyframe: bool


class VideoEncoder:
    def __init__(self, camera, queue_size=8):
        if queue_size < 1:
            raise ValueError("Queue muss begrenzt und positiv sein")
        self.camera = camera
        self.frames = Queue(maxsize=queue_size)
        self.failed = Event()
        self._encoder = None

    def _clear(self):
        while True:
            try:
                self.frames.get_nowait()
            except Empty:
                return

    def start(self):
        if self._encoder is not None:
            raise RuntimeError("Encoder bereits aktiv")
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
                if not self.recording or owner.failed.is_set():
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
        try:
            self.camera.device.start_encoder(encoder, QueueOutput(), name="main")
        except BaseException:
            self.failed.set()
            # Teilweise gestarteter Encoder wird durch close/stop bereinigt.
            raise

    def read(self, timeout=0.2):
        if self._encoder is None or self.failed.is_set():
            raise RuntimeError("Encoder nicht verfügbar oder Ausgabequeue überlaufen")
        frame = self.frames.get(timeout=timeout)
        if self.failed.is_set():
            raise RuntimeError("Encoder-Ausgabefehler")
        return frame

    def stop(self):
        encoder = self._encoder
        if encoder is not None:
            try:
                self.camera.device.stop_encoder(encoder)
            except BaseException:
                self.failed.set()
                raise
            finally:
                self._encoder = None
                self._clear()
