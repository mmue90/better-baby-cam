#!/usr/bin/env bash
# Synthetischer Zeitvergleich ohne Kamera, Mikrofon oder Netzwerk.
set -euo pipefail
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
bash "$(dirname "$0")/build_d10c_push.sh" "$tmp/push.so"
python3 - "$tmp/push.so" >"$tmp/result" <<'PY'
import ctypes as c
import sys
import time

gst = c.CDLL("libgstreamer-1.0.so.0")
gst.gst_init(None, None)
trace = c.CDLL(sys.argv[1])
assert trace.d10c_start()
gst.gst_parse_launch.restype = c.c_void_p
pipeline = c.c_void_p(
    gst.gst_parse_launch(
        b"fakesrc name=video_encoded num-buffers=3 ! "
        b"identity name=video_rtp sleep-time=20000 ! fakesink name=peer sync=false",
        None,
    )
)
assert pipeline and gst.gst_element_set_state(pipeline, 4)
time.sleep(1)
gst.gst_element_set_state(pipeline, 1)
gst.gst_object_unref(pipeline)
trace.d10c_report()
PY
cat "$tmp/result"
awk '/^v5_push video_encoded / && $6-$7 >= 15000000 && $8==0 {n++}
     /^v5_push video_rtp / {m++}
     /^v5_push peer .* 2 / {k++}
     END {exit !(n==3 && m==3 && k==3)}' "$tmp/result"
