#!/usr/bin/env bash
# Start/Stopp ausschließlich für das temporäre Alpha-2-Labor.
set -Eeuo pipefail
umask 077
usage() {
    cat <<'HELP'
Verwendung:
  bash manage.sh start [--servers 1..4] [--lab-root PFAD]
      [--lan-address IPv4] [--initialize] [--build]
  bash manage.sh stop
Standard: zwei Simulatoren, $HOME/babycam-lab, Debian/WSL 2.
--initialize: neue Labor-PKI erzeugen, niemals vorhandene ersetzen.
--build: vorhandene Simulator-Images explizit neu bauen.
HELP
}
fail() { printf 'Fehler: %s\n' "$*" >&2; exit 1; }

action=${1:-}
case "$action" in
    -h|--help) usage; exit 0 ;;
    start|stop) shift ;;
    *) usage >&2; exit 2 ;;
esac
servers=2
lab_root="$HOME/babycam-lab"
lan_address=""
initialize=false
build=false
while (($#)); do
    [[ "$action" == start ]] || fail "stop akzeptiert keine weiteren Optionen."
    case "$1" in
        --servers) (($# >= 2)) || fail "Wert fehlt."; servers="$2"; shift 2 ;;
        --lab-root) (($# >= 2)) || fail "Wert fehlt."; lab_root="$2"; shift 2 ;;
        --lan-address) (($# >= 2)) || fail "Wert fehlt."; lan_address="$2"; shift 2 ;;
        --initialize) initialize=true; shift ;;
        --build) build=true; shift ;;
        *) fail "Unbekannte Option: $1" ;;
    esac
done
[[ "$servers" =~ ^[1-4]$ ]] || fail "Anzahl muss zwischen 1 und 4 liegen."
[[ "$EUID" -ne 0 ]] || fail "Als normaler WSL-Benutzer ausführen, nicht als root."
[[ -n "${WSL_DISTRO_NAME:-}" ]] || fail "Dieses Skript ist für WSL vorgesehen."

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
simulator_dir="$(cd -- "$script_dir/.." && pwd -P)"
# Relative Pfade beziehen sich auf das WSL-Home, nicht das Repository.
lab_root="$(realpath -m -- "$lab_root")"
cd -- "$simulator_dir"
mkdir -p -- "$HOME/.cache/babycam-wsl"
exec 9>"$HOME/.cache/babycam-wsl/launcher.lock"
flock -n 9 || fail "Ein anderer Start-/Stoppvorgang läuft."

# Niemals einen entfernten Docker-Context oder Docker Desktop verwenden.
unset DOCKER_HOST DOCKER_CONTEXT DOCKER_TLS_VERIFY DOCKER_CERT_PATH
unset COMPOSE_FILE COMPOSE_PROJECT_NAME COMPOSE_COMPATIBILITY COMPOSE_ENV_FILES
docker_cmd=(docker --host unix:///var/run/docker.sock)
command -v docker >/dev/null || fail "Docker Engine in Debian installieren."

if [[ "$action" == start ]]; then
    command -v wslinfo >/dev/null || fail "WSL aktualisieren; wslinfo fehlt."
    [[ "$(wslinfo --networking-mode)" == mirrored ]] || fail "Mirrored Networking ist erforderlich."
    command -v python3 >/dev/null || fail "python3 installieren."
    command -v ip >/dev/null || fail "iproute2 installieren."
    preflight=(python3 "$script_dir/preflight.py")
    opts=(--root "$lab_root" --servers "$servers")
    [[ -z "$lan_address" ]] || opts+=(--lan-address "$lan_address")
    if "$initialize"; then
        "${preflight[@]}" initialize "${opts[@]}"
    else
        "${preflight[@]}" start "${opts[@]}"
    fi
    if ! systemctl is-active --quiet docker.service; then
        printf 'Starte lokale Docker Engine (sudo kann ein Passwort abfragen).\n'
        sudo systemctl start docker.service
    fi
fi

# Stopp startet den Docker-Daemon nicht absichtlich neu.
systemctl is-active --quiet docker.service || fail "Lokale Docker Engine ist nicht aktiv; Containerstatus nicht verifizierbar."
engine_os="$("${docker_cmd[@]}" info --format '{{.OperatingSystem}}')" || fail "Lokaler Docker-Socket nicht erreichbar. Benutzerrechte prüfen."
[[ -n "$engine_os" && "$engine_os" != *"Docker Desktop"* ]] || fail "Docker Desktop statt nativer Engine erkannt."

if [[ "$action" == stop ]]; then
    result=0
    for i in 1 2 3 4; do
        project="babycam-wsl-$i"
        ids="$("${docker_cmd[@]}" ps -q --filter "label=com.docker.compose.project=$project" \
            --filter "label=com.docker.compose.service=simulator")" || { result=1; continue; }
        while IFS= read -r id; do
            [[ -z "$id" ]] && continue
            printf 'Stoppe %s.\n' "$project"
            "${docker_cmd[@]}" stop --time 10 "$id" >/dev/null || result=1
        done <<< "$ids"
    done
    ((result == 0)) || fail "Nicht alle Simulatoren konnten gestoppt werden."
    printf 'Testumgebung gestoppt. Images, Zertifikate und andere Docker-Projekte bleiben erhalten.\n'
    exit 0
fi

"${docker_cmd[@]}" compose version >/dev/null || fail "Docker Compose v2 installieren."
if "$initialize"; then
    # Nur bei ausdrücklich gewünschter Ersteinrichtung werden Abhängigkeiten installiert.
    venv="$HOME/.cache/babycam-wsl/pki-venv"
    python3 -m venv "$venv"
    "$venv/bin/python" -m pip install -r "$simulator_dir/requirements.txt"
    "$venv/bin/python" -m lab.pki --out "$lab_root" --bind "$lan_address" --servers "$servers"
    "${preflight[@]}" start "${opts[@]}"
    printf 'Labor-PKI erzeugt. Offline-CA separat sichern; nur Client-Importdateien übertragen.\n'
fi
export LAB_UID="$(id -u)" LAB_GID="$(id -g)"
for ((i=1; i<=servers; i++)); do
    export LAB_SERVER_DIR="$lab_root/server-$i"
    project="babycam-wsl-$i"
    compose=("${docker_cmd[@]}" compose --env-file /dev/null -f "$simulator_dir/compose.yaml" -p "$project")
    printf 'Starte %s.\n' "$project"
    if "$build" || ! "${docker_cmd[@]}" image inspect "$project-simulator" >/dev/null 2>&1; then
        printf 'Erzeuge Simulator-Image (beim ersten Build kann Internet erforderlich sein).\n'
        "${compose[@]}" build
    fi
    if ! "${compose[@]}" up -d --no-build --pull never --wait --wait-timeout 30; then
        "${compose[@]}" logs --tail 25 || true
        fail "Start fehlgeschlagen. Bereits gestartete Simulatoren mit Stop-Testserver.ps1 stoppen."
    fi
    # Der lokale Steuersocket allein beweist weder WLAN-Erreichbarkeit noch mDNS.
    ready=false
    for attempt in {1..15}; do
        if "${compose[@]}" exec -T simulator python -m lab.ctl show >/dev/null 2>&1 \
            && "${compose[@]}" exec -T simulator python -c \
            'import json,socket; c=json.load(open("/config/config.json")); socket.create_connection((c["bind_address"],c["port"]),1).close()' >/dev/null 2>&1; then
            ready=true
            break
        fi
        sleep 1
    done
    if ! "$ready"; then
        "${compose[@]}" logs --tail 25 || true
        fail "Lokaler Starttest fehlgeschlagen. Bereits gestartete Simulatoren mit Stop-Testserver.ps1 stoppen."
    fi
    "${compose[@]}" ps
done
printf 'Lokaler Starttest erfolgreich. WLAN/mDNS und mTLS mit Android separat prüfen.\n'
