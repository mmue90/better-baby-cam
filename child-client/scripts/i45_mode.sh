#!/bin/bash
# Nur Laufzeit-Drop-ins, keine Änderung des Autostarts.
set -Eeuo pipefail
umask 022
[[ $EUID == 0 ]] || { echo "Mit sudo ausführen." >&2; exit 2; }
mode=${1:-}
control=babycam-control@babycam.service
core=/run/systemd/system/babycam-core.service.d/90-i45.conf
media=/run/systemd/system/babycam-media.service.d/90-i45.conf
case "$mode" in
    locked|discard) [[ $# == 1 ]] ;;
    webrtc)
        [[ ($# == 4 || ($# == 5 && $5 == --trace)) && $4 == --confirm-real-media ]] || exit 2
        [[ $2 =~ ^[0-9.]+$ && $3 =~ ^[0-9a-f-]{36}$ ]] || exit 2
        /usr/bin/python3 - "$2" "$3" <<'PY'
import ipaddress
import json
import sys
import uuid
from pathlib import Path

address = ipaddress.IPv4Address(sys.argv[1])
viewer = str(uuid.UUID(sys.argv[2], version=4))
config = json.loads(Path("/home/babycam/babycam-a3b/server-1/config.json").read_text())
if (viewer != sys.argv[2] or config["port"] >= 65535
        or viewer not in [c["client_id"] for c in config["allowed_clients"]]):
    raise SystemExit("Keine gültige Medienzuordnung")
PY
        ;;
    *) echo "locked | discard | webrtc TELEFON_IP CLIENT_UUID --confirm-real-media [--trace]" >&2; exit 2 ;;
esac
systemctl stop "$control" babycam-core.service babycam-media.service
reset_mode() {
    rm -f -- "$core" "$media"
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
    echo "SupplementaryGroups=babycam-status" >>"$media"
    if [[ $mode == webrtc ]]; then
        cat >>"$media" <<EOF
RestrictAddressFamilies=
RestrictAddressFamilies=AF_INET AF_UNIX AF_NETLINK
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
echo "I4.5 Modus $mode aktiv"
