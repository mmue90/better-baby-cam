#!/usr/bin/env bash
# Bewusst getrennt von der Laborinstallation. Kein automatischer Start beim Installieren.
set -Eeuo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
units=(babycam-media.service babycam-core.service)
if [[ $EUID -ne 0 ]]; then
    echo "Bitte mit sudo bash ausführen." >&2
    exit 1
fi

case "${1:-}" in
    install|update)
        if systemctl is-active --quiet "${units[@]}"; then
            echo "Vor dem Update beide Dienste mit stop anhalten." >&2
            exit 1
        fi
        if [[ -e /run/babycam || -L /run/babycam ]]; then
            echo "Bestehendes Laufzeitverzeichnis /run/babycam prüfen." >&2
            exit 1
        fi
        bash "$root/scripts/install.sh"
        if ! getent passwd babycam-svc >/dev/null; then
            useradd --system --user-group --no-create-home --home-dir /nonexistent \
                --shell /usr/sbin/nologin babycam-svc
        fi
        [[ "$(id -gn babycam-svc)" == babycam-svc && "$(id -u babycam-svc)" != 0 ]]
        for group in audio video render; do
            getent group "$group" >/dev/null
        done
        runuser -u babycam-svc -- /opt/babycam/venv/bin/python -I -c \
            'from babycam.local_service import load_config; load_config()'
        systemd-analyze verify "$root"/systemd/babycam-{media,core}.service
        for unit in "${units[@]}"; do
            install -m 0644 "$root/systemd/$unit" "/etc/systemd/system/$unit"
        done
        systemctl daemon-reload
        echo "I2 installiert. Start separat ausführen. Bestehender Autostart bleibt erhalten."
        ;;
    start|stop|restart)
        systemctl "$1" "${units[@]}"
        ;;
    enable|disable)
        systemctl "$1" --now "${units[@]}"
        ;;
    status)
        systemctl show "${units[@]}" -p Id -p ActiveState -p SubState -p Result \
            -p MainPID -p NRestarts -p WatchdogUSec -p StatusText -p UnitFileState
        journalctl -b -u babycam-core -u babycam-media -n 100 --no-pager -o short-monotonic
        ;;
    *)
        echo "Aktion wählen: install|update|start|stop|restart|enable|disable|status" >&2
        exit 2
        ;;
esac
