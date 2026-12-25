#!/bin/bash
# Nur Laufzeit-Drop-ins, keine Änderung des Autostarts.
set -Eeuo pipefail
umask 022
[[ $EUID == 0 ]] || { echo "Mit sudo ausführen." >&2; exit 2; }
mode=${1:-}
bitrate=${BABYCAM_VIDEO_BPS:-3000000}
case "$bitrate" in
    3000000|2000000|1500000) ;;
    *) echo "Ungültige Videobitrate" >&2; exit 2 ;;
esac
control=babycam-control@babycam.service
core=/run/systemd/system/babycam-core.service.d/90-i45.conf
media=/run/systemd/system/babycam-media.service.d/90-i45.conf
standby=0
extra=/run/systemd/system/babycam-control@babycam.service.d/90-i46.conf
if [[ $mode == standby ]]; then
    [[ $# == 4 && $4 == --confirm-real-media ]] || exit 2
    standby=1
    mode=webrtc
fi
case "$mode" in
    locked|discard) [[ $# == 1 ]] ;;
    webrtc)
        [[ ($# == 4 || ($# == 5 && $5 == --trace)) && $4 == --confirm-real-media ]] || exit 2
        [[ $2 =~ ^[0-9.,]+$ && $3 =~ ^[0-9a-f,-]+$ ]] || exit 2
        /usr/bin/python3 - "$2" "$3" "$standby" <<'PY'
import ipaddress
import json
import sys
import uuid
from pathlib import Path

addresses = [str(ipaddress.IPv4Address(x)) for x in sys.argv[1].split(",")]
viewers = [str(uuid.UUID(x, version=4)) for x in sys.argv[2].split(",")]
config = json.loads(Path("/home/babycam/babycam-a3b/server-1/config.json").read_text())
allowed = {c["client_id"] for c in config["allowed_clients"]}
if (len(addresses) != len(viewers) or len(viewers) > 1 + int(sys.argv[3])
        or len(set(viewers)) != len(viewers) or len(set(addresses)) != len(addresses)
        or ",".join(viewers) != sys.argv[2] or config["port"] >= 65535
        or not set(viewers) <= allowed):
    raise SystemExit("Keine gültige Medienzuordnung")
PY
        ;;
    *) echo "locked | discard | standby TELEFON_IP CLIENT_UUID --confirm-real-media | webrtc TELEFON_IP CLIENT_UUID --confirm-real-media [--trace]" >&2; exit 2 ;;
esac
systemctl stop "$control" babycam-core.service babycam-media.service
reset_mode() {
    rm -f -- "$core" "$media" "$extra"
    systemctl daemon-reload
}
rollback() {
    trap - ERR
    systemctl stop "$control" babycam-core.service babycam-media.service || true
    reset_mode
    echo "Laboraktivierung fehlgeschlagen. Dienste kontrollieren und locked starten." >&2
    exit 1
}
trap rollback ERR
reset_mode
if [[ $mode != locked ]]; then
    for target in "$core" "$media"; do
        install -d -m 0755 "$(dirname "$target")"
        printf '[Service]\nEnvironment=BABYCAM_I45=%s\n' "$mode" >"$target"
    done
    if (( standby )); then
        install -d -m 0755 "$(dirname "$extra")"
        echo "[Service]" > "$extra"
        for target in "$extra" "$core" "$media"; do
            echo "Environment=BABYCAM_I46=1" >> "$target"
        done
    fi
    echo "SupplementaryGroups=babycam-status" >>"$media"
    if [[ $mode == webrtc ]]; then
        cat >>"$media" <<EOF
RestrictAddressFamilies=
RestrictAddressFamilies=AF_INET AF_UNIX AF_NETLINK
Environment=BABYCAM_VIDEO_BPS=$bitrate
Environment=BABYCAM_I45_TRACE=${5:-off}
Environment=BABYCAM_PHONE=$2
Environment=BABYCAM_VIEWER=$3
LoadCredential=config.json:/home/babycam/babycam-a3b/server-1/config.json
LoadCredential=server.pem:/home/babycam/babycam-a3b/server-1/server.pem
LoadCredential=server.key:/home/babycam/babycam-a3b/server-1/server.key
LoadCredential=ca.pem:/home/babycam/babycam-a3b/server-1/ca.pem
ExecStart=
ExecStart=/opt/babycam/venv/bin/python -Es /opt/babycam/control/event_host.py media
EOF
    fi
    systemctl daemon-reload
fi
systemctl start babycam-media.service
systemctl start babycam-core.service
systemctl start "$control"
for unit in babycam-media babycam-core "$control"; do
    systemctl is-active --quiet "$unit"
done
echo "Modus $mode aktiv, I4.6=$standby"
