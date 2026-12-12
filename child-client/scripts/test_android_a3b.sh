#!/usr/bin/env bash
# A3b: Vorprüfung und einmaliger synthetischer Sender für die Android-App.
# Keine Installation, keine Konfigurationsänderung, keine Medienaufzeichnung.
set -Eeuo pipefail
umask 077
if [[ $# -lt 3 || $# -gt 4 || ( "$1" != check && "$1" != run && "$1" != cleanup ) ]]; then
    echo "Aufruf: bash test_android_a3b.sh {check|run|cleanup} CONFIG SMARTPHONE_IPV4 [WLAN_INTERFACE]" >&2
    exit 2
fi
if (( EUID == 0 )); then
    echo "Als normaler Laborbenutzer ausführen, nicht als root." >&2
    exit 2
fi
mode="$1"
config="$2"
client="$3"
iface="${4:-wlan0}"
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
py=/opt/babycam/venv/bin/python
if [[ ! -x "$py" || ! -r "$config" ]]; then
    echo "Babycam-venv oder Labor-Konfiguration fehlt." >&2
    exit 2
fi
for tool in ip timeout tee mktemp; do
    command -v "$tool" >/dev/null || { echo "Werkzeug fehlt: $tool" >&2; exit 2; }
done
if [[ "$mode" == cleanup ]] && ! command -v gdb >/dev/null; then
    echo "Cleanup-Diagnose benötigt gdb. Keine automatische Installation." >&2
    exit 2
fi
unset GST_DEBUG GST_DEBUG_FILE GST_DEBUG_DUMP_DOT_DIR SSLKEYLOGFILE
export PYTHONPATH="$root/scripts/a3b_support:$root/src"
export PYTHONNOUSERSITE=1
log="$(mktemp "$HOME/babycam-A3b.XXXXXXXX.log")"
# Keine PKI-Dateien/SDP exportieren. GDB-Diagnose kann lokale Pfade und Adressen enthalten.
set +e
(
    set -Eeuo pipefail
    printf 'A3b checkout mode=%s\n' "$mode"
    date --iso-8601=seconds
    if [[ -d "$root/../.git" || -f "$root/../.git" ]] && command -v git >/dev/null; then
        git -C "$root/.." rev-parse HEAD || echo "Git-Revision nicht verfügbar"
    else
        echo "Synchronisierter child-client-Ordner ohne Git-Metadaten"
    fi
    "$py" - "$config" "$client" "$iface" "$root" <<'PY'
import hashlib
import ipaddress
import json
import re
import subprocess
import sys
from pathlib import Path

import cryptography
from lab import pki, protocol, security, webrtc_sender
from lab.security import read_config, tls_context
from babycam.media import webrtc_lab

def check():
    config_path, client, iface, root = sys.argv[1:]
    config = read_config(config_path)
    bind = config["bind_address"]
    networks = [ipaddress.ip_network(n) for n in
                ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16")]
    addresses = [ipaddress.IPv4Address(x) for x in (bind, client)]
    if not all(any(a in n for n in networks) for a in addresses) or addresses[0] == addresses[1]:
        raise RuntimeError("private_distinct_ipv4_required")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,15}", iface) or iface.startswith("-"):
        raise RuntimeError("invalid_interface")
    if not ((Path("/sys/class/net") / iface / "wireless").is_dir()
            or (Path("/sys/class/net") / iface / "phy80211").exists()):
        raise RuntimeError("wifi_interface_not_confirmed")
    rows = json.loads(subprocess.check_output(
        ["ip", "-j", "-4", "addr", "show", "dev", iface], text=True, timeout=3))
    if not any(a.get("local") == bind for row in rows for a in row.get("addr_info", [])):
        raise RuntimeError("bind_not_on_wifi")
    route = json.loads(subprocess.check_output(
        ["ip", "-j", "-4", "route", "get", client], text=True, timeout=3))
    if (len(route) != 1 or route[0].get("dev") != iface or route[0].get("gateway")
            or route[0].get("prefsrc", route[0].get("src")) != bind):
        raise RuntimeError("direct_wifi_route_not_confirmed")
    if not config["allowed_clients"]:
        raise RuntimeError("empty_client_allowlist")
    tls_context(config)
    gst, _, _, _ = webrtc_lab.load_gst(True)
    for module, rel in (
        (webrtc_lab, "src/babycam/media/webrtc_lab.py"),
        (webrtc_sender, "scripts/a3b_support/lab/webrtc_sender.py"),
        (pki, "scripts/a3b_support/lab/pki.py"),
        (protocol, "scripts/a3b_support/lab/protocol.py"),
        (security, "scripts/a3b_support/lab/security.py"),
    ):
        source = Path(module.__file__).resolve()
        if source != (Path(root) / rel).resolve():
            raise RuntimeError("wrong_module_source")
        print(rel + " sha256=" + hashlib.sha256(source.read_bytes()).hexdigest())
    print("python=" + sys.version.split()[0])
    print("cryptography=" + cryptography.__version__)
    print(gst.version_string())
    print("A3b preflight: lokale WLAN-Route, TLS-Konfiguration und Sender-Plugins OK")

try:
    check()
except Exception as exc:
    # Keine fremden Ausnahmeinhalte (Pfade, Zertifikate, Adressen) ausgeben.
    known = {
        "private_distinct_ipv4_required", "invalid_interface", "wifi_interface_not_confirmed",
        "bind_not_on_wifi", "direct_wifi_route_not_confirmed", "empty_client_allowlist",
        "wrong_module_source",
    }
    reason = str(exc) if isinstance(exc, RuntimeError) and str(exc) in known else type(exc).__name__
    print("A3b preflight fehlgeschlagen: " + reason, file=sys.stderr)
    sys.exit(1)
PY
    if [[ "$mode" == run ]]; then
        timeout --kill-after=5s 160s "$py" -m lab.webrtc_sender \
            --config "$config" --client-address "$client"
    elif [[ "$mode" == cleanup ]]; then
        # Nur synthetischer Diagnoseversuch. Beim ersten Critical anhalten,
        # Stack ohne Argumentwerte ausgeben und NICHT weiterlaufen lassen.
        # Keine Core-Datei oder Speicherabbilder anfordern.
        ulimit -c 0
        export DEBUGINFOD_URLS=""
        printf '%s\n' 'A3b Cleanup-Diagnose: GDB; erster GLib/GStreamer-Critical absichtlich fatal.'
        timeout --kill-after=5s 180s gdb --batch --nx --return-child-result \
            -iex 'set auto-load off' \
            -iex 'set debuginfod enabled off' \
            -ex 'set pagination off' \
            -ex 'set confirm off' \
            -ex 'set print frame-arguments none' \
            -ex 'set print thread-events off' \
            -ex 'set disable-randomization off' \
            -ex 'set startup-with-shell off' \
            -ex 'set environment G_DEBUG fatal-criticals' \
            -ex run -x "$root/scripts/a3b_cleanup_backtrace.gdb" \
            --args "$py" -m lab.webrtc_sender --config "$config" --client-address "$client"
    fi
) 2>&1 | tee "$log"
rcs=("${PIPESTATUS[@]}")
set -e
rc="${rcs[0]}"
if (( rcs[1] != 0 )); then rc=1; fi
printf 'A3b runner exit=%s\n' "$rc" | tee -a "$log"
printf 'Log: %s\n' "$log"
exit "$rc"
