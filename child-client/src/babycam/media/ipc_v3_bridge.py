"""Thread-sichere IPC-v3-Leases mit unabhängigem Medien-Gate."""

from copy import deepcopy
from threading import Lock
from time import monotonic

from babycam.common.protocol import STATUS_MAX_AGE, TIMEOUT
from babycam.common.protocol_v3 import VERSION, effective_paths, pack_status, validate_status


class ResilientBridge:
    version = VERSION

    def __init__(self, clock=monotonic):
        self._clock = clock
        self._lock = Lock()
        self._epoch = 0
        self._connected = False
        self._expires = 0.0
        self._status = None
        self._video = False
        self._audio = False
        self._video_synced = False

    def _revoke(self):
        self._video = self._audio = False

    def connect(self):
        with self._lock:
            self._epoch += 1
            self._connected = True
            self._expires = 0.0
            self._video_synced = False
            self._revoke()
            return self._epoch

    def disconnect(self, epoch=None):
        with self._lock:
            if epoch is None or epoch == self._epoch:
                self._connected = False
                self._expires = 0.0
                self._video_synced = False
                self._revoke()

    def ack_video_off(self, epoch):
        # Nur der Video-Steuerthread nach reconcile(False) darf quittieren.
        with self._lock:
            if self._connected and epoch == self._epoch:
                self._video_synced = True

    def _eligible(self, now):
        status = self._status
        if status is None or not 0 <= now - status["published_at"] <= STATUS_MAX_AGE:
            return False, False
        video, audio = effective_paths(status, now)
        if "STARTING" in (video.state, audio.state):
            return False, False
        return video.state == "MONITORING" and self._video_synced, audio.state == "MONITORING"

    def _prune(self, now):
        video, audio = self._eligible(now)
        self._video = self._video and video
        self._audio = self._audio and audio

    def publish(self, video, audio, video_at, audio_at):
        with self._lock:
            now = self._clock()
            self._prune(now)
            status = pack_status(video, audio, video_at, audio_at, now)
            validate_status(status, now)
            self._status = status
            self._prune(now)

    def exchange(self, epoch, requested):
        with self._lock:
            now = self._clock()
            if not self._connected or epoch != self._epoch:
                raise ValueError("IPC-v3-Sitzung ungültig")
            if (
                self._status is None
                or not 0 <= now - self._status["published_at"] <= STATUS_MAX_AGE
            ):
                self._revoke()
                raise ValueError("IPC-v3-Status veraltet")
            if self._expires and now >= self._expires:
                self._revoke()
                raise ValueError("IPC-v3-Lease abgelaufen")
            # Auch intern muss die erste Anfrage beide Freigaben deaktivieren.
            if not self._expires and any(requested):
                raise ValueError("IPC-v3-Abgleich erforderlich")
            video, audio = self._eligible(now)
            self._video = requested[0] and video
            self._audio = requested[1] and audio
            self._expires = now + TIMEOUT
            return deepcopy(self._status)

    def desired(self):
        with self._lock:
            now = self._clock()
            if not self._connected:
                link = "DISCONNECTED"
            elif not self._expires:
                link = "SYNCING"
            elif now >= self._expires:
                link = "EXPIRED"
            else:
                link = "CONNECTED"
            if link != "CONNECTED":
                self._revoke()
            self._prune(now)
            return self._epoch, self._video, self._audio, link
