#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cmake -S "$root/native" -B "${1:?Build-Verzeichnis fehlt}" -DBC_AUDIO="${2:-OFF}"
cmake --build "$1" --parallel 2
(cd "$1" && ctest --output-on-failure)
