"""Provider contracts at the HTTP boundary. Every credential, record and usage count is fictional."""
import asyncio
from contextlib import contextmanager
import json
import os
import unittest
from unittest.mock import patch

import httpx

import test_workspace
from hushcrew.access import model_policy
from hushcrew.agents import runtime
from hushcrew.core import domain
from hushcrew.integrations import providers


SSE = {"Content-Type": "text/event-stream; charset=utf-8"}


@contextmanager
def transport(respond):
    """Use the actual client settings, but intercept every HTTP request before a socket opens."""
    calls = []

    async def serve(request):
        await request.aread()
        calls.append(request)
        return respond(request)

    with patch.object(httpx.AsyncHTTPTransport, "handle_async_request", side_effect=serve):
        yield calls


class Fragments(httpx.AsyncByteStream):
    def __init__(self, *parts):
        self.parts = parts
        self.reads = 0

    async def __aiter__(self):
        for chunk in self.parts:
            self.reads += 1
            yield chunk


def frame(kind, **values):
    data = json.dumps(dict(type=kind, **values), ensure_ascii=False)
    return f"event: {kind}\r\ndata: {data}\r\n\r\n".encode()


def completion(text, **values):
    item = dict(type="message", role="assistant", content=[dict(type="output_text", text=text)])
    response = dict(status="completed", output=[item], usage=dict(total_tokens=18, input_tokens=13, output_tokens=5))
    response.update(values)
    return frame("response.completed", response=response)


def reply(text, **values):
    return frame("response.output_text.delta", delta=text) + completion(text, **values)


def plan_state():
    state = domain.initial()
    state.update(provider="plan", model="example")
    state["private"]["plan"] = dict(client_id="sample", sub="fictional", scope=providers.DIRECT,
                                    access_token="expired", refresh_token="refresh-fixture", expires=0)
    return state


