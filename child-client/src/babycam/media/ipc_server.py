"""Lokaler IPC-Server; Hardwaresteuerung bleibt im Medien-Hauptthread."""

import asyncio
import logging
import os
import socket
import stat
import struct
from pathlib import Path
from threading import Event, Lock, Thread
from time import monotonic

from babycam.common.ipc import encode_message, read_message
from babycam.common.protocol import STATUS_MAX_AGE, TIMEOUT, VERSION, validate_request

LOG = logging.getLogger(__name__)


class MediaBridge:
    def __init__(self, clock=monotonic):
        self._clock = clock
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
            self._requested = requested and status["state"] == "MONITORING"
            self._expires = now + TIMEOUT
            return dict(status)

    def desired(self):
        with self._lock:
            now = self._clock()
            if now >= self._expires:
                self._requested = False
            return self._epoch, (
                self._connected and self._requested and self._status is not None
                and self._status["state"] == "MONITORING"
                and now - self._status["published_at"] <= STATUS_MAX_AGE
            )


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
            _, uid, _ = struct.unpack("3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            if uid != os.getuid() or self._active:
                return
            self._active = True
            epoch = self.bridge.connect()
            sequence = 1
            while not self._stop.is_set():
                message = await read_message(reader, TIMEOUT)
                requested = validate_request(message, sequence)
                status = self.bridge.exchange(epoch, requested)
                writer.write(encode_message({
                    "version": VERSION, "type": "status", "request_id": sequence, "status": status,
                }))
                await asyncio.wait_for(writer.drain(), TIMEOUT)
                sequence += 1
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
            parent = self.path.parent.lstat()
            if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.getuid() or parent.st_mode & 0o077:
                raise PermissionError("IPC-Verzeichnis muss privat und im eigenen Besitz sein")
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
            self._ready.set()

    def start(self):
        if self._thread is not None:
            raise RuntimeError("IPC-Server nicht erneut startbar")
        self._thread = Thread(target=self._run, name="babycam-ipc", daemon=True)
        self._thread.start()
        if not self._ready.wait(TIMEOUT) or self.failed.is_set():
            raise RuntimeError("IPC-Server nicht gestartet")

    def close(self):
        self._stop.set()
        self.bridge.disconnect()
        if self._thread is not None:
            self._thread.join(timeout=TIMEOUT)
            if self._thread.is_alive():
                raise RuntimeError("IPC-Server nicht beendet")
