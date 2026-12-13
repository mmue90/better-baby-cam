#!/usr/bin/env bash
# D10c: einmaliger realer Medienlabortest, keine Installation oder Aufzeichnung.
set -Eeuo pipefail
umask 077
if [[ $# -lt 4 || "$1" != --confirm-real-media || $EUID -eq 0 ]]; then
    echo "Aufruf als Laborbenutzer: bash test_android_real.sh --confirm-real-media CONFIG PHONE_IPV4 AUDIO_DEVICE [WLAN_INTERFACE] [--seconds 15|60|600|3600]" >&2
    exit 2
fi
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
config="$2"
client="$3"
audio="$4"
shift 4
iface=wlan0
seconds=15
if [[ $# -gt 0 && "$1" != --seconds ]]; then iface="$1"; shift; fi
if [[ $# -gt 0 ]]; then
    if [[ $# -ne 2 || "$1" != --seconds ]]; then
        echo "Ungültige Testoptionen." >&2; exit 2
    fi
    seconds="$2"
fi
case "$seconds" in 15|60|600|3600) ;; *) echo "Ungültige Testdauer." >&2; exit 2;; esac
outer=$((seconds + 145))
bash "$root/scripts/test_android_a3b.sh" check "$config" "$client" "$iface"
unset GST_DEBUG GST_DEBUG_FILE GST_DEBUG_DUMP_DOT_DIR SSLKEYLOGFILE
ulimit -c 0
export PYTHONPATH="$root/scripts/a3b_support:$root/src"
export PYTHONNOUSERSITE=1
log="$(mktemp "$HOME/babycam-D10c.XXXXXXXX.log")"
set +e
timeout --kill-after=5s "${outer}s" /opt/babycam/venv/bin/python -m lab.real_sender \
    --config "$config" --client-address "$client" --interface "$iface" \
    --audio-device "$audio" --seconds "$seconds" --confirm-real-media 2>&1 | tee "$log"
rcs=("${PIPESTATUS[@]}")
set -e
rc="${rcs[0]}"
if (( rcs[1] != 0 )); then rc=1; fi
printf 'D10c runner exit=%s sender=%s tee=%s profile_s=%s\nLog: %s\n' \
    "$rc" "${rcs[0]}" "${rcs[1]}" "$seconds" "$log" | tee -a "$log"
exit "$rc"
