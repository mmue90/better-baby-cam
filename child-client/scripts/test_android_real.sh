#!/usr/bin/env bash
# D10c: einmaliger realer Medienlabortest, keine Installation oder Aufzeichnung.
set -Eeuo pipefail
umask 077
if [[ $# -lt 4 || "$1" != --confirm-real-media || $EUID -eq 0 ]]; then
    echo "Aufruf als Laborbenutzer: bash test_android_real.sh --confirm-real-media CONFIG PHONE_IPV4 AUDIO_DEVICE [WLAN_INTERFACE] [--seconds 15|60|600|3600] [--buffer-ms 80|160|240] [--trace-fragments]" >&2
    exit 2
fi
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
config="$2"
client="$3"
audio="$4"
shift 4
iface=wlan0
seconds=15
buffer_ms=160
if [[ $# -gt 0 && "$1" != -* ]]; then iface="$1"; shift; fi
seen_seconds=0
seen_buffer=0
trace_args=()
while [[ $# -gt 0 ]]; do
    if [[ "$1" == --trace-fragments ]]; then
        if (( ${#trace_args[@]} )); then echo "Doppelte Diagnoseoption." >&2; exit 2; fi
        trace_args=(--trace-fragments)
        shift
        continue
    fi
    if [[ $# -lt 2 ]]; then echo "Fehlender Optionswert." >&2; exit 2; fi
    case "$1" in
        --seconds)
            if (( seen_seconds )); then echo "Doppelte Testdauer." >&2; exit 2; fi
            seconds="$2"; seen_seconds=1 ;;
        --buffer-ms)
            if (( seen_buffer )); then echo "Doppelte ALSA-Puffergröße." >&2; exit 2; fi
            buffer_ms="$2"; seen_buffer=1 ;;
        *) echo "Ungültige Testoptionen." >&2; exit 2 ;;
    esac
    shift 2
done
case "$seconds" in 15|60|600|3600) ;; *) echo "Ungültige Testdauer." >&2; exit 2;; esac
case "$buffer_ms" in 80|160|240) ;; *) echo "Ungültige ALSA-Puffergröße." >&2; exit 2;; esac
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
    --audio-device "$audio" --seconds "$seconds" --buffer-ms "$buffer_ms" --confirm-real-media "${trace_args[@]}" 2>&1 | tee "$log"
rcs=("${PIPESTATUS[@]}")
set -e
rc="${rcs[0]}"
if (( rcs[1] != 0 )); then rc=1; fi
printf 'D10c runner exit=%s sender=%s tee=%s profile_s=%s\nLog: %s\n' \
    "$rc" "${rcs[0]}" "${rcs[1]}" "$seconds" "$log" | tee -a "$log"
exit "$rc"
