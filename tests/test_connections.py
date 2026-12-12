"""Contract tests with an ephemeral issuer key and an in-process HTTP MCP service."""
import json
import time
import unittest
from unittest.mock import patch

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp.server.fastmcp import FastMCP

import connectors
import domain
import providers


class Connections(unittest.IsolatedAsyncioTestCase):
    async def test_plan_exchange_refresh_catalog_and_inference(self):
        s=domain.initial()
        s.update(provider="plan",model="sample")
        txn,_=providers.start(s,"http://127.0.0.1:8741/auth/callback")
        plan=s["private"]["plan"]
        plan["client_id"]="test-client"
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        jwk=json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
        jwk.update(kid="test",alg="RS256")
        identity=jwt.encode(dict(aud=plan["client_id"],iss=providers.ISSUER,
                  nonce=txn["nonce"],sub="test-person",iat=int(time.time()),exp=int(time.time())+600),
                  key,algorithm="RS256",headers={"kid":"test"})

        def respond(req):
            if req.url.path.endswith("jwks.json"):
                return httpx.Response(200,json={"keys":[jwk]})
            if req.url.path.endswith("token"):
                if b"grant_type=refresh_token" in req.content:
                    return httpx.Response(200,json=dict(access_token="renewed",refresh_token="rotated"))
                return httpx.Response(200,json=dict(access_token="old",refresh_token="test",expires_in=20,
                                      id_token=identity,scope=providers.DIRECT))
            self.assertEqual(req.headers["Authorization"],"Bearer renewed")
            if req.url.path.endswith("models"):
                return httpx.Response(200,json={"models":[{"visibility":"list","slug":"sample","display_name":"Sample"}]})
            payload=json.loads(req.content)
            self.assertNotIn("max_output_tokens",payload)
            self.assertTrue(payload["stream"])
            self.assertFalse(payload["store"])
            return httpx.Response(200,text='data: {"type":"response.output_text.delta","delta":"Test"}\n\ndata: {"type":"response.completed","response":{}}\n\n')
        with patch("providers.client",side_effect=lambda:httpx.AsyncClient(transport=httpx.MockTransport(respond))):
            await providers.exchange(plan,txn,"sample-code")
            self.assertEqual((await providers.models(s,"plan"))[0]["id"],"sample")
            self.assertEqual(plan["refresh_token"],"rotated")
            self.assertEqual(await providers.complete(s,"summary",{}),("Test",0))
        self.assertNotIn("renewed",str(domain.public(s)))

    async def test_http_connector(self):
        server=FastMCP("Policies",stateless_http=True,json_response=True,log_level="ERROR")

        @server.resource("demo://records/access")
        def access() -> str:
            return "Access review schedule"

        @server.tool()
        def display_only() -> str:
            raise AssertionError("Tool calls are disabled")

        service=server.streamable_http_app()
        conn=dict(url="http://127.0.0.1:9000/mcp",id="test",bearer="")
        async with server.session_manager.run():
            with patch.object(connectors,"ResourceTransport",return_value=httpx.ASGITransport(app=service)):
                catalog=await connectors.browse(conn)
                self.assertEqual(catalog["tools"],["display_only"])
                doc=await connectors.browse(conn,catalog["resources"][0]["uri"])
                self.assertEqual(doc["text"],"Access review schedule")

