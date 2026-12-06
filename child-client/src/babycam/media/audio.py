"""ALSA-Laborquelle mit begrenzten PCM-Blöcken, ohne Speicherung."""

import os
import re
import select
import subprocess
from time import monotonic

import numpy as np

BLOCK_FRAMES = 960
BLOCK_BYTES = BLOCK_FRAMES * 2 * 4


def decode_stereo(data, channel=0):
    if len(data) != BLOCK_BYTES or channel not in (0, 1):
        raise ValueError("Ungültiger Stereo-PCM-Block")
    stereo = np.frombuffer(data, dtype="<i4").reshape(BLOCK_FRAMES, 2)
    return stereo[:, channel].copy()


class AlsaCapture:
    """Nur direkte ALSA-Hardwareaufnahme, keine automatische Konvertierung."""

    def __init__(self, device, channel=0, *, buffer_ms=80):
        if type(buffer_ms) is not int or buffer_ms not in (80, 160, 240):
            raise ValueError("ALSA-Laborpuffer muss 80, 160 oder 240 ms betragen")
        if not re.fullmatch(r"hw:(?:CARD=)?[A-Za-z0-9_]+,(?:DEV=)?[0-9]+", device):
            raise ValueError("Explizites ALSA-hw-Gerät erforderlich")
        if channel not in (0, 1):
            raise ValueError("Kanal muss 0 oder 1 sein")
        self.buffer_ms = buffer_ms
        self.device = device
        self.channel = channel
        self._process = None

    def __enter__(self):
        if self._process is not None:
            raise RuntimeError("Audioquelle bereits geöffnet")
        self._process = subprocess.Popen(
            [
                "arecord",
                "-q",
                "--fatal-errors",
                "-D",
                self.device,
                "-t",
                "raw",
                "-f",
                "S32_LE",
                "-c",
                "2",
                "-r",
                "48000",
                "--period-size=960",
                f"--buffer-size={self.buffer_ms * 48}",
                "-",
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            bufsize=0,
        )
        return self

    def read(self, timeout=1.0):
        process = self._process
        if process is None or process.stdout is None:
            raise RuntimeError("Audioquelle nicht geöffnet")
        deadline = monotonic() + timeout
        data = bytearray()
        fd = process.stdout.fileno()
        while len(data) < BLOCK_BYTES:
            remaining = deadline - monotonic()
            if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
                raise TimeoutError("Audioaufnahme liefert keine vollständigen Blöcke")
            chunk = os.read(fd, BLOCK_BYTES - len(data))
            if not chunk:
                raise RuntimeError("ALSA-Aufnahme unerwartet beendet")
            data.extend(chunk)
        return decode_stereo(data, self.channel)

    def close(self):
        process, self._process = self._process, None
        if process is None:
            return
        try:
            if process.poll() is None:
                process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=2)
        finally:
            if process.stdout is not None:
                process.stdout.close()

    def __exit__(self, *exc):
        self.close()
