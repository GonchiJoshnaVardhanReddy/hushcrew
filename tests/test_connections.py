"""Contract tests with an ephemeral issuer key and an in-process HTTP MCP service."""
import json
import time
import unittest
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, patch

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp.server.fastmcp import FastMCP

from hushcrew.integrations import connectors
from hushcrew.core import domain
from hushcrew.integrations import providers
from hushcrew.access import model_policy


class SplitReply(httpx.AsyncByteStream):
    """Send the test server's actual JSON-RPC response as a fragmented SSE message."""

    def __init__(self, body):
        self.body = body

    async def __aiter__(self):
        yield b": ready\r"
        yield b"\nevent: message\r\ndata: "
        for i in range(0, len(self.body), 7):
            yield self.body[i:i+7]
        yield b"\r\n\r"
        yield b"\n"


class Connections(unittest.IsolatedAsyncioTestCase):
    @staticmethod
    def local_state(agent, case):
        state = domain.initial()
        state.update(provider="ollama")
        scope = state["boundary"]["workspace"]
        agent.update(active=True, spaceId=scope)
        case.update(id="fixture", spaceId=scope, protection="Standard")
        for note in agent["lessons"]:
            note.update(source="Owner note", spaceId=scope)
        return state

    async def test_embedding_requires_workspace_before_discovery_and_after_refresh(self):
        import os
        from hushcrew.agents import memory
        agent = dict(lessons=[dict(id="n", text="Private", scope="All workflows")])
        case = dict(title="Record", group="Access review", notes="Sample")
        state = self.local_state(agent, case)
        async def change(*args):
            agent["lessons"][0]["spaceId"] = "foreign"
            return [{"id":"local"}]
        with patch.dict(os.environ,HUSHCREW_LOCAL_EMBEDDINGS="local"), patch(
                "hushcrew.integrations.providers.models",side_effect=change) as models, patch(
                "hushcrew.integrations.providers.client") as client:
            with self.assertRaises(domain.Problem):
                await memory.embedding_scores(dict(provider="ollama"), agent, case, "")
            with self.assertRaises(domain.Problem):
                await memory.embedding_scores(state, agent, dict(case, spaceId="other"), "")
            models.assert_not_called()
            self.assertIsNone(await memory.embedding_scores(state, agent, case, ""))
            models.assert_awaited_once()
            client.assert_not_called()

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
            message = dict(type="message", role="assistant", content=[dict(type="output_text", text="Test")])
            finish = dict(type="response.completed", response=dict(status="completed", output=[message]))
            return httpx.Response(200, headers={"Content-Type": "text/event-stream"},
                text='data: {"type":"response.output_text.delta","delta":"Test"}\n\ndata: '+json.dumps(finish)+'\n\n')
        with patch("hushcrew.integrations.providers.client",side_effect=lambda:httpx.AsyncClient(transport=httpx.MockTransport(respond))):
            await providers.exchange(plan,txn,"sample-code")
            self.assertEqual((await providers.models(s,"plan"))[0]["id"],"sample")
            self.assertEqual(plan["refresh_token"],"rotated")
            self.assertEqual(await providers.complete(model_policy.adapter(s,"chat","sample"),"summary",{}),("Test",0))
        self.assertNotIn("renewed",str(domain.public(s)))

    async def test_embedding_recall_is_local_scoped_and_optional(self):
        from hushcrew.agents import memory
        import os
        agent=dict(role="access",lessons=[
            dict(id="n",text="Manager confirmation",scope="All workflows",pinned=False),
            dict(id="x",text="Unrelated private note",scope="AI security",pinned=True),
            dict(id="y",text="Old note",scope="All workflows",expires="2001-01-01",pinned=True)])
        case=dict(title="Consent",group="Access review",notes="Pending")
        state=self.local_state(agent,case)
        calls=[]
        def respond(request):
            self.assertEqual(request.url.host,"127.0.0.1")
            calls.append(request.url.path)
            if request.url.path=="/api/tags":
                return httpx.Response(200,json={"models":[{"name":"local-test"}]})
            self.assertEqual(json.loads(request.content)["input"][1:],["Manager confirmation"])
            return httpx.Response(200,json={"embeddings":[[1,0],[.96,.02]]})
        with patch.dict(os.environ,HUSHCREW_LOCAL_EMBEDDINGS="local-test"),patch(
                "hushcrew.integrations.providers.client",side_effect=lambda:httpx.AsyncClient(transport=httpx.MockTransport(respond))):
            self.assertIsNone(await memory.embedding_scores(dict(provider="api"),agent,case,""))
            self.assertFalse(calls)
            scores=await memory.embedding_scores(state,agent,case,"")
            self.assertEqual([row["id"] for row in memory.recall(agent,case,scores=scores)],["n"])
            self.assertEqual(calls,["/api/tags","/api/embed"])
            with patch("hushcrew.integrations.providers.models",return_value=[]):
                self.assertIsNone(await memory.embedding_scores(state,agent,case,""))

    async def test_embedding_failure_falls_back_to_terms(self):
        from hushcrew.agents import memory
        import os
        agent=dict(role="access",lessons=[
            dict(id="n",text="Consent required",scope="All workflows",pinned=False)])
        case=dict(title="Consent",group="Access review",notes="Pending")
        state=self.local_state(agent,case)
        for failure in (domain.Problem("Unavailable"),httpx.ConnectError("Offline"),TimeoutError()):
            with self.subTest(failure=type(failure).__name__),patch.dict(
                    os.environ,HUSHCREW_LOCAL_EMBEDDINGS="local-test"),patch(
                    "hushcrew.integrations.providers.models",side_effect=failure):
                scores=await memory.embedding_scores(state,agent,case,"")
                self.assertIsNone(scores)
                self.assertEqual([n["id"] for n in memory.recall(agent,case,scores=scores)],["n"])

    async def test_http_connector(self):
        for json_response in (True, False):
            with self.subTest(json_response=json_response):
                await self.exercise_http_connector(json_response)

    async def exercise_http_connector(self, json_response):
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
            local = httpx.ASGITransport(app=service)

            async def serve(request):
                response = await local.handle_async_request(request)
                if json_response or response.status_code != 200:
                    return response
                try:
                    payload = await response.aread()
                finally:
                    await response.aclose()
                return httpx.Response(200, headers={"Content-Type": "text/event-stream"},
                                      stream=SplitReply(payload))

            with patch.object(httpx.AsyncHTTPTransport, "handle_async_request", side_effect=serve):
                catalog=await connectors.browse(conn)
                self.assertEqual(catalog["tools"],["display_only"])
                resource = catalog["resources"][0]
                doc=await connectors.browse(conn, resource["uri"], resource["stamp"])
                self.assertEqual(doc["text"],"Access review schedule")


    async def test_model_routes_refuse_unapproved_providers_before_io(self):
        s = domain.initial()
        s.update(provider="api", model="demo", modelAccess=dict(model_policy.DEFAULT, cases="local"))
        with patch("hushcrew.integrations.providers.client") as client:
            for provider in ("guided", "api", "plan", "", "unknown"):
                with self.subTest(provider=provider), self.assertRaises(domain.Problem):
                    await providers.complete(dict(s, provider=provider, purpose="cases"), "test", {})
            with self.assertRaises(domain.Problem):
                await providers.complete(dict(s, provider="ollama"), "test", {})
            with self.assertRaises(domain.Problem):
                await providers.headers(s, "unknown")
            client.assert_not_called()

    async def test_ollama_rechecks_and_rejects_remote_or_action_responses(self):
        s = domain.initial()
        s.update(provider="ollama", model="local")
        for failure in ("remote", "tools", "incomplete", "changed", "role"):
            calls = []
            adapter = model_policy.adapter(s,"cases","local")

            def respond(request):
                calls.append(request.url.path)
                self.assertEqual(request.url.host, "127.0.0.1")
                if request.url.path.endswith("tags"):
                    if failure == "changed":
                        adapter["modelAccess"]["cases"] = "off"
                    return httpx.Response(200,json={"models":[{"name":"local","remote_model":failure=="remote"}]})
                return httpx.Response(200,json={"message":{"role":"user" if failure=="role" else "assistant",
                    "content":"draft","tool_calls":[{}] if failure=="tools" else []},"done":failure!="incomplete"})

            with self.subTest(failure=failure), patch("hushcrew.integrations.providers.client",side_effect=lambda:
                    httpx.AsyncClient(transport=httpx.MockTransport(respond))), self.assertRaises(domain.Problem):
                await providers.complete(adapter, "test", {})
            self.assertEqual(len(calls), 1 if failure in ("changed","remote") else 2)

    async def test_embedding_permission_rechecked_before_sending_notes(self):
        from hushcrew.agents import memory
        import os
        agent = dict(lessons=[dict(id="n", text="Private", scope="All workflows")])
        case = dict(title="Record",group="Access review",notes="Sample")
        state = self.local_state(agent,case)
        state["modelAccess"] = dict(model_policy.DEFAULT,embeddings=False)
        async def change(*args):
            state["modelAccess"]["notes"] = False
            return [{"id":"local"}]
        with patch.dict(os.environ,HUSHCREW_LOCAL_EMBEDDINGS="local"), patch(
                "hushcrew.integrations.providers.models",side_effect=change) as models, patch("hushcrew.integrations.providers.client") as client:
            self.assertIsNone(await memory.embedding_scores(state,agent,case,""))
            models.assert_not_called()
            state["modelAccess"]["embeddings"] = True
            self.assertIsNone(await memory.embedding_scores(state,agent,case,""))
            models.assert_awaited_once()
            client.assert_not_called()

    async def test_cloud_stream_rejects_nontext_items_and_limits_bytes(self):
        data = 'data: {"type":"response.output_text.delta","delta":"Draft"}\n\n'
        headers = {"Content-Type": "text/event-stream"}
        for event in ({"type":"response.output_item.added","item":{"type":"function_call"}},
                      {"type":"response.completed","response":{"status":"failed"}},
                      {"type":"response.completed","response":{"status":"completed","output":[{"type":"mcp_call"}]}}):
            with self.assertRaises(domain.Problem):
                await providers.cloud_text(httpx.Response(200, headers=headers, text=data+"data: "+json.dumps(event)+"\n\n"))
        with patch.object(providers,"RESPONSE_LIMIT",16), self.assertRaises(domain.Problem):
            await providers.cloud_text(httpx.Response(200, headers=headers, content=b"x"*17))
        with self.assertRaises(domain.Problem):
            await providers.cloud_text(httpx.Response(200, headers=headers, text=data))

    async def test_resource_identity_and_mime_must_match(self):
        server = Obj(capabilities=Obj(resources=True,tools=False),
                     serverInfo=Obj(name="Sample",version="1"),protocolVersion="v1")
        resource = Obj(uri="demo://records/one",name="Policy",mimeType="text/plain")
        conn = dict(id="c",url="https://example.org/mcp")
        session = AsyncMock()
        session.initialize.return_value = server
        session.list_resources.return_value = Obj(resources=[resource],nextCursor=None)
        with patch.object(connectors,"ClientSession") as make:
            make.return_value.__aenter__.return_value=session
            result = await connectors.catalog([None,None], "", conn, "")
            stamp = result["resources"][0]["stamp"]
            async def read():
                return await connectors.catalog([None,None], resource.uri, conn, stamp)
            resource.name = "Changed"
            self.assertEqual(await read(), {})
            resource.name = "Policy"
            server.serverInfo.version = "2"
            with self.assertRaises(domain.Problem):
                await read()
            server.serverInfo.version = "1"
            session.read_resource.assert_not_awaited()
            for difference in (dict(uri="demo://records/other"),dict(mimeType="image/png"),dict(text=None)):
                response = dict(uri=resource.uri,mimeType="text/plain",text="Content")
                response.update(difference)
                session.read_resource.return_value=Obj(contents=[Obj(**response)])
                with self.assertRaises(domain.Problem):
                    await read()
            conn["url"]="https://another.example.org/mcp"
            with self.assertRaises(domain.Problem):
                await connectors.browse(conn)

    async def test_transport_binds_exact_path_and_byte_limit(self):
        url = httpx.URL("http://127.0.0.1:9898/mcp")
        transport = connectors.ResourceTransport(url)
        self.addAsyncCleanup(transport.aclose)
        with patch.object(httpx.AsyncHTTPTransport, "handle_async_request") as send:
            with self.assertRaises(domain.Problem):
                await transport.handle_async_request(httpx.Request("POST",str(url)+"/other"))
            send.assert_not_called()
            send.return_value = httpx.Response(307,headers={"Location":str(url)+"/new"})
            with self.assertRaises(domain.Problem):
                await transport.handle_async_request(httpx.Request("GET",url))
        self.assertTrue(transport.rejected.is_set())
        transport = connectors.ResourceTransport(url)
        self.addAsyncCleanup(transport.aclose)
        transport.remaining = 6
        stream = connectors.LimitedStream(httpx.ByteStream(b"one"), transport)
        self.assertEqual([b async for b in stream], [b"one"])
        with self.assertRaises(domain.Problem):
            async for _ in connectors.LimitedStream(httpx.ByteStream(b"four"), transport):
                self.fail("Oversized MCP response reached the parser")
