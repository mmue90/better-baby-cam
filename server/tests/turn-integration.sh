#!/bin/bash
set -euo pipefail
tmp=$(mktemp -d)
network=""
container=""
cleanup() {
  if [ -n "$container" ]; then docker logs "$container" || true; docker rm -f "$container" >/dev/null || true; fi
  if [ -n "$network" ]; then docker network rm "$network" >/dev/null || true; fi
  rm -rf "$tmp"
}
trap cleanup EXIT
# RFC 5737: Dokumentationsnetz, ausschließlich internes Docker-Netz, keine Portfreigaben.
network=$(docker network create --internal --subnet 192.0.2.0/24 "babycam-turn-ci-$$")
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=relay.test \
  -addext subjectAltName=DNS:relay.test,IP:192.0.2.10 \
  -keyout "$tmp/tls.key" -out "$tmp/tls.crt" >/dev/null 2>&1
python3 - "$tmp" <<'PY'
import hashlib, json, pathlib, sys
p = pathlib.Path(sys.argv[1])
devices = {k: {"token_sha256": hashlib.sha256((v*64).encode()).hexdigest(), "peers": [peer]}
           for k,v,peer in [("child","a","parent"),("parent","b","child"),("quota","c","quota-peer"),("quota-peer","d","quota")]}
(p/"config.json").write_text(json.dumps(dict(bind_ip="192.0.2.10", public_ip="192.0.2.10", hostname="relay.test", devices=devices)))
(p/"turn.secret").write_text("e"*64)
PY
chmod 755 "$tmp"
chmod 644 "$tmp/"*
container=$(docker run -d --network "$network" --ip 192.0.2.10 --init --read-only --cap-drop ALL \
  --security-opt no-new-privileges --tmpfs /tmp:rw,noexec,nosuid,nodev,size=16m,mode=1777 \
  --memory 256m --cpus 1 --pids-limit 64 \
  --mount "type=bind,src=$tmp,dst=/config,readonly" babycam-relay-ci)
for i in $(seq 1 30); do
  if docker exec "$container" python3 /app/relay.py health; then break; fi
  sleep 1
done
docker exec "$container" python3 /app/relay.py health
docker exec "$container" turnserver --version 2>&1 | grep -Fx 4.19.2
# Testcode nur im separaten, unprivilegierten Testcontainer.
docker run --rm --network "$network" --ip 192.0.2.20 --read-only --cap-drop ALL \
  --security-opt no-new-privileges \
  --mount "type=bind,src=$PWD/server/tests,dst=/tests,readonly" \
  --mount "type=bind,src=$tmp/tls.crt,dst=/config/tls.crt,readonly" \
  --entrypoint python3 babycam-relay-ci /tests/turn_integration.py
