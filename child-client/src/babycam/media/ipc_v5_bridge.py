"""IPC-v5-Laborgate: unabhängige Freigaben, einmalige Encoderzyklen."""

from copy import deepcopy
from threading import Lock
from time import monotonic

from babycam.common.protocol import TIMEOUT
from babycam.common.protocol_v5 import (
    CHANNELS,
    PATHS,
    VERSION,
    StatusHistory,
    available,
    current,
    encoder_token,
    token,
    validate_status,
)
from babycam.media.runtime_transport_profile import span, timed_lock


class ComponentBridge:
    version = VERSION

    def __init__(self, clock=monotonic):
        self._clock = clock
        self.fragment_trace = None
        self.native_gate = None
        self._lock = Lock()
        self._epoch = 0
        self._connected = False
        self._expires = None
        self._status = None
        self._history = StatusHistory()
        self._granted = dict.fromkeys(CHANNELS)
        self._acked = dict.fromkeys(CHANNELS)
        # Je Kanal reicht der höchste jemals freigegebene Token, kein wachsendes Set.
        self._spent = dict.fromkeys(CHANNELS)

    def _sync_native(self):
        if self.native_gate is None:
            return
        from babycam.media.native.bindings import expiry

        for kind, token_value in self._granted.items():
            if token_value is not None:
                until = expiry(self._status, kind, self._expires)
                self.native_gate.grant(kind, self._epoch, token_value, until)

    def _revoke(self, channel):
        if self.native_gate is not None and self._granted[channel] is not None:
            self.native_gate.grant(channel, 0, None, 0)
        self._granted[channel] = self._acked[channel] = None

    def _revoke_all(self):
        for channel in CHANNELS:
            self._revoke(channel)

    def connect(self):
        with self._lock:
            self._epoch += 1
            self._connected = True
            self._expires = None
            self._revoke_all()
            return self._epoch

    def disconnect(self, epoch=None):
        with self._lock:
            if epoch is None or epoch == self._epoch:
                self._connected = False
                self._expires = None
                self._revoke_all()

    def _live(self, now):
        return self._connected and self._expires is not None and now < self._expires

    def _unused(self, channel, generation):
        spent = self._spent[channel]
        return generation is not None and (spent is None or generation > spent)

    def _off(self, channel, now):
        status = self._status
        if not available(status, channel, now):
            return False
        return status["components"][PATHS[channel][1]]["state"] == "OFF"

    def _prune(self, now):
        if not self._live(now) or not current(self._status, now):
            self._revoke_all()
            return
        for channel in CHANNELS:
            generation = encoder_token(self._status, channel)
            if not available(self._status, channel, now) or (
                self._granted[channel] is not None and self._granted[channel] != generation
            ):
                self._revoke(channel)
            if self._acked[channel] is not None and (
                self._acked[channel] != generation
                or not self._off(channel, now)
                or not self._unused(channel, generation)
            ):
                self._acked[channel] = None

    def publish(self, status):
        with self._lock:
            now = self._clock()
            self._prune(now)
            try:
                status = deepcopy(status)
                validate_status(status, now)
                self._history.update(status)
            except ValueError:
                self._status = None
                self._connected = False
                self._revoke_all()
                raise
            self._status = status
            self._prune(now)
            self._sync_native()

    def ack_off(self, epoch, channel, generation):
        """Nur aus dem Besitzerthread nach real bestätigtem Stopp aufrufen."""
        if channel not in CHANNELS:
            raise ValueError("Unbekannter Medienkanal")
        generation = token(list(generation))
        with self._lock:
            now = self._clock()
            self._prune(now)
            if (
                epoch != self._epoch
                or not self._live(now)
                or not self._off(channel, now)
                or generation != encoder_token(self._status, channel)
                or not self._unused(channel, generation)
            ):
                return False
            self._acked[channel] = generation
            return True

    def _permit_requests(self, now):
        return True

    def exchange(self, epoch, requested):
        with self._lock:
            now = self._clock()
            if not self._connected or epoch != self._epoch:
                raise ValueError("IPC-v5-Sitzung ungültig")
            self._prune(now)
            if not current(self._status, now):
                self._revoke_all()
                raise ValueError("IPC-v5-Status veraltet")
            if self._expires is not None and now >= self._expires:
                raise ValueError("IPC-v5-Lease abgelaufen")
            try:
                if not isinstance(requested, tuple) or len(requested) != 2:
                    raise ValueError("Ungültige IPC-v5-Freigaben")
                for value in requested:
                    if value is not None:
                        if not isinstance(value, tuple):
                            raise ValueError("Ungültige IPC-v5-Freigabe")
                        token(list(value))
            except ValueError:
                self._revoke_all()
                self._connected = False
                raise
            if self._expires is None and requested != (None, None):
                raise ValueError("IPC-v5-Erstabgleich erforderlich")
            if not self._permit_requests(now):
                requested = (None, None)
            for channel, value in zip(CHANNELS, requested, strict=True):
                if value is None:
                    # Eine noch ungenutzte OFF-Quittierung muss zum Core gelangen.
                    if self._granted[channel] is not None:
                        self._revoke(channel)
                elif not available(self._status, channel, now) or value != encoder_token(
                    self._status, channel
                ):
                    self._revoke(channel)
                elif value == self._granted[channel]:
                    continue
                elif (
                    self._off(channel, now)
                    and value == self._acked[channel]
                    and self._unused(channel, value)
                ):
                    self._granted[channel] = self._spent[channel] = value
                    self._acked[channel] = None
                    if self.fragment_trace is not None:
                        self.fragment_trace.mark(channel + "_grant")
                else:
                    self._revoke(channel)
            self._expires = now + TIMEOUT
            self._sync_native()
            return self._response()

    def _response(self):
        result = deepcopy(self._status)
        result["epoch"] = self._epoch
        for key, values in (("granted", self._granted), ("off_ready", self._acked)):
            result[key] = {
                name: None if value is None else list(value) for name, value in values.items()
            }
        return result

    def authorization(self, channel):
        if channel not in CHANNELS:
            raise ValueError("Unbekannter Medienkanal")
        # Auch eine zwischen zwei Polls erteilte und widerrufene Freigabe verbraucht den Token.
        with timed_lock(self._lock, "bridge_authorization_lock"):
            with span("bridge_prune"):
                self._prune(self._clock())
            return self._epoch, self._granted[channel], self._spent[channel]

    def video_authorization(self):
        return self.authorization("video")

    def desired(self):
        with self._lock:
            now = self._clock()
            self._prune(now)
            if not self._connected:
                link = "DISCONNECTED"
            elif self._expires is None:
                link = "SYNCING"
            elif now >= self._expires:
                link = "EXPIRED"
            else:
                link = "CONNECTED"
            return self._epoch, self._granted["video"], self._granted["audio"], link
