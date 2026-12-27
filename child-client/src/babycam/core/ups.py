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


def measure():
    with open(DEVICE, "rb", buffering=0) as bus:
        fd = bus.fileno()
        fcntl.ioctl(fd, I2C_SLAVE, ADDRESS)
        # Nur kontinuierliche Busmessung. Keine Konfigurationsregister verändern.
        config = read_word(fd, 0)
        if config & 7 not in (6, 7):
            raise ValueError("Keine kontinuierliche Messung")
        raw = read_word(fd, 2)
        if raw & 7 != 2:
            raise ValueError("Messung nicht bereit oder Überlauf")
        mv = (raw >> 3) * 4
        estimate(mv)
        if config & 7 != 7:
            return mv, None
        # R20 und R21 parallel ergeben 50 mΩ. Ein Schritt entspricht 0,2 mA.
        word = read_word(fd, 1)
        shunt = word - 65536 if word >= 32768 else word
        limit = 4000 << ((config >> 11) & 3)
        return mv, shunt if abs(shunt) < limit else None


def supply(shunt):
    # Positiv bedeutet Entladung. Totband und Übergangsbereich gegen Messrauschen.
    if type(shunt) is not int or abs(shunt) >= 32000:
        return None, None
    if shunt >= 250:
        return False, False
    if shunt <= -250:
        return True, True
    if abs(shunt) <= 100:
        return True, False
    return None, None


def critical(mv, shunt):
    return mv is not None and estimate(mv) < 10 and supply(shunt)[0] is False


def confirm():
    # Direkte Nachmessungen ohne Vertrauen in die vom Messdienst abgelegten Dateien.
    for index in range(3):
        if index:
            sleep(INTERVAL)
        start = monotonic()
        try:
            mv, shunt = measure()
            if monotonic() - start >= INTERVAL or not critical(mv, shunt):
                logging.warning("Abschaltung verworfen mv=%s shunt=%s", mv, shunt)
                return 1
        except (ValueError, OSError):
            logging.warning("Abschaltung wegen Messfehler verworfen")
            return 1
    logging.warning("Akku unter 10 Prozent und Entladung bestätigt, fahre herunter")
    return 0


def estimate(mv):
    # Vorläufiges 1S-Labormodell, ausdrücklich keine Schutzschwellen.
    if type(mv) is not int or not 2500 <= mv <= 4300:
        raise ValueError("Unplausible Packspannung")
    return min(100, max(0, (mv - 3000 + 6) // 12))


def publish(path, at, mv, shunt=None):
    tmp = path.with_suffix(".tmp")
    data = {"at": at, "mv": mv, "shunt": shunt}
    tmp.write_text(json.dumps(data, allow_nan=False), encoding="ascii")
    tmp.chmod(0o640)
    tmp.replace(path)


def battery(path=STATE, clock=monotonic):
    external = charging = percent = None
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
            external, charging = supply(record.get("shunt"))
    except (OSError, KeyError, TypeError, ValueError, OverflowError):
        pass
    return dict(
        percent=percent,
        measurement_valid=percent is not None,
        external_power=external,
        charging=charging,
    )


def filtered(history, raw):
    if raw is None:
        history.clear()
        return None
    history.append(raw)
    return median_low(history)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()
    if args.confirm:
        return confirm()
    history = deque(maxlen=3)
    previous = object()
    count = 0
    last = None
    while True:
        at = monotonic()
        try:
            raw, shunt = measure()
        except (ValueError, OSError):
            raw = shunt = None
        if monotonic() - at >= INTERVAL:
            raw = shunt = None
        if last is None or at - last > 2 * INTERVAL or raw is None:
            history.clear()
            count = 0
        last = at
        mv = filtered(history, raw)
        percent = estimate(mv) if mv is not None else None
        external, charging = supply(shunt)
        ma = shunt / 5 if shunt is not None else None
        line = (
            f"UPS mv={mv} percent={percent} valid={mv is not None} "
            f"mA={ma} external_power={external} charging={charging}"
        )
        if args.once:
            print(line)
            return int(mv is None)
        publish(STATE, at, mv, shunt)
        current = percent, external, charging
        if previous != current:
            logging.info(line)
            previous = current
        count = count + 1 if critical(raw, shunt) else 0
        if count >= 3:
            logging.warning("Akku unter 10 Prozent, fordere Nachmessung an")
            STATE.with_name("critical").write_bytes(b"check")
            count = 0
        sleep(INTERVAL)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
