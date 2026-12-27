# SPDX-License-Identifier: GPL-3.0-or-later
"""Waveshare UPS HAT (D). Nur INA219 lesen, keine Lade- oder Abschaltbefehle."""

import argparse
import ctypes
import fcntl
import json
import logging
import os
import stat
from collections import deque
from pathlib import Path
from statistics import median_low
from time import monotonic, sleep

DEVICE = "/dev/i2c-1"
ADDRESS = 0x43
I2C_SLAVE = 0x0703
I2C_SMBUS = 0x0720
STATE = Path("/run/babycam-ups/sample.json")
INTERVAL = 5
MAX_AGE = 15


class WordRead(ctypes.Structure):
    """Linux i2c_smbus_ioctl_data aus linux/i2c-dev.h."""

    _fields_ = [
        ("read_write", ctypes.c_uint8),
        ("command", ctypes.c_uint8),
        ("size", ctypes.c_uint32),
        ("data", ctypes.c_void_p),
    ]


def read_word(fd, register):
    # SMBus READ / WORD_DATA. INA219 liefert das höherwertige Byte zuerst.
    data = ctypes.create_string_buffer(34)
    request = WordRead(1, register, 3, ctypes.addressof(data))
    fcntl.ioctl(fd, I2C_SMBUS, request)
    return int.from_bytes(data.raw[:2], "big")


def voltage_mv():
    with open(DEVICE, "rb", buffering=0) as bus:
        fd = bus.fileno()
        fcntl.ioctl(fd, I2C_SLAVE, ADDRESS)
        # Nur kontinuierliche Busmessung. Keine Konfigurationsregister verändern.
        if read_word(fd, 0) & 7 not in (6, 7):
            raise ValueError("Keine kontinuierliche Messung")
        raw = read_word(fd, 2)
        if raw & 7 != 2:
            raise ValueError("Messung nicht bereit oder Überlauf")
        return (raw >> 3) * 4


def estimate(mv):
    # Vorläufiges 1S-Labormodell, ausdrücklich keine Schutzschwellen.
    if type(mv) is not int or not 2500 <= mv <= 4300:
        raise ValueError("Unplausible Packspannung")
    return min(100, max(0, (mv - 3000 + 6) // 12))


def publish(path, at, mv):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"at": at, "mv": mv}, allow_nan=False), encoding="ascii")
    tmp.chmod(0o640)
    tmp.replace(path)


def battery(path=STATE, clock=monotonic):
    percent = None
    try:
        # Nur kleine reguläre Dateien akzeptieren. Niemals auf eine Pipe warten.
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError("Ungültiger Dateityp")
            raw = os.read(fd, 129)
        finally:
            os.close(fd)
        if len(raw) > 128:
            raise ValueError("Datensatz zu groß")
        record = json.loads(raw)
        at = record["at"]
        if type(at) in (float, int) and 0 <= clock() - at < MAX_AGE:
            percent = estimate(record["mv"])
    except (OSError, KeyError, TypeError, ValueError, OverflowError):
        pass
    return dict(
        percent=percent, measurement_valid=percent is not None, external_power=None, charging=None
    )


def sample(history, read=voltage_mv):
    try:
        mv = read()
        estimate(mv)
    except (ValueError, OSError):
        history.clear()
        return None
    history.append(mv)
    return median_low(history)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    history = deque(maxlen=3)
    previous = object()
    while True:
        at = monotonic()
        mv = sample(history)
        percent = estimate(mv) if mv is not None else None
        if args.once:
            print(f"UPS INA219 0x43 mv={mv} percent={percent} valid={mv is not None}")
            return int(mv is None)
        if monotonic() - at >= INTERVAL:
            history.clear()
            mv = percent = None
        publish(STATE, at, mv)
        if previous != percent:
            logging.info("ups mv=%s percent=%s valid=%s", mv, percent, mv is not None)
            previous = percent
        sleep(INTERVAL)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
