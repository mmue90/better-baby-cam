#!/usr/bin/env bash
# Grundinstallation für den Labor-Kinderclient; keine Dienstaktivierung.
set -Eeuo pipefail
umask 022
trap 'printf "Installation fehlgeschlagen (Zeile %s).\n" "$LINENO" >&2' ERR
if [[ $EUID -ne 0 ]]; then
    echo "Bitte mit sudo bash ausführen." >&2
    exit 1
fi
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
source /etc/os-release
if [[ "${VERSION_CODENAME:-}" != trixie || "$(dpkg --print-architecture)" != arm64 ]] || ! grep -qi 'Raspberry Pi' /proc/device-tree/model; then
    echo "Erwartet: Raspberry Pi OS Lite arm64/Trixie auf einem Raspberry Pi." >&2
    exit 1
fi
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends \
    build-essential cmake pkg-config libasound2-dev libgstreamer1.0-dev libgstreamer-plugins-base1.0-dev iproute2 iw \
    git python3 python3-venv python3-setuptools python3-wheel python3-yaml \
    python3-numpy python3-picamera2 python3-gi python3-cryptography \
    python3-gst-1.0 gir1.2-gst-plugins-bad-1.0 \
    rpicam-apps-lite alsa-utils i2c-tools \
    gstreamer1.0-tools gstreamer1.0-plugins-base \
    gstreamer1.0-plugins-good gstreamer1.0-plugins-bad \
    gstreamer1.0-nice avahi-daemon
# Native Bibliotheken ausschließlich bei Installation und Update bauen.
build="$(mktemp -d)"
trap 'rm -rf -- "$build"' EXIT
bash "$root/scripts/build_native.sh" "$build/gate" ON
bash "$root/scripts/build_d10c_push.sh" "$build/push.so"
python3 -I -c 'import ctypes, sys
for path in sys.argv[1:]:
    ctypes.CDLL(path)' "$build/gate/libbabycam_gate.so" "$build/push.so"
# Code aus dem aktuellen Checkout übernehmen; keine Zugangsdaten kopieren.
install -d -m 0755 /opt/babycam
python3 -m venv --system-site-packages /opt/babycam/venv
/opt/babycam/venv/bin/python -m pip install --force-reinstall --no-cache-dir --no-build-isolation --no-deps "$root"
/opt/babycam/venv/bin/python -m pip install --only-binary=:all: --no-deps websockets==15.0.1
install -d -m 0755 /opt/babycam/lib /opt/babycam/control/lab
for lib in "$build/gate/libbabycam_gate.so" "$build/push.so"; do
    dest="/opt/babycam/lib/${lib##*/}"
    install -m 0644 "$lib" "$dest.new"
    mv -f "$dest.new" "$dest"
    cmp "$lib" "$dest"
done
install -m 0644 "$root/scripts/a3b_support/lab/"{__init__,protocol,security,webrtc_sender,real_sender}.py /opt/babycam/control/lab/
install -m 0644 "$root/scripts/"{control_server,event_host,verify_install}.py /opt/babycam/control/
(cd /opt/babycam/control && /opt/babycam/venv/bin/python -Es -c 'import control_server')
install -d -m 0755 /etc/babycam
if [[ ! -e /etc/babycam/config.yaml ]]; then
    install -m 0644 "$root/config/config.yaml" /etc/babycam/config.yaml
fi
/opt/babycam/venv/bin/python -c 'import yaml, numpy, picamera2, gi, cryptography'
/opt/babycam/venv/bin/babycam-core --version
/opt/babycam/venv/bin/babycam-media --version
# Ausschließlich installierten Programmcode und Paketmetadaten prüfen.
site=$(/opt/babycam/venv/bin/python -I -c 'import sysconfig; print(sysconfig.get_path("purelib"))')
[[ $site == /opt/babycam/venv/lib/*/site-packages ]]
for package in "$site/babycam" "$site"/better_baby_cam_child-*.dist-info; do
    [[ -d $package && ! -L $package ]]
    find "$package" -type d -exec chmod 0755 {} +
    find "$package" -type f -exec chmod 0644 {} +
done
for module in local_service core/ups media/{standby,runtime_encoded,track_watch,native/encoded}; do
    cmp "$root/src/babycam/$module.py" "$site/babycam/$module.py"
done
/opt/babycam/venv/bin/python -I /opt/babycam/control/verify_install.py
for element in webrtcbin opusenc rtpopuspay h264parse rtph264pay nicesrc; do
    gst-inspect-1.0 "$element" >/dev/null
done
echo "Grundinstallation abgeschlossen. Keine Babyfon-Dienste aktiviert."
echo "Systemupdates und Neustart separat durchführen; Hardwaretests stehen aus."
