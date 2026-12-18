#!/usr/bin/env bash
# D10c: authentifizierter kontinuierlicher IPC-v5-Vergleich, ohne Loopback-Empfänger.
set -Eeuo pipefail
umask 077
if [[ $# -lt 3 || "$1" != --confirm-real-media || $EUID -eq 0 ]]; then
    echo "Aufruf als Laborbenutzer: bash test_android_runtime.sh --confirm-real-media CONFIG PHONE_IPV4 [--seconds 15|60] [--interface wlan0] [--media-config YAML] [--profile-transport] [--lab-no-motion] [--lab-no-vox] [--lab-reference-start] [--trace-fragments] [--trace-native-push] [--rtp-gate python|shadow|native] [--native-audio] [--trace-av] [--integration] [--trace-cpu-threads] [--cpu-interval-ms 40..1000] [--worker-affinity ROLLE=CPU,...]" >&2
    exit 2
fi
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
config="$2"
client="$3"
shift 3
seconds=15
iface=wlan0
media_config=/etc/babycam/config.yaml
declare -A seen=()
profile_args=()
gate=python
audio=OFF
while [[ $# -gt 0 ]]; do
    if [[ "$1" == --integration ]]; then
        if [[ -v 'seen[--integration]' ]]; then exit 2; fi
        seen[--integration]=1
        shift
        continue
    fi
    if [[ "$1" == --trace-av || "$1" == --native-audio || "$1" == --trace-native-push || "$1" == --profile-transport || "$1" == --lab-no-motion || "$1" == --lab-no-vox || "$1" == --trace-fragments || "$1" == --trace-cpu-threads || "$1" == --lab-reference-start ]]; then
        if [[ -v 'seen[$1]' ]]; then echo "Doppelte Testoption." >&2; exit 2; fi
        seen["$1"]=1
        if [[ "$1" == --native-audio ]]; then audio=ON; fi
        if [[ "$1" != --trace-native-push ]]; then profile_args+=("$1"); fi
        shift
        continue
    fi
    if [[ "$1" == --rtp-gate ]]; then
        if [[ $# -lt 2 || -v 'seen[--rtp-gate]' ]]; then exit 2; fi
        seen[--rtp-gate]=1
        gate="$2"
        case "$gate" in python|shadow|native) ;; *) exit 2 ;; esac
        shift 2
        continue
    fi
    if [[ "$1" == --cpu-interval-ms || "$1" == --worker-affinity ]]; then
        if [[ $# -lt 2 || -v 'seen[$1]' ]]; then echo "Fehlende/doppelte Option." >&2; exit 2; fi
        seen["$1"]=1
        profile_args+=("$1" "$2")
        shift 2
        continue
    fi
    if [[ $# -lt 2 ]]; then echo "Fehlender Optionswert." >&2; exit 2; fi
    case "$1" in
        --seconds|--interface|--media-config) ;;
        *) echo "Ungültige Testoption." >&2; exit 2 ;;
    esac
    if [[ -v 'seen[$1]' ]]; then echo "Doppelte Testoption." >&2; exit 2; fi
    seen["$1"]=1
    case "$1" in
        --seconds) seconds="$2" ;;
        --interface) iface="$2" ;;
        --media-config) media_config="$2" ;;
    esac
    shift 2
done
case "$seconds" in 15|60) ;; *) echo "Ungültige Testdauer." >&2; exit 2;; esac
if [[ -v 'seen[--integration]' ]]; then
    if [[ -v 'seen[--lab-no-motion]' || -v 'seen[--lab-no-vox]' ||
          ! -v 'seen[--lab-reference-start]' || "$gate" != native || "$audio" != ON ]]; then
        echo "I1 benötigt Motion, VOX, Referenzstart, natives Gate und natives Audio." >&2
        exit 2
    fi
fi
outer=$((seconds + 145))
bash "$root/scripts/test_android_a3b.sh" check "$config" "$client" "$iface"
unset GST_DEBUG GST_DEBUG_FILE GST_DEBUG_DUMP_DOT_DIR SSLKEYLOGFILE
ulimit -c 0
export PYTHONPATH="$root/scripts/a3b_support:$root/src"
export PYTHONNOUSERSITE=1
if [[ "$gate" != python || -v 'seen[--trace-native-push]' ]]; then
    trace_dir="$(mktemp -d)"
    trap 'rm -rf "$trace_dir"' EXIT
fi
if [[ "$gate" != python ]]; then
    bash "$root/scripts/build_native.sh" "$trace_dir/gate" "$audio"
    profile_args+=(--rtp-gate "$gate" --gate-library "$trace_dir/gate/libbabycam_gate.so")
fi
if [[ -v 'seen[--trace-native-push]' ]]; then
    bash "$root/scripts/build_d10c_push.sh" "$trace_dir/push.so"
    profile_args+=(--native-push-library "$trace_dir/push.so")
fi
log="$(mktemp "$HOME/babycam-D10c-runtime.XXXXXXXX.log")"
set +e
timeout --kill-after=5s "${outer}s" /opt/babycam/venv/bin/python -m lab.runtime_sender \
    --config "$config" --client-address "$client" --interface "$iface" \
    --media-config "$media_config" --seconds "$seconds" --confirm-real-media "${profile_args[@]}" 2>&1 | tee "$log"
rcs=("${PIPESTATUS[@]}")
set -e
rc="${rcs[0]}"
if (( rcs[1] != 0 )); then rc=1; fi
if [[ -v 'seen[--integration]' ]]; then
    # Nur die Testbewertung ändern. Keine Freigabe aus Logdaten ableiten.
    if (( rc == 0 )) && awk -v required="$((seconds * 1000 - 2000))" '
        / I1 best_ms=[0-9]+ breaks=[0-9]+ last_reason=/ {
            n++
            split($0, parts, "best_ms=")
            if (parts[2]+0 >= required) ok=1
        }
        END { exit !(n == 1 && ok) }
    ' "$log"; then
        echo "I1 Komponentenprüfung bestanden" | tee -a "$log"
    else
        echo "I1 Komponentenprüfung fehlgeschlagen oder unvollständig" | tee -a "$log"
        if (( rc == 0 )); then rc=1; fi
    fi
fi
printf 'D10c Runtime runner exit=%s sender=%s tee=%s profile_s=%s\nLog: %s\n' \
    "$rc" "${rcs[0]}" "${rcs[1]}" "$seconds" "$log" | tee -a "$log"
exit "$rc"
