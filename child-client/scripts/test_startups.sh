#!/usr/bin/env bash
# Wiederholbare Startlastmessung. Nur auf dem isolierten Labor-Pi ausführen.
set -euo pipefail
umask 077

order=${1:-parallel}
buffer=${2:-80}
runs=${3:-5}
duration=${4:-20}
case "$order" in parallel|audio-first|video-first|dynamic) ;; *) exit 2 ;; esac
case "$buffer" in 80|160|240) ;; *) exit 2 ;; esac
[[ "$runs" =~ ^([1-9]|[1-4][0-9]|50)$ ]] || exit 2
[[ "$duration" =~ ^([1-9][0-9]|[12][0-9][0-9]|300)$ ]] || exit 2
(( duration >= 15 )) || exit 2

media=/opt/babycam/venv/bin/babycam-media
core=/opt/babycam/venv/bin/babycam-core
out=$(mktemp -d "$HOME/babycam-startups.XXXXXXXX")
media_pid=""
core_pid=""
socket_dir=""
cleanup() {
    # Ausschließlich die eigenen timeout-Prozesse beenden, keine fremden Gerätebenutzer.
    for pid in "$media_pid" "$core_pid"; do
        if [[ -n "$pid" ]]; then kill -TERM "$pid" 2>/dev/null || true; fi
    done
    if [[ -n "$media_pid" ]]; then wait "$media_pid" || true; fi
    if [[ -n "$core_pid" ]]; then wait "$core_pid" || true; fi
    if [[ -n "$socket_dir" ]]; then rmdir "$socket_dir" 2>/dev/null || true; fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
"$media" --check-config
printf 'order=%s buffer_ms=%s runs=%s duration_s=%s\n' "$order" "$buffer" "$runs" "$duration" > "$out/settings.txt"
printf 'run,media_exit,core_exit,cleanup_confirmed\n' > "$out/results.csv"
echo "Ergebnisse: $out"

for ((i=1; i<=runs; i++)); do
    if pgrep -x arecord >/dev/null; then
        echo "Audioaufnahme bereits aktiv. Abbruch; Gerätebenutzer prüfen." >&2
        exit 1
    fi
    socket_dir=$(mktemp -d /tmp/babycam-diag.XXXXXXXX)
    socket="$socket_dir/media.sock"
    prefix=$(printf '%s/run-%02d' "$out" "$i")
    {
        date -Ins
        command -v vcgencmd >/dev/null && vcgencmd get_throttled || true
    } > "$prefix-before.txt"
    timeout --kill-after=5s "$((duration+20))s" "$media" \
        --lab-recovery --lab-diagnostics --lab-start-order "$order" \
        --lab-audio-buffer-ms "$buffer" --ipc-socket "$socket" --duration "$duration" \
        > "$prefix-media.log" 2>&1 &
    media_pid=$!
    # Bei gestaffeltem Start wird der Socket erst nach dem zweiten Start verfügbar.
    for ((j=0; j<150; j++)); do
        [[ -S "$socket" ]] && break
        kill -0 "$media_pid" 2>/dev/null || break
        sleep 0.1
    done
    if [[ ! -S "$socket" ]]; then
        echo "Kein IPC-Socket in Lauf $i; Abbruch. Logs: $out" >&2
        exit 1
    fi
    timeout --kill-after=5s "$((duration+25))s" "$core" \
        --lab-recovery --ipc-socket "$socket" --duration "$((duration+5))" \
        > "$prefix-core.log" 2>&1 &
    core_pid=$!
    m=0; wait "$media_pid" || m=$?
    media_pid=""
    c=0; wait "$core_pid" || c=$?
    core_pid=""
    {
        date -Ins
        command -v vcgencmd >/dev/null && vcgencmd get_throttled || true
    } > "$prefix-after.txt"
    confirmed=yes
    for path in audio video; do
        if ! grep -E "diagnostics .*\"cleanup_safe\": true.*\"path\": \"$path\".*\"stage\": \"final\".*\"worker_finished\": true" "$prefix-media.log" >/dev/null; then
            confirmed=no
        fi
    done
    printf '%s,%s,%s,%s\n' "$i" "$m" "$c" "$confirmed" >> "$out/results.csv"
    echo "Lauf $i/$runs: Media=$m Core=$c Cleanup=$confirmed"
    if [[ "$confirmed" != yes ]] || (( m > 1 || c > 1 )); then
        echo "Nicht sicher abgeschlossener Lauf; keine weitere Hardwareöffnung." >&2
        exit 1
    fi
    rmdir "$socket_dir"
    socket_dir=""
    sleep 3
done
echo "Fertig: $out (Core Exit 1 am regulären Media-Ende möglich; Logs auswerten)"
