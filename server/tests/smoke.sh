#!/bin/bash
set -euo pipefail
tmp=$(mktemp -d)
container=""
cleanup() {
  if [ -n "$container" ]; then docker logs "$container" || true; docker rm -f "$container" >/dev/null || true; fi
  rm -rf "$tmp"
}
trap cleanup EXIT
# Nur synthetische Testidentitäten.
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=localhost \
  -addext subjectAltName=DNS:localhost,IP:127.0.0.1 \
  -keyout "$tmp/tls.key" -out "$tmp/tls.crt" >/dev/null 2>&1
python3 - "$tmp" <<'PY'
import hashlib, json, pathlib, sys
p = pathlib.Path(sys.argv[1])
devices = {k: {"token_sha256": hashlib.sha256((v*64).encode()).hexdigest(), "peers": [peer]}
           for k,v,peer in [("child","a","parent"),("parent","b","child")]}
(p/"config.json").write_text(json.dumps(dict(bind_ip="127.0.0.1", public_ip="127.0.0.1", hostname="localhost", devices=devices)))
(p/"turn.secret").write_text("e"*64)
PY
chmod 755 "$tmp"
chmod 644 "$tmp/"*
container=$(docker run -d --network host --init --read-only --cap-drop ALL \
  --security-opt no-new-privileges --tmpfs /tmp:rw,noexec,nosuid,nodev,size=16m,mode=1777 \
  --mount "type=bind,src=$tmp,dst=/config,readonly" babycam-relay-ci)
for i in $(seq 1 30); do
  if curl --silent --fail --cacert "$tmp/tls.crt" https://127.0.0.1:8443/healthz; then break; fi
  sleep 1
done
curl --silent --fail --cacert "$tmp/tls.crt" https://127.0.0.1:8443/healthz
docker exec "$container" python3 /app/relay.py health
docker exec "$container" turnutils_stunclient -p 3478 127.0.0.1
docker exec -i "$container" python3 - <<'PY'
import asyncio, ssl
from aiohttp import ClientSession
async def run():
    ctx = ssl.create_default_context(cafile="/config/tls.crt")
    async with ClientSession() as session:
        async with session.ws_connect("wss://127.0.0.1:8443/relay/v1", ssl=ctx, headers={
            "X-Device-ID": "child", "Authorization": "Bearer " + "a"*64}) as child:
            assert (await child.receive_json(timeout=3))["type"] == "ready"
            await child.send_json({"version":1,"type":"turn_credentials"})
            assert (await child.receive_json(timeout=3))["type"] == "turn_credentials"
asyncio.run(run())
PY
docker exec "$container" sh -c 'kill -TERM "$(cat /tmp/turn.pid)"'
status=$(timeout 15 docker wait "$container")
test "$status" != 0
