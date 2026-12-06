#!/usr/bin/env bash
# D8a: lokaler GStreamer-/Opus-Vorabtest ohne Kamera, Mikrofon oder Netz.
set -Eeuo pipefail
umask 077
python_bin=/opt/babycam/venv/bin/python
out=$(mktemp -d "$HOME/babycam-D8a.XXXXXXXX")
log="$out/preflight.log"
trap 'rc=$?; printf "Exit-Code: %s\nLog: %s\n" "$rc" "$log"' EXIT
(
    date -Ins
    echo "D8a – synthetischer Opus-Rundlauf, keine Hardwareaufnahme"
    "$python_bin" -c 'import gi; gi.require_version("Gst", "1.0"); from gi.repository import Gst; Gst.init(None); print(Gst.version_string())'
    gst-launch-1.0 --version
    for element in appsrc appsink audiotestsrc audioconvert opusenc opusdec fakesink; do
        gst-inspect-1.0 "$element" > /dev/null
        printf 'Element vorhanden: %s\n' "$element"
    done
    echo "S32LE mono, 48 kHz, 100 synthetische 20-ms-Blöcke; Opus 32 kbit/s"
    timeout --kill-after=3s 20s gst-launch-1.0 -m \
        audiotestsrc num-buffers=100 samplesperbuffer=960 wave=sine ! \
        audio/x-raw,format=S32LE,rate=48000,channels=1 ! \
        audioconvert ! audio/x-raw,format=S16LE,rate=48000,channels=1 ! \
        opusenc bitrate=32000 frame-size=20 ! opusdec ! \
        audio/x-raw,rate=48000,channels=1 ! fakesink sync=false
    echo "D8a synthetischer Codec-Rundlauf erfolgreich"
) 2>&1 | tee "$log"
