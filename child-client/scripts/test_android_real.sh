#!/usr/bin/env bash
# D10c: einmaliger realer Medienlabortest, keine Installation oder Aufzeichnung.
set -Eeuo pipefail
umask 077
if [[ $# -lt 4 || $# -gt 5 || "$1" != --confirm-real-media || $EUID -eq 0 ]]; then
    echo "Aufruf als Laborbenutzer: bash test_android_real.sh --confirm-real-media CONFIG PHONE_IPV4 AUDIO_DEVICE [WLAN_INTERFACE]" >&2
    exit 2
fi
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
config="$2"
client="$3"
audio="$4"
iface="${5:-wlan0}"
bash "$root/scripts/test_android_a3b.sh" check "$config" "$client" "$iface"
unset GST_DEBUG GST_DEBUG_FILE GST_DEBUG_DUMP_DOT_DIR SSLKEYLOGFILE
ulimit -c 0
export PYTHONPATH="$root/scripts/a3b_support:$root/src"
export PYTHONNOUSERSITE=1
log="$(mktemp "$HOME/babycam-D10c.XXXXXXXX.log")"
set +e
timeout --kill-after=5s 160s /opt/babycam/venv/bin/python -m lab.real_sender \
    --config "$config" --client-address "$client" --interface "$iface" \
    --audio-device "$audio" --confirm-real-media 2>&1 | tee "$log"
rcs=("${PIPESTATUS[@]}")
set -e
rc="${rcs[0]}"
if (( rcs[1] != 0 )); then rc=1; fi
printf 'D10c runner exit=%s\nLog: %s\n' "$rc" "$log" | tee -a "$log"
exit "$rc"
