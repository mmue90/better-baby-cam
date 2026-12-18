#!/usr/bin/env bash
# Als Laborbenutzer aufrufen. Das Protokoll gehört dem aufrufenden Benutzer.
set -Eeuo pipefail
if (( EUID == 0 || $# > 1 )) || [[ $# == 1 && "$1" != --short ]]; then
    echo "Als Laborbenutzer ohne sudo starten: bash scripts/test_i43.sh [--short]" >&2
    exit 2
fi
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
umask 077
log="$(mktemp "$HOME/babycam-I43.XXXXXXXX.log")"
echo "Protokoll: $log"
echo "Nur im beaufsichtigten Labor ohne Kind. App verbinden und MONITORING abwarten."
if (( $# == 1 )); then
    echo "Kurztest E/F und H: WLAN eingeschaltet lassen. Media und Core stoppen automatisch."
else
    echo "Test unterbricht WLAN am Telefon manuell und Pi-Dienste automatisch."
fi
read -r -p "Zum Start Enter drücken, Abbruch mit Strg+C. "
sudo -v
sudo python3 -I "$root/i43.py" "$@" 2>&1 | tee "$log"
