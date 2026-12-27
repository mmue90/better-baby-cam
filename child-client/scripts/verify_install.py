"""Lokale Installationsprüfung ohne Kamera und Netzwerk."""

import ctypes
import os
import sys
from importlib.metadata import version
from pathlib import Path

from babycam import local_service
from babycam.core import ups
from babycam.media import runtime_encoded, standby
from babycam.media.native.encoded import bind


def main():
    expected = "0.2.1.dev4"
    build = "UPS-1"
    package = version("better-baby-cam-child")
    if package != expected:
        raise RuntimeError(f"Paketversion {package!r}, erwartet {expected}")
    for module in (local_service, runtime_encoded, standby, ups):
        path = Path(module.__file__).resolve()
        if not path.is_relative_to("/opt/babycam/venv") or path.stat().st_mode & 0o022:
            raise RuntimeError(f"Unerwarteter Installationspfad oder Schreibrechte: {path}")
    if build not in Path(local_service.__file__).read_text():
        raise RuntimeError("Dienstkennung stimmt nicht überein")
    lib = ctypes.CDLL("/opt/babycam/lib/libbabycam_gate.so")
    lib.bc_build.restype = ctypes.c_char_p
    if lib.bc_build() != build.encode():
        raise RuntimeError("Native Kennung stimmt nicht überein")
    bind(lib)
    standby.configure(lib)
    symbols = ("bc_feed_start", "bc_feed_stats", "bc_feed_stop", "bc_lane_enqueue", "bc_lane_stop")
    for symbol in symbols:
        getattr(lib, symbol)
    ctypes.CDLL("/opt/babycam/lib/push.so")
    print(f"Installation OK uid={os.geteuid()} version={package} build={build} native=OK")


if __name__ == "__main__":
    if "--service" in sys.argv and os.geteuid() == 0:
        raise RuntimeError("Dienstprüfung muss ohne root laufen")
    main()
