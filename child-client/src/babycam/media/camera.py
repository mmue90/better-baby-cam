"""Exklusiver Kamerazugriff; Aufrufe erfolgen im selben Steuerthread."""

from dataclasses import dataclass
from time import monotonic_ns

import numpy as np

from babycam.common.video_format import (
    FRAME_DURATION_US,
    LORES_SIZE,
    SENSOR_CROP,
    VIDEO_SIZE,
)


def copy_luma(request):
    """Nur den vollständigen Y-Kanal kopieren, ohne Chroma oder Zeilenpadding."""
    pixels = request.make_array("lores")
    width, height = LORES_SIZE
    if (
        pixels.ndim != 2
        or pixels.dtype != np.uint8
        or pixels.shape[0] != height * 3 // 2
        or pixels.shape[1] < width
    ):
        raise RuntimeError("Ungültiges Lores-YUV420-Format")
    return pixels[:height, :width].copy()


@dataclass(frozen=True)
class LumaFrame:
    pixels: object
    sensor_timestamp_ns: int
    received_ns: int


class Camera:
    def __init__(self, factory=None):
        self._factory = factory
        self._camera = None
        self._last_sensor_ns = -1
        self.cleanup_safe = True

    def start(self):
        if self._camera is not None:
            raise RuntimeError("Kamera bereits geöffnet")
        factory = self._factory
        if factory is None:
            from picamera2 import Picamera2

            factory = Picamera2
        self.cleanup_safe = False
        camera = factory()
        try:
            config = camera.create_video_configuration(
                main={"size": VIDEO_SIZE, "format": "YUV420"},
                lores={"size": LORES_SIZE, "format": "YUV420"},
                sensor={"output_size": VIDEO_SIZE, "bit_depth": 10},
                controls={
                    "FrameDurationLimits": (FRAME_DURATION_US, FRAME_DURATION_US),
                    "ScalerCrop": SENSOR_CROP,
                },
                buffer_count=4,
            )
            camera.configure(config)
            camera.start()
        except BaseException:
            camera.close()
            self.cleanup_safe = True
            raise
        self._camera = camera
        self._last_sensor_ns = -1

    @property
    def device(self):
        if self._camera is None:
            raise RuntimeError("Kamera nicht gestartet")
        return self._camera

    def capture_luma(self):
        # Metadaten und Bild aus derselben Anfrage; Kopie vor Freigabe.
        request = self.device.capture_request()
        try:
            timestamp = int(request.get_metadata()["SensorTimestamp"])
            if timestamp <= self._last_sensor_ns:
                raise RuntimeError("Kein neuer Kameraframe")
            pixels = copy_luma(request)
            self._last_sensor_ns = timestamp
            return LumaFrame(pixels, timestamp, monotonic_ns())
        finally:
            request.release()

    def close(self):
        camera = self._camera
        self._camera = None
        if camera is not None:
            try:
                camera.stop()
            finally:
                camera.close()
            self.cleanup_safe = True

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *exc):
        self.close()
