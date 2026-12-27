#!/usr/bin/env bash
# Bewusst getrennt von der Laborinstallation. Kein automatischer Start beim Installieren.
set -Eeuo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
units=(babycam-media.service babycam-core.service)
if [[ $EUID -ne 0 ]]; then
    echo "Bitte mit sudo bash ausführen." >&2
    exit 1
fi

check_control() {
    local account="${SUDO_USER:-babycam}" line
    local -a properties=()
    if [[ ! "$account" =~ ^[a-z_][a-z0-9_-]*$ || "$account" == root ]]; then
        echo "Ungültiger Laborbenutzer für die Control-Prüfung." >&2
        return 1
    fi
    if [[ ! -d "/home/$account/babycam-a3b/server-1" ]]; then
        echo "Keine Labor-PKI für $account vorhanden. Control-Prüfung übersprungen."
        return 0
    fi
    # Dieselben Credentials, Gruppen und Sandbox-Einstellungen wie beim Dauerbetrieb.
    while IFS= read -r line; do
        case "$line" in
            DynamicUser=*|User=*|Group=*|SupplementaryGroups=*|LoadCredential=*|NoNewPrivileges=*|Protect*=*|Private*=*|InaccessiblePaths=*|RestrictAddressFamilies=*|CapabilityBoundingSet=*|UMask=*|LimitCORE=*|MemoryMax=*|TasksMax=*)
                properties+=("--property=${line//%i/$account}")
                ;;
        esac
    done < /etc/systemd/system/babycam-control@.service
    systemd-run --wait --pipe --collect "${properties[@]}" \
        /opt/babycam/venv/bin/python -Es /opt/babycam/control/control_server.py --check
}

measure() {
    local unit
    python3 -I "$root/scripts/i23.py" sample
    printf 'uptime_s=%s\n' "$(cut -d ' ' -f1 /proc/uptime)"
    for unit in "${units[@]}"; do
        systemctl show "$unit" -p Id -p ActiveState -p MainPID -p NRestarts \
            -p CPUUsageNSec -p MemoryCurrent -p MemoryPeak -p StatusText
    done
}

check_running() {
    local unit
    for unit in "${units[@]}"; do
        [[ "$(systemctl show "$unit" -p ActiveState --value)" == active ]]
        [[ "$(systemctl show "$unit" -p NRestarts --value)" == 0 ]]
        [[ "$(systemctl show "$unit" -p StatusText --value)" == "Lokale Analyse aktiv, Übertragung gesperrt"* ]]
    done
}

case "${1:-}" in
    check-control)
        check_control
        ;;
    install|update)
        umask 022
        if [[ -e /run/systemd/system/babycam-media.service.d/90-i45.conf ]]; then
            echo "Vor dem Update mit i45_mode.sh locked den Labormodus beenden." >&2
            exit 1
        fi
        if systemctl is-active --quiet "${units[@]}" 'babycam-control@*.service'; then
            echo "Vor dem Update Control, Core und Media anhalten." >&2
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
        runuser -u babycam-svc -- /opt/babycam/venv/bin/python -I \
            /opt/babycam/control/verify_install.py --service
        getent group babycam-status >/dev/null || groupadd --system babycam-status
        systemd-analyze verify "$root"/systemd/babycam-{media,core,control@,ups,shutdown}.service "$root"/systemd/babycam-shutdown.path
        for unit in "${units[@]}" babycam-ups.service babycam-shutdown.{service,path} babycam-control@.service; do
            install -m 0644 "$root/systemd/$unit" "/etc/systemd/system/$unit"
        done
        systemctl daemon-reload
        check_control
        echo "UPS-2 (0.2.1.dev5) geprüft und installiert. Start separat ausführen. Bestehender Autostart bleibt erhalten."
        ;;
    start|stop|restart)
        systemctl "$1" "${units[@]}"
        ;;
    enable|disable)
        systemctl "$1" --now "${units[@]}"
        ;;
    prepare)
        [[ "$(systemctl show babycam-media -p ActiveState --value)" == active ]]
        [[ "$(systemctl show babycam-media -p Environment --value)" == *GST_REGISTRY=/var/cache/babycam/registry.bin* ]]
        systemctl kill --kill-whom=main --signal=SIGUSR1 babycam-media
        ;;
    soak30|soak120)
        for unit in "${units[@]}"; do
            if [[ "$(systemctl show "$unit" -p ActiveState --value)" != inactive ]]; then
                echo "Beide Dienste vor dem Dauerlauf stoppen." >&2
                exit 1
            fi
        done
        trap 'systemctl stop "${units[@]}"' EXIT
        systemctl start "${units[@]}"
        python3 -I "$root/scripts/i23.py" "$1"
        systemctl stop "${units[@]}"
        trap - EXIT
        for unit in "${units[@]}"; do
            [[ "$(systemctl show "$unit" -p ActiveState --value)" == inactive ]]
            [[ "$(systemctl show "$unit" -p Result --value)" == success ]]
        done
        echo "Dauerlauf beendet, beide Dienste geordnet gestoppt." >&2
        ;;
    monitor|faults)
        exec python3 -I "$root/scripts/i23.py" "$1"
        ;;
    cycles)
        for unit in "${units[@]}"; do
            if [[ "$(systemctl show "$unit" -p ActiveState --value)" != inactive ]]; then
                echo "Beide Dienste vor dem Test geordnet stoppen." >&2
                exit 1
            fi
        done
        trap 'systemctl stop "${units[@]}"' EXIT
        for cycle in {1..10}; do
            printf 'I2.1 Start %d/10\n' "$cycle"
            start=$SECONDS
            systemctl start "${units[@]}"
            printf 'start_s=%d\n' "$((SECONDS - start))"
            measure
            check_running
            # Fünf Starts in 300 s sind erlaubt. Auch das Startlimit bleibt aktiv.
            sleep 61
            measure
            check_running
            systemctl stop "${units[@]}"
            for unit in "${units[@]}"; do
                [[ "$(systemctl show "$unit" -p ActiveState --value)" == inactive ]]
                [[ "$(systemctl show "$unit" -p Result --value)" == success ]]
            done
            printf 'I2.1 Zyklus %d/10 OK\n' "$cycle"
        done
        ;;
    status)
        measure
        systemctl show "${units[@]}" -p Id -p ActiveState -p SubState -p Result \
            -p MainPID -p NRestarts -p WatchdogUSec -p StatusText -p UnitFileState
        journalctl -b -u babycam-core -u babycam-media -n 100 --no-pager -o short-monotonic
        ;;
    *)
        echo "Aktion wählen: check-control|install|update|start|stop|restart|enable|disable|status|prepare|cycles|monitor|faults|soak30|soak120" >&2
        exit 2
        ;;
esac
