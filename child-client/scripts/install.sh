#!/usr/bin/env bash
# Grundinstallation für den Labor-Kinderclient; keine Dienstaktivierung.
set -Eeuo pipefail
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
    git python3 python3-venv python3-setuptools python3-wheel python3-yaml \
    python3-numpy python3-picamera2 python3-gi python3-cryptography \
    python3-gst-1.0 gir1.2-gst-plugins-bad-1.0 \
    rpicam-apps-lite alsa-utils i2c-tools \
    gstreamer1.0-tools gstreamer1.0-plugins-base \
    gstreamer1.0-plugins-good gstreamer1.0-plugins-bad \
    gstreamer1.0-nice avahi-daemon
# Code aus dem aktuellen Checkout übernehmen; keine Zugangsdaten kopieren.
install -d -m 0755 /opt/babycam
python3 -m venv --system-site-packages /opt/babycam/venv
/opt/babycam/venv/bin/python -m pip install --no-build-isolation --no-deps "$root"
install -d -m 0755 /etc/babycam
if [[ ! -e /etc/babycam/config.yaml ]]; then
    install -m 0644 "$root/config/config.yaml" /etc/babycam/config.yaml
fi
/opt/babycam/venv/bin/python -c 'import yaml, numpy, picamera2, gi, cryptography'
/opt/babycam/venv/bin/babycam-core --version
/opt/babycam/venv/bin/babycam-media --version
for element in webrtcbin opusenc rtpopuspay h264parse rtph264pay nicesrc; do
    gst-inspect-1.0 "$element" >/dev/null
done
echo "Grundinstallation abgeschlossen. Keine Babyfon-Dienste aktiviert."
echo "Systemupdates und Neustart separat durchführen; Hardwaretests stehen aus."
