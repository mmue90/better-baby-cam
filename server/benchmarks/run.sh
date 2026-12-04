#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
# Optional bereits geladenes GHCR-Image unverändert messen.
if [ -z "${RELAY_BENCH_IMAGE:-}" ]; then
  docker build -t babycam-relay-benchmark server
  export RELAY_BENCH_IMAGE=babycam-relay-benchmark
fi
python3 server/benchmarks/benchmark.py --image "$RELAY_BENCH_IMAGE" "$@"
