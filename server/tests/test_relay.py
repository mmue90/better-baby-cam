import hashlib
import hmac
import base64
import json
import tempfile
import unittest
from pathlib import Path
from aiohttp import WSServerHandshakeError
from aiohttp.test_utils import TestClient, TestServer
from relay import Relay, authorized, load_config, turn_config, credentials

TOKENS = {"child": "a"*64, "parent": "b"*64, "other": "c"*64, "other2": "d"*64}
PEERS = {"child": "parent", "parent": "child", "other": "other2", "other2": "other"}
CFG = {"bind_ip": "127.0.0.1", "public_ip": "127.0.0.1", "hostname": "localhost",
       "devices": {k: {"token_sha256": hashlib.sha256(v.encode()).hexdigest(),
                       "peers": [PEERS[k]]} for k,v in TOKENS.items()}}
SECRET = "e"*64


def headers(device):
    return {"X-Device-ID": device, "Authorization": "Bearer " + TOKENS[device]}


class ConfigTests(unittest.TestCase):
    def test_auth(self):
        self.assertTrue(authorized(CFG["devices"], "child", "Bearer " + TOKENS["child"]))
        self.assertFalse(authorized(CFG["devices"], "parent", "Bearer " + TOKENS["child"]))
        self.assertFalse(authorized(CFG["devices"], "unknown", "Bearer " + TOKENS["child"]))

    def test_credentials(self):
        result = credentials(SECRET, "localhost", "child", 1000)
        self.assertEqual(result["username"], "4600:child")
        self.assertEqual(result["expires_at"], 4600)
        self.assertEqual(result["credential"], base64.b64encode(
            hmac.new(SECRET.encode(), b"4600:child", "sha1").digest()).decode())

    def test_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory/"config.json").write_text(json.dumps(CFG))
            (directory/"turn.secret").write_text(SECRET)
            self.assertEqual(load_config(directory), (CFG, SECRET))
            invalid = json.loads(json.dumps(CFG))
            invalid["devices"]["child"]["peers"] = ["other"]
            (directory/"config.json").write_text(json.dumps(invalid))
            with self.assertRaises(ValueError):
                load_config(directory)
        config = turn_config(CFG, SECRET)
        self.assertIn("use-auth-secret", config)
        self.assertIn("cli=0", config)
        self.assertIn("dtls=0", config)
        self.assertIn("web-admin=0", config)
        self.assertIn("allocation-default-address-family=ipv4", config)
        self.assertNotIn("no-auth", config)
        self.assertNotIn("denied-peer-ip=::-", config)
        self.assertIn("denied-peer-ip=::1-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff", config)


class RelayTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = TestClient(TestServer(Relay(CFG, SECRET).app()))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()

    async def connect(self, device):
        ws = await self.client.ws_connect("/relay/v1", headers=headers(device))
        self.assertEqual(await ws.receive_json(timeout=2), {"version":1,"type":"ready"})
        return ws

    async def test_routing(self):
        child = await self.connect("child")
        parent = await self.connect("parent")
        await child.send_json({"version":1,"type":"signal","to":"parent","payload":"test"})
        self.assertEqual(await parent.receive_json(timeout=2),
                         {"version":1,"type":"signal","from":"child","payload":"test"})
        await child.send_json({"version":1,"type":"signal","to":"other","payload":"test"})
        self.assertEqual((await child.receive_json(timeout=2))["code"], "forbidden")
        await parent.close()
        await child.send_json({"version":1,"type":"signal","to":"parent","payload":"test"})
        self.assertEqual((await child.receive_json(timeout=2))["code"], "peer_unavailable")

    async def test_auth_duplicate_and_credentials(self):
        with self.assertRaises(WSServerHandshakeError) as err:
            await self.client.ws_connect("/relay/v1")
        self.assertEqual(err.exception.status, 401)
        child = await self.connect("child")
        with self.assertRaises(WSServerHandshakeError) as err:
            await self.client.ws_connect("/relay/v1", headers=headers("child"))
        self.assertEqual(err.exception.status, 409)
        await child.send_json({"version":1,"type":"turn_credentials"})
        self.assertEqual((await child.receive_json(timeout=2))["type"], "turn_credentials")
        await child.send_json({"version":1,"type":"turn_credentials"})
        self.assertEqual((await child.receive_json(timeout=2))["code"], "rate_limited")

    async def test_spoof_rejected(self):
        ws = await self.connect("child")
        await ws.send_json({"version":1,"type":"signal","from":"parent","to":"parent","payload":"x"})
        await ws.receive(timeout=2)
        self.assertEqual(ws.close_code, 1007)
