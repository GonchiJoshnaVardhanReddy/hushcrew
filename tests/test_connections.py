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

    async def test_embedding_recall_is_local_scoped_and_optional(self):
        import memory, os
        agent=dict(role="access",lessons=[
            dict(id="n",text="Manager confirmation",scope="All workflows",pinned=False),
            dict(id="x",text="Unrelated private note",scope="AI security",pinned=True),
            dict(id="y",text="Old note",scope="All workflows",expires="2001-01-01",pinned=True)])
        case=dict(title="Consent",group="Access review",notes="Pending")
        calls=[]
        def respond(request):
            self.assertEqual(request.url.host,"127.0.0.1")
            calls.append(request.url.path)
            if request.url.path=="/api/tags":
                return httpx.Response(200,json={"models":[{"name":"local-test"}]})
            self.assertEqual(json.loads(request.content)["input"][1:],["Manager confirmation"])
            return httpx.Response(200,json={"embeddings":[[1,0],[.96,.02]]})
        with patch.dict(os.environ,HUSHCREW_LOCAL_EMBEDDINGS="local-test"),patch(
                "providers.client",side_effect=lambda:httpx.AsyncClient(transport=httpx.MockTransport(respond))):
            self.assertIsNone(await memory.embedding_scores(dict(provider="api"),agent,case,""))
            self.assertFalse(calls)
            scores=await memory.embedding_scores(dict(provider="ollama"),agent,case,"")
            self.assertEqual([row["id"] for row in memory.recall(agent,case,scores=scores)],["n"])
            self.assertEqual(calls,["/api/tags","/api/embed"])
            with patch("providers.models",return_value=[]):
                self.assertIsNone(await memory.embedding_scores(dict(provider="ollama"),agent,case,""))

    async def test_embedding_failure_falls_back_to_terms(self):
        import memory, os
        agent=dict(role="access",lessons=[
            dict(id="n",text="Consent required",scope="All workflows",pinned=False)])
        case=dict(title="Consent",group="Access review",notes="Pending")
        for failure in (domain.Problem("Unavailable"),httpx.ConnectError("Offline"),TimeoutError()):
            with self.subTest(failure=type(failure).__name__),patch.dict(
                    os.environ,HUSHCREW_LOCAL_EMBEDDINGS="local-test"),patch(
                    "providers.models",side_effect=failure):
                scores=await memory.embedding_scores(dict(provider="ollama"),agent,case,"")
                self.assertIsNone(scores)
                self.assertEqual([n["id"] for n in memory.recall(agent,case,scores=scores)],["n"])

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

