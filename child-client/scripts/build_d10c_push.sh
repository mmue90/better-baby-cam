#!/usr/bin/env bash
set -euo pipefail
cc -std=c11 -O2 -Wall -Wextra -Werror -fPIC -shared -Wl,-z,defs \
  "$(dirname "$0")/d10c_push.c" -o "$1" \
  -l:libgstreamer-1.0.so.0 -l:libgobject-2.0.so.0 -l:libglib-2.0.so.0
