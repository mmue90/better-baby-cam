#!/usr/bin/env bash
# Als Laborbenutzer aufrufen. Das Protokoll gehört dem aufrufenden Benutzer.
set -Eeuo pipefail
if (( EUID == 0 || $# != 0 )); then
    echo "Als Laborbenutzer ohne sudo starten: bash scripts/test_i43.sh" >&2
    exit 2
fi
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
umask 077
log="$(mktemp "$HOME/babycam-I43.XXXXXXXX.log")"
echo "Protokoll: $log"
echo "Nur im beaufsichtigten Labor ohne Kind. App verbinden und MONITORING abwarten."
echo "Test unterbricht WLAN am Telefon manuell und Pi-Dienste automatisch."
read -r -p "Zum Start Enter drücken, Abbruch mit Strg+C. "
sudo -v
sudo python3 -I "$root/i43.py" 2>&1 | tee "$log"
