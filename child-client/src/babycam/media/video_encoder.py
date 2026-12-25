"""H.264-Hardwareencoder mit begrenzter Ausgabequeue im RAM."""

import os
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from queue import Empty, Full, Queue
from threading import Event

from babycam.media.d10b_clock import SensorTimestampMatcher, TimingError


def video_bitrate():
    value = os.getenv("BABYCAM_VIDEO_BPS", "3000000")
    if value not in ("3000000", "2000000", "1500000"):
        raise ValueError("Ungültiges Videoprofil")
    return int(value)


@dataclass(frozen=True)
class EncodedFrame:
    data: bytes
    timestamp_us: int
    keyframe: bool
    sensor_timestamp_ns: int | None = None


class VideoEncoder:
    def __init__(
        self,
        camera,
        queue_size=8,
        *,
        detach_before_stop=True,
        trace_sensor_timestamps=False,
        profile="baseline",
        keyframe_interval=25,
    ):
        if queue_size < 1:
            raise ValueError("Queue muss begrenzt und positiv sein")
        if profile not in ("baseline", "constrained baseline"):
            raise ValueError("Nicht freigegebenes H.264-Profil")
        if type(keyframe_interval) is not int or not 1 <= keyframe_interval <= 25:
            raise ValueError("Ungültiges Schlüsselbildintervall")
        self.profile = profile
        self.keyframe_interval = keyframe_interval
        self.camera = camera
        self.frames = Queue(maxsize=queue_size)
        self.failed = Event()
        self._encoder = None
        self._detached = False
        self._accepting = Event()
        self._broken = False
        self._detach_before_stop = detach_before_stop
        self._trace_sensor_timestamps = trace_sensor_timestamps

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
        if self._detach_before_stop or self._trace_sensor_timestamps:
            self._validated_registry()
        from picamera2.encoders import H264Encoder
        from picamera2.outputs import Output

        self._clear()
        self.failed.clear()
        owner = self
        matcher = SensorTimestampMatcher() if self._trace_sensor_timestamps else None

        class QueueOutput(Output):
            def outputframe(self, frame, keyframe=True, timestamp=None, packet=None, audio=False):
                # Callback niemals blockieren; Überlauf ist ein Sitzungsfehler.
                if not self.recording or not owner._accepting.is_set() or owner.failed.is_set():
                    return
                try:
                    if audio or timestamp is None or len(frame) > 2 * 1024 * 1024:
                        raise ValueError("Ungültiger Encoderframe")
                    sensor_ns = matcher.take(int(timestamp)) if matcher is not None else None
                    owner.frames.put_nowait(
                        EncodedFrame(bytes(frame), int(timestamp), bool(keyframe), sensor_ns)
                    )
                except (Full, ValueError, TypeError, TimingError):
                    owner.failed.set()

        encoder_type = H264Encoder
        if matcher is not None:
            # Nur der lokale Zeitdiagnose-Lauf nutzt den versionsgebundenen Hook.
            # Die native Zeitstempelerzeugung selbst bleibt unverändert.
            class TracedEncoder(H264Encoder):
                def _timestamp(self, request):
                    pts = super()._timestamp(request)
                    try:
                        matcher.record(pts, int(request.get_metadata()["SensorTimestamp"]))
                    except Exception:
                        # Keine Exception aus dem nativen Kamera-Callback propagieren.
                        owner.failed.set()
                    return pts

            encoder_type = TracedEncoder
        encoder = encoder_type(
            bitrate=video_bitrate(),
            repeat=True,
            iperiod=self.keyframe_interval,
            profile=self.profile,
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

    def request_idr(self):
        # Auf Geräten ohne explizite Anforderung bleibt der nächste periodische IDR.
        if not self._accepting.is_set() or self.failed.is_set():
            return False
        # Picamera2 0.3.39 löst den V4L2-Befehl beim nächsten Encoderauftrag aus.
        for method in ("force_key_frame", "request_key_frame"):
            request = getattr(self._encoder, method, None)
            if callable(request):
                return request() is not False
        return False

    def read(self, timeout=0.2):
        if not self._accepting.is_set() or self.failed.is_set():
            raise RuntimeError("Encoder nicht verfügbar oder Ausgabequeue überlaufen")
        frame = self.frames.get(timeout=timeout)
        if not self._accepting.is_set() or self.failed.is_set():
            raise RuntimeError("Encoder-Ausgabefehler oder Stopp")
        return frame

    def detach(self):
        # Nur im Kamera-Besitzerthread. Danach keine Kameraoperation im Cleanup.
        encoder = self._encoder
        if not self._detach_before_stop or encoder is None:
            return False
        self._accepting.clear()
        registered = self._validated_registry()
        with self.camera.device.lock:
            if encoder not in registered:
                raise RuntimeError("Encoder nicht in Kamera registriert")
            registered.remove(encoder)
        self._detached = True
        return True

    def stop(self):
        # Steuerthread: Consumer vorher beenden; keine Medien mehr annehmen.
        self._accepting.clear()
        encoder = self._encoder
        if encoder is None:
            return
        try:
            if self._detach_before_stop:
                if not self._detached:
                    self.detach()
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
            self._detached = False
        finally:
            self._clear()
