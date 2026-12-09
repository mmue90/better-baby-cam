"""Lokaler IPC-Server; Hardwaresteuerung bleibt im Medien-Hauptthread."""

import asyncio
import logging
import socket
import stat
from pathlib import Path
from threading import Event, Lock, Thread
from time import monotonic

from babycam.common.ipc import (
    encode_message,
    read_message,
    require_same_uid,
    validate_socket_parent,
)
from babycam.common.protocol import AV_VERSION, STATUS_MAX_AGE, TIMEOUT, VERSION, validate_request
from babycam.common.protocol_v3 import VERSION as RESILIENT_VERSION
from babycam.common.protocol_v3 import validate_request as validate_v3_request
from babycam.common.protocol_v4 import VERSION as RECOVERY_VERSION
from babycam.common.protocol_v4 import validate_request as validate_v4_request
from babycam.common.protocol_v5 import VERSION as COMPONENT_VERSION
from babycam.common.protocol_v5 import validate_request as validate_v5_request

LOG = logging.getLogger(__name__)


class MediaBridge:
    def __init__(self, clock=monotonic, *, version=VERSION):
        self._clock = clock
        self.version = version
        self._lock = Lock()
        self._epoch = 0
        self._connected = False
        self._requested = False
        self._expires = 0.0
        self._status = None

    def publish(self, snapshot):
        with self._lock:
            self._status = {
                "published_at": self._clock(),
                "state": snapshot.state,
                "reason": snapshot.reason,
                "motion_active": snapshot.motion_active,
                "last_motion_at": snapshot.last_motion_at,
                "samples": snapshot.samples,
                "max_gap": snapshot.max_gap,
                "encoder_state": snapshot.encoder_state,
                "encoder_cycles": snapshot.encoder_cycles,
                "encoder_frames": snapshot.encoder_frames,
            }
            if self.version == AV_VERSION:
                if not snapshot.audio_required:
                    raise ValueError("Audioüberwachung für IPC v2 erforderlich")
                self._status.update(
                    audio_initialized=snapshot.audio_initialized,
                    sound_active=snapshot.sound_active,
                    last_sound_at=snapshot.last_sound_at,
                    audio_age=snapshot.audio_age,
                    audio_blocks=snapshot.audio_blocks,
                    audio_max_gap=snapshot.audio_max_gap,
                    audio_clipped=snapshot.audio_clipped,
                )

    def connect(self):
        with self._lock:
            self._epoch += 1
            self._connected = True
            self._requested = False
            self._expires = 0.0
            return self._epoch

    def disconnect(self, epoch=None):
        with self._lock:
            if epoch is None or epoch == self._epoch:
                self._connected = False
                self._requested = False
                self._expires = 0.0

    def _healthy(self, status, now):
        return status["state"] == "MONITORING" and (
            self.version != AV_VERSION
            or (
                status["audio_initialized"]
                and status["audio_age"] is not None
                and status["audio_age"] + now - status["published_at"] <= 1
            )
        )

    def exchange(self, epoch, requested):
        with self._lock:
            now = self._clock()
            if not self._connected or epoch != self._epoch:
                raise ValueError("IPC-Sitzung ungültig")
            status = self._status
            if status is None or now - status["published_at"] > STATUS_MAX_AGE:
                self._requested = False
                raise ValueError("Medienstatus nicht aktuell")
            # Eine abgelaufene Freigabe darf nicht innerhalb derselben Sitzung aufleben.
            if self._expires and now >= self._expires:
                self._requested = False
                raise ValueError("IPC-Freigabe abgelaufen")
            self._requested = requested and self._healthy(status, now)
            self._expires = now + TIMEOUT
            return dict(status)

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
                self._requested = False
            requested = (
                link == "CONNECTED"
                and self._requested
                and self._status is not None
                and self._healthy(self._status, now)
                and now - self._status["published_at"] <= STATUS_MAX_AGE
            )
            return self._epoch, requested, link


class IpcServer:
    def __init__(self, path, bridge):
        self.path = Path(path)
        self.bridge = bridge
        self.failed = Event()
        self._ready = Event()
        self._stop = Event()
        self._thread = None
        self._active = False

    async def _handle(self, reader, writer):
        epoch = None
        try:
            peer = writer.get_extra_info("socket")
            require_same_uid(peer)
            if self._active:
                return
            self._active = True
            epoch = self.bridge.connect()
            sequence = 1
            while not self._stop.is_set():
                message = await read_message(reader, TIMEOUT)
                if self.bridge.version == COMPONENT_VERSION:
                    requested = validate_v5_request(message, sequence)
                elif self.bridge.version == RECOVERY_VERSION:
                    requested = validate_v4_request(message, sequence)
                elif self.bridge.version == RESILIENT_VERSION:
                    requested = validate_v3_request(message, sequence)
                else:
                    requested = validate_request(message, sequence, version=self.bridge.version)
                status = self.bridge.exchange(epoch, requested)
                writer.write(
                    encode_message(
                        {
                            "version": self.bridge.version,
                            "type": "status",
                            "request_id": sequence,
                            "status": status,
                        }
                    )
                )
                await asyncio.wait_for(writer.drain(), TIMEOUT)
                sequence += 1
                await asyncio.sleep(0.02)
        except (OSError, EOFError, ValueError, TimeoutError, RecursionError):
            # Keine empfangenen Inhalte protokollieren.
            pass
        finally:
            if epoch is not None:
                self.bridge.disconnect(epoch)
                self._active = False
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), 0.5)
            except (OSError, TimeoutError):
                pass

    async def _serve(self, listener):
        server = await asyncio.start_unix_server(self._handle, sock=listener, backlog=4)
        async with server:
            self._ready.set()
            while not self._stop.is_set():
                await asyncio.sleep(0.05)

    def _run(self):
        listener = None
        identity = None
        try:
            # Labor: privates, bereits angelegtes Verzeichnis des Dienstbenutzers.
            validate_socket_parent(self.path)
            listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            listener.bind(str(self.path))  # Vorhandene Pfade niemals automatisch löschen.
            info = self.path.lstat()
            identity = (info.st_dev, info.st_ino)
            self.path.chmod(0o600)
            listener.listen(4)
            asyncio.run(self._serve(listener))
        except Exception:
            self.failed.set()
            LOG.exception("IPC-Server fehlgeschlagen")
        finally:
            self.bridge.disconnect()
            if listener is not None:
                listener.close()
            if identity is not None:
                try:
                    info = self.path.lstat()
                    if (info.st_dev, info.st_ino) == identity and stat.S_ISSOCK(info.st_mode):
                        self.path.unlink()
                except FileNotFoundError:
                    pass
                except OSError:
                    self.failed.set()
                    LOG.exception("IPC-Socket konnte nicht freigegeben werden")
            self._ready.set()

    def start(self):
        if self._thread is not None:
            raise RuntimeError("IPC-Server nicht erneut startbar")
        self._thread = Thread(target=self._run, name="babycam-ipc", daemon=True)
        self._thread.start()
        if not self._ready.wait(TIMEOUT) or self.failed.is_set():
            raise RuntimeError("IPC-Server nicht gestartet")

    def revoke(self):
        self._stop.set()
        self.bridge.disconnect()

    def close(self):
        self.revoke()
        if self._thread is not None:
            self._thread.join(timeout=TIMEOUT)
            if self._thread.is_alive():
                raise RuntimeError("IPC-Server nicht beendet")
