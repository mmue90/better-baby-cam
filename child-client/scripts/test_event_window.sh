#!/usr/bin/env bash
# I4.1 – lokaler Test ohne Empfänger. Nur eigene Testdienste wieder anhalten.
set -Eeuo pipefail
if [[ $EUID -ne 0 ]]; then
    echo "Bitte mit sudo bash ausführen." >&2
    exit 1
fi
units=(babycam-media.service babycam-core.service)
property() { systemctl show "$1" -p "$2" --value; }
for unit in "${units[@]}"; do
    [[ "$(property "$unit" ActiveState)" == inactive ]] || {
        echo "Beide Dienste vor dem Test stoppen." >&2
        exit 1
    }
done
marker=/run/babycam-i41-trace
mkdir -m 0700 "$marker"
cleanup() {
    rmdir "$marker" || true
    systemctl stop "${units[@]}"
}
trap cleanup EXIT
systemctl start "${units[@]}"
declare -A ids
for unit in "${units[@]}"; do
    ids[$unit]="$(property "$unit" InvocationID)"
    [[ "${ids[$unit]}" =~ ^[0-9a-f]{32}$ ]]
    [[ "$(property "$unit" StatusText)" == "Lokale Analyse aktiv, Übertragung gesperrt"* ]]
done
initial="$(property babycam-core.service StatusText)"
echo "i41_start uptime_s=$(cut -d ' ' -f1 /proc/uptime)"
echo "0 s – Bild und Umgebung zehn Sekunden ruhig halten."
sleep 10
echo "10 s – Jetzt fünf Sekunden lang lautlos vor der Kamera bewegen."
sleep 5
echo "15 s – Bewegung beenden und ruhig bleiben."
sleep 10
echo "25 s – Jetzt kurz sprechen, ohne ins Bild zu treten."
sleep 5
echo "30 s – Weitere 45 Sekunden Ruhe für den Nachlauf."
sleep 45
for unit in "${units[@]}"; do
    [[ "$(property "$unit" InvocationID)" == "${ids[$unit]}" ]]
    [[ "$(property "$unit" ActiveState)" == active ]]
    [[ "$(property "$unit" StatusText)" == "Lokale Analyse aktiv, Übertragung gesperrt"* ]]
done
[[ "$(property babycam-core.service StatusText)" == "$initial" ]]
cleanup
trap - EXIT
journalctl -b --no-pager -o short-monotonic \
    "_SYSTEMD_INVOCATION_ID=${ids[babycam-media.service]}" \
    "_SYSTEMD_INVOCATION_ID=${ids[babycam-core.service]}" | awk '
    { print }
    /i41_detector kind=motion/ { m++; if (/ active=[1-9]/) ma++ }
    /i41_detector kind=vox/ { v++; if (/ active=[1-9]/) va++ }
    /i41_path role=media/ { media++; if (/motion_at=[0-9]/) mm=1; if (/vox_at=[0-9]/) mv=1 }
    /i41_path role=core/ { core++; if (/motion_at=[0-9]/) cm=1; if (/vox_at=[0-9]/) cv=1 }
    /event_demand state=IDLE/ { idle=1 }
    /event_demand state=HOLD/ { hold=1 }
    /event_end .*reason=IDLE .*sources=motion,vox/ { joint=1 }
    /local_encoder/ && !/transmission=LOCKED/ { unsafe=1 }
    /local_encoder h264=OFF opus=opus_idle transmission=LOCKED/ { locked=1 }
    /opus_prepare_|local_prepare attempt=|local_encoder .*ACTIVE/ { unsafe=1 }
    END {
        print "I4.1 detector_active_bins motion=" ma+0 "/" m+0 " vox=" va+0 "/" v+0
        print "I4.1 media_seen motion=" mm+0 " vox=" mv+0 " core_seen motion=" cm+0 " vox=" cv+0
        if (!m || !v || !media || !core) { print "I4.1 Diagnose unvollständig"; exit 2 }
        print "I4.1 idle=" idle+0 " hold=" hold+0 " joint=" joint+0 " locked=" locked+0
        if (!locked || unsafe || !idle || !hold || !joint) exit 1
    }'