class ProviderWire(unittest.IsolatedAsyncioTestCase):
    async def test_split_utf8_event_and_matching_final_message(self):
        text = "Résumé [E1]"
        stream = (b"\xef\xbb\xbf: ready\r\n\r\n" + frame("response.created", response={"status": "in_progress"})
                  + frame("response.output_item.added", item={"type": "reasoning"})
                  + frame("response.output_text.delta", delta=text[:4])
                  + frame("response.output_text.delta", delta=text[4:])
                  + completion(text) + b"data: [DONE]\r\n\r\n")
        response = httpx.Response(200, headers=SSE, stream=Fragments(*(bytes([n]) for n in stream)))
        self.assertEqual(await providers.cloud_text(response, api=True), (text, 18))

    async def test_reject_interrupted_conflicting_or_action_streams(self):
        ok = reply("Review")
        delta = frame("response.output_text.delta", delta="Review")
        tool = frame("response.function_call_arguments.delta", delta="{}")
        nested = dict(type="message", role="assistant", content=[
            dict(type="output_text", text="Review"), dict(type="function_call")])
        for label, body in {
            "unknown tool": tool + ok,
            "stale request": frame("response.created", response=dict(id="one", status="in_progress"))
                             + reply("Review", id="two"),
            "unexpected tools": frame("response.created", response=dict(status="in_progress", tools=[{}])) + ok,
            "action in reasoning": frame("response.output_item.added", item=dict(
                type="reasoning", content=[{"type":"function_call"}])) + ok,
            "tool in output": reply("Review", output=[nested]),
            "refusal": frame("response.content_part.added", part={"type":"refusal"}) + ok,
            "different text": delta + completion("Other"),
            "missing status": reply("Review", status=None),
            "incomplete": reply("Review", incomplete_details={"reason":"max_output_tokens"}),
            "unclosed frame": ok[:-2],
            "bad encoding": b": \xff\n\n" + ok,
            "mismatched event": ok.replace(b"event: response.completed", b"event: error"),
            "duplicate field": ok.replace(b'"status":', b'"status":"failed","status":'),
            "missing finish": delta + b"data: [DONE]\n\n",
            "second finish": ok + completion("Review"),
            "late event": ok + tool,
            "late failure": ok + frame("error", error={"code":"private-fixture"}),
            "after done": ok + b"data: [DONE]\n\n" + delta,
        }.items():
            with self.subTest(label=label), self.assertRaises(domain.Problem):
                await providers.cloud_text(httpx.Response(200, headers=SSE, content=body), api=True)
        with patch.object(providers, "RESPONSE_LIMIT", len(ok)), self.assertRaises(domain.Problem):
            await providers.cloud_text(httpx.Response(200, headers=SSE, stream=Fragments(ok, b":\n\n")), api=True)

    async def test_api_usage_must_be_reported_and_internally_consistent(self):
        for usage in (None, {}, False, {"total_tokens": 0}, {"total_tokens": True}, {"total_tokens": 2**53},
                      dict(total_tokens=6, input_tokens=5, output_tokens=2),
                      dict(total_tokens=6, input_tokens=5, output_tokens=True),
                      dict(total_tokens=1402, input_tokens=1, output_tokens=1401)):
            with self.subTest(usage=usage), self.assertRaises(domain.Problem):
                await providers.cloud_text(httpx.Response(200, headers=SSE, content=reply("Draft", usage=usage)), api=True)

    async def test_catalog_bounds_before_parsing_or_forwarding_evidence(self):
        state = domain.initial()
        state.update(provider="ollama", model="local")
        adapter = model_policy.adapter(state, "cases", "local")
        for headers, status, reads in [
            ({"Content-Length":"65"}, 200, 0), ({"Content-Length":"-1"}, 200, 0),
            ({"Content-Type":"text/html"}, 200, 0), ({"Content-Encoding":"gzip"}, 200, 0),
            ({"Location":"https://fictional.invalid/"}, 307, 0), ({}, 206, 0), ({}, 200, 2)
        ]:
            body = Fragments(b" " * 60, b" " * 5, b"must never be read")
            response = httpx.Response(status, headers={"Content-Type": "application/json", **headers}, stream=body)
            with self.subTest(headers=headers, status=status), patch.object(providers, "RESPONSE_LIMIT", 64), \
                    transport(lambda _: response) as calls, self.assertRaises(domain.Problem):
                await providers.complete(adapter, "Review", {"case":{"notes":"Private"}})
            self.assertEqual((len(calls), body.reads), (1, reads))
            self.assertEqual(str(calls[0].url), providers.OLLAMA+"/tags")
            self.assertNotIn("Authorization", calls[0].headers)
            self.assertEqual(calls[0].headers["Accept-Encoding"], "identity")
            self.assertFalse(calls[0].content)

    async def test_metadata_deadline_stops_a_stalled_discovery(self):
        async def stall(request):
            await asyncio.Event().wait()

        with patch.object(providers, "METADATA_TIMEOUT", .02), \
                patch.object(httpx.AsyncHTTPTransport, "handle_async_request", side_effect=stall) as send, \
                self.assertRaises(TimeoutError):
            await providers.models(domain.initial(), "ollama")
        send.assert_awaited_once()

    async def test_ollama_requires_unambiguous_local_identity_and_finished_text(self):
        state = domain.initial()
        state.update(provider="ollama", model="local")
        adapter = model_policy.adapter(state, "chat", "local")
        for rows in ([{"name":"local"}, {"name":"local", "remote_model":"external"}],
                     [{"name":"local", "model":"other"}], [{"name":"local", "remote_host":"fictional.invalid"}]):
            with self.subTest(rows=rows), transport(lambda _: httpx.Response(200, json={"models":rows})) as calls, \
                    self.assertRaises(domain.Problem):
                await providers.complete(adapter, "Review", {})
            self.assertEqual(len(calls), 1)
        message = dict(role="assistant", content="Draft")
        response = dict(message=message, model="local", done=True, done_reason="stop", eval_count=3)
        for change in (dict(done=None), dict(model="other"), dict(done_reason="length"), dict(eval_count=True),
                       dict(message={"content":"Draft"}), dict(tool_calls=[{}]), dict(remote_model="other")):
            def respond(request):
                if request.method == "GET":
                    return httpx.Response(200, json={"models":[{"name":"local"}]})
                return httpx.Response(200, json={**response, **change})

            with self.subTest(change=change), transport(respond) as calls, self.assertRaises(domain.Problem):
                await providers.complete(adapter, "Review", {})
            self.assertEqual([str(r.url) for r in calls], [providers.OLLAMA+"/tags", providers.OLLAMA+"/chat"])
            self.assertFalse(any("Authorization" in r.headers for r in calls))

    async def test_failed_or_expanded_refresh_never_sends_a_prompt(self):
        for change in (dict(scope="openid"), dict(scope=providers.DIRECT+" email"), dict(expires_in=False),
                       dict(access_token="bad\nvalue"), dict(token_type="other"), dict(refresh_token=False)):
            state = plan_state()
            plan = state["private"]["plan"]
            before = plan.copy()
            data = {"access_token":"new", **change}
            with self.subTest(change=change), transport(lambda _: httpx.Response(200, json=data)) as calls, \
                    self.assertRaises(domain.Problem):
                await providers.complete(model_policy.adapter(state, "chat", "example"), "Review", {"question":"Private"})
            self.assertEqual([str(r.url) for r in calls], [providers.TOKEN])
            self.assertNotIn(b"Private", calls[0].content)
            self.assertEqual(plan, before)

    async def test_owner_recheck_and_holds_prevent_second_request(self):
        state = plan_state()
        adapter = model_policy.adapter(state, "chat", "example")
        with patch("hushcrew.access.gateway.owner", return_value=True) as owner:
            def revoke(request):
                owner.return_value = False
                return httpx.Response(200, json={"access_token":"new"})

            with transport(revoke) as calls, self.assertRaises(domain.Problem):
                await providers.complete(adapter, "Review", {"question":"Private"})
            self.assertEqual([str(r.url) for r in calls], [providers.TOKEN])
        with transport(lambda _: self.fail("Unexpected provider call")) as calls:
            for flag in ("recoveryHold", "budgetReview"):
                with self.assertRaises(domain.Problem):
                    await providers.models({**state, flag:True}, "plan")
            with self.assertRaises(domain.Problem):
                await providers.complete(dict(adapter, private={**adapter["private"], "api":"foreign"}), "Review", {})
            with self.assertRaises(domain.Problem):
                await providers.complete(adapter, "Review", {"question":"é"*131072})
            self.assertFalse(calls)

    async def test_revoked_refresh_is_not_resurrected_and_oversize_tokens_are_not_read(self):
        state = plan_state()
        plan = state["private"]["plan"]
        body = Fragments(b"unused")
        oversized = httpx.Response(200, headers={"Content-Type":"application/json",
                                   "Content-Length":str(providers.AUTH_LIMIT + 1)}, stream=body)
        with transport(lambda _: oversized) as calls, self.assertRaises(domain.Problem):
            await providers.models(state, "plan")
        self.assertEqual((len(calls), body.reads), (1, 0))

        def revoke(request):
            plan.pop("refresh_token")
            return httpx.Response(200, json={"access_token":"new", "refresh_token":"rotated"})

        with transport(revoke) as calls, self.assertRaises(domain.Problem):
            await providers.models(state, "plan")
        self.assertEqual([str(r.url) for r in calls], [providers.TOKEN])
        self.assertNotIn("refresh_token", plan)
        self.assertEqual(plan["access_token"], "expired")

    async def test_revocation_requires_exact_issuer_and_always_clears_local_tokens(self):
        for url in ("https://fictional.invalid/revoke", providers.ISSUER+":444/revoke",
                    "https://user@auth.openai.com/revoke", providers.ISSUER+"/revoke"):
            state = plan_state()
            allowed = url == providers.ISSUER+"/revoke"

            def respond(request):
                if request.method == "GET":
                    return httpx.Response(200, json={"revocation_endpoint":url})
                return httpx.Response(200)

            with self.subTest(url=url), transport(respond) as calls:
                self.assertIs(await providers.disconnect(state), allowed)
            self.assertEqual(set(state["private"]["plan"]), {"client_id", "sub"})
            self.assertEqual(len(calls), 2 if allowed else 1)
            if allowed:
                self.assertIn(b"token=refresh-fixture", calls[1].content)


