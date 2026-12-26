#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Zeitlich begrenzter A/B-Vergleich. Keine Änderungen an NetworkManager.
set -Eeuo pipefail
[[ $EUID == 0 ]] || { echo "Mit sudo starten." >&2; exit 2; }
[[ $# == 2 && $1 =~ ^(on|off)$ && $2 =~ ^[1-9][0-9]{0,2}$ ]] && (( $2 <= 120 )) ||
    { echo "Aufruf: i4611_wifi.sh on|off MINUTEN (1–120)" >&2; exit 2; }
read_mode() {
    LC_ALL=C iw dev wlan0 get power_save | awk '/Power save:/ {print $3}'
}
original=$(read_mode)
[[ $original == on || $original == off ]] || exit 1
restore() {
    iw dev wlan0 set power_save "$original" && [[ $(read_mode) == "$original" ]] ||
        { echo "WLAN-Rückbau fehlgeschlagen, vorher $original" >&2; exit 1; }
    echo "WLAN wieder auf $original"
}
trap restore EXIT
trap 'exit 130' INT TERM HUP
echo "WLAN vorher $original, Test $1 für $2 Minuten"
iw dev wlan0 set power_save "$1"
[[ $(read_mode) == "$1" ]]
for ((i=0;i<60*$2;i++)); do
    sleep 1
    if (( i % 10 == 0 )) && [[ $(read_mode) != "$1" ]]; then
        echo "WLAN-Modus extern geändert" >&2
        exit 1
    fi
done
