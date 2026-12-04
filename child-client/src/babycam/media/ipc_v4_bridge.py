"""Generationsgebundene Freigaben; Wiederanlauf eines Pfads widerruft nur diesen."""

from copy import deepcopy

from babycam.common.protocol import STATUS_MAX_AGE, TIMEOUT
from babycam.common.protocol_v3 import path_fresh
from babycam.common.protocol_v4 import VERSION, pack_status, validate_status
from babycam.media.ipc_v3_bridge import ResilientBridge


class RecoveryBridge(ResilientBridge):
    version = VERSION

    def _generation(self, name):
        return None if self._status is None else self._status[name]["generation"]

    def _eligible(self, now):
        status = self._status
        if status is None or not 0 <= now - status["published_at"] <= STATUS_MAX_AGE:
            return False, False
        if any(status[name]["state"] == "STARTING" for name in ("video", "audio")):
            return False, False
        return (
            self._video_synced and path_fresh(status["video"], now, video=True),
            path_fresh(status["audio"], now, video=False),
        )

    def publish(self, video, audio):
        with self._lock:
            now = self._clock()
            self._prune(now)
            status = validate_status(pack_status(video, audio, now), now)
            if self._generation("video") != video.generation:
                self._video = self._video_synced = False
            if self._generation("audio") != audio.generation:
                self._audio = False
            self._status = status
            self._prune(now)

    def exchange(self, epoch, requested):
        with self._lock:
            now = self._clock()
            if not self._connected or epoch != self._epoch:
                raise ValueError("IPC-v4-Sitzung ungültig")
            if (
                self._status is None
                or not 0 <= now - self._status["published_at"] <= STATUS_MAX_AGE
            ):
                self._revoke()
                raise ValueError("IPC-v4-Status veraltet")
            if self._expires and now >= self._expires:
                self._revoke()
                raise ValueError("IPC-v4-Lease abgelaufen")
            if not self._expires and requested != ((None, False), (None, False)):
                raise ValueError("IPC-v4-Abgleich erforderlich")
            video, audio = self._eligible(now)
            self._video = video and requested[0] == (self._generation("video"), True)
            self._audio = audio and requested[1] == (self._generation("audio"), True)
            self._expires = now + TIMEOUT
            return deepcopy(self._status)

    def ack_video_off(self, epoch, generation):
        with self._lock:
            if (
                self._connected
                and epoch == self._epoch
                and generation == self._generation("video")
            ):
                self._video_synced = True

    def _desired_locked(self, now):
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

    def desired(self):
        with self._lock:
            return self._desired_locked(self._clock())

    def desired_video(self, generation):
        with self._lock:
            epoch, video, audio, link = self._desired_locked(self._clock())
            matches = generation == self._generation("video")
            # Der Token ändert sich auch, wenn die neue Generation erst publiziert wird.
            return (epoch, generation if matches else 0), video and matches, audio, link


class VideoGenerationGate:
    def __init__(self, bridge, generation):
        self.bridge = bridge
        self.generation = generation

    def desired(self):
        return self.bridge.desired_video(self.generation)

    def ack_video_off(self, token):
        epoch, generation = token
        if generation == self.generation:
            self.bridge.ack_video_off(epoch, generation)