class WebProviderContracts(unittest.TestCase):
    setUp = test_workspace.Workspace.setUp
    post = test_workspace.Workspace.post
    finish_profile = test_workspace.Workspace.finish_profile
    create = test_workspace.Workspace.create
    teach = test_workspace.Workspace.teach
    grade_latest = test_workspace.Workspace.grade_latest

    def select_api(self):
        self.post("provider", provider="api", model="gpt-fixture", apiKey="fictional-secret")

    def respond(self, request):
        self.assertEqual(request.headers["Authorization"], "Bearer fictional-secret")
        self.assertEqual(request.headers["Accept-Encoding"], "identity")
        self.assertNotIn(b"fictional-secret", request.content)
        if request.method == "GET":
            self.assertEqual(str(request.url), providers.API+"/models")
            return httpx.Response(200, json={"data":[{"id":"gpt-fixture"}, {"id":"gpt-role"}]})
        self.assertEqual(str(request.url), providers.API+"/responses")
        body = json.loads(request.content)
        self.assertEqual(set(body), {"model", "instructions", "input", "store", "stream", "max_output_tokens"})
        self.assertEqual((body["store"], body["stream"], body["max_output_tokens"]), (False, True, 1400))
        self.assertTrue(body["instructions"].startswith(domain.RULES))
        self.assertEqual([turn["role"] for turn in body["input"]], ["user"])
        return httpx.Response(200, headers=SSE, content=reply("Check source [E1]."))

    def test_authorized_owner_routes_send_only_the_selected_context_and_book_once(self):
        _, rule = self.teach()
        with transport(self.respond) as calls:
            self.select_api()
            self.post("limits", limit=5, caps=self.state["caps"],
                      allocation=dict(enabled=True, cents=8, perCall=2, estimate=1))
            self.post("question", **self.profile)
            self.finish_profile()
            self.post("chiefChat", question="What is pending?")
            self.post("reflectRule", id=rule)
            case = self.create(auto=False)
            self.post("modelOverride", id=self.state["cases"][0]["agent"], model="gpt-role")
            self.post("draft", id=case)
            self.post("chiefChat", question="Over allowance", expect=400)
        requests = [json.loads(r.content) for r in calls if r.method == "POST"]
        self.assertEqual([r["model"] for r in requests], ["gpt-fixture"]*3 + ["gpt-role"])
        setup, chat, lesson, review = [json.loads(r["input"][0]["content"]) for r in requests]
        for purpose, data in (("setup", setup), ("chat", chat), ("learning", lesson)):
            self.assertEqual(set(data), model_policy.FIELDS[purpose])
            self.assertNotIn("Missing owner reply", str(data))
        self.assertEqual(lesson["review"], "Check date in source")
        self.assertEqual(self.state["rules"][0]["state"], "Pending")
        self.assertEqual(review["case"]["evidence"], {"E1":"Missing owner reply"})
        self.assertNotIn("notes", review["case"])
        usage = self.state["usage"]
        self.assertEqual((usage["runs"], usage["allocatedCents"], usage["estimatedCents"],
                          usage["unknownCharges"], usage["tokens"]), (4, 8, 4, 4, 72))
        self.assertNotIn("fictional-secret", str(self.state))

    def test_denied_tasks_foreign_tool_text_and_zero_role_budget_never_reach_transport(self):
        _, rule = self.teach()
        with transport(self.respond) as calls:
            self.select_api()
            case = self.create(auto=False)
            local = self.create(auto=False, protection="Local")
            self.post("modelAccess", policy=dict(self.state["modelAccess"], setup="local", chat="off",
                                                 learning="local", cases="local"))
            self.post("question", **self.profile)
            self.post("chiefChat", question="Private owner question")
            self.post("reflectRule", id=rule, expect=400)
            self.post("draft", id=case, expect=400)
            self.post("modelAccess", policy=model_policy.DEFAULT)
            self.post("draft", id=local, expect=400)
            with patch.object(runtime, "execute", return_value="Unrelated case text") as read:
                self.post("draft", id=case, expect=400)
                read.assert_awaited()
            self.post("limits", limit=5, caps=dict.fromkeys(self.state["caps"], 0))
            self.post("draft", id=case, expect=400)
            self.post("chiefChat", question="Over cap", expect=400)
        self.assertEqual([str(r.url) for r in calls], [providers.API+"/models"])
        self.assertEqual(self.state["usage"]["runs"], 0)

    def test_unconfirmed_request_survives_reopen_without_retry_or_saved_draft(self):
        def fail(request):
            if request.method == "GET":
                return self.respond(request)
            return httpx.Response(200, headers=SSE, content=reply("Private returned text", usage=None))

        with transport(fail) as calls:
            self.select_api()
            self.post("limits", limit=10, caps=self.state["caps"],
                      allocation=dict(enabled=True, cents=5, perCall=5))
            case = self.create(auto=False)
            self.post("draft", id=case, expect=400)
            self.post("lock")
            self.post("unlock", password="test passphrase")
            self.post("draft", id=case, expect=400)
        self.assertEqual([r.method for r in calls], ["GET", "POST"])
        receipt, = [row["receipt"] for row in self.state["log"] if "receipt" in row]
        self.assertEqual((receipt["status"], receipt["tokens"], receipt["reservedCents"]), ("Unconfirmed", None, 5))
        self.assertEqual(self.state["usage"]["unknownCharges"], 1)
        self.assertFalse(self.state["cases"][0]["work"])
        self.assertNotIn("Private returned text", str(self.state))

    def test_local_case_never_sends_a_cloud_credential_or_falls_back_after_failure(self):
        def local(request):
            self.assertEqual(request.url.host, "127.0.0.1")
            self.assertNotIn("Authorization", request.headers)
            self.assertNotIn(b"fictional-secret", request.content)
            if request.method == "GET":
                return httpx.Response(200, json={"models":[{"name":"fixture:latest"}]})
            params = json.loads(request.content)
            self.assertEqual((params["model"], params["stream"]), ("fixture:latest", False))
            self.assertEqual([m["role"] for m in params["messages"]], ["system", "user"])
            case = json.loads(params["messages"][1]["content"])["case"]
            self.assertEqual(case["evidence"]["E1"], "Missing owner reply")
            return httpx.Response(200, json=dict(done=True, model="fixture:latest",
                message={"role":"assistant", "content":"Review [E1]."}, eval_count=3, prompt_eval_count=7))

        with transport(self.respond):
            self.select_api()
        with patch.dict(os.environ, HUSHCREW_LOCAL_EMBEDDINGS=""), transport(local) as calls:
            self.post("provider", provider="ollama", model="fixture:latest")
            case = self.create(auto=False, protection="Local")
            self.post("draft", id=case)
        self.assertEqual([r.url.path for r in calls], ["/api/tags", "/api/tags", "/api/chat"])
        self.assertEqual(self.state["usage"]["tokens"], 10)
        other = self.create(auto=False, protection="Local")
        with transport(lambda _: httpx.Response(503)) as calls:
            self.post("draft", id=other, expect=400)
        self.assertEqual([str(r.url) for r in calls], [providers.OLLAMA+"/tags"])
        self.assertFalse(self.state["cases"][0]["work"])
        self.assertEqual(self.state["provider"], "ollama")
