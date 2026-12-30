"""Model adapters and a local, single-profile Sign in with ChatGPT connection."""
import asyncio
import base64
import hashlib
import json
import math
import secrets
import time
from urllib.parse import urlencode, urlsplit
import uuid

import httpx
import jwt

from hushcrew.access import gateway, model_policy
from hushcrew.core.domain import Problem, require, RULES, check_model

ISSUER = "https://auth.openai.com"
API = "https://api.openai.com/v1"
TOKEN = ISSUER + "/api/accounts/oauth/token"
DIRECT = "chatgpt.tokens.use.direct"
SCOPES = "openid profile email offline_access resource.invoke " + DIRECT
OLLAMA = "http://127.0.0.1:11434/api"
DYNAMIC = "dynamic_agent_client"
RESPONSE_LIMIT = 2 * 1024 * 1024
AUTH_LIMIT = 128 * 1024
METADATA_TIMEOUT = 15
API_OUTPUT_TOKENS = 1400
BAD_OUTPUT = model_policy.BAD_OUTPUT
RECONNECT = "ChatGPT access expired. Please reconnect."


def client():
    return httpx.AsyncClient(timeout=httpx.Timeout(90, connect=8), trust_env=False,
                             follow_redirects=False, headers={"Accept-Encoding": "identity"})


def start(s, redirect_uri):
    private = s["private"]
    plan = private.setdefault("plan", {})
    host = private.setdefault("host", "urn:uuid:" + str(uuid.uuid4()))
    transaction = dict(state=secrets.token_urlsafe(32), nonce=secrets.token_urlsafe(32),
                       verifier=secrets.token_urlsafe(56), redirect=redirect_uri,
                       expires=time.time()+420, client=plan.get("client_id"))
    digest = hashlib.sha256(transaction["verifier"].encode()).digest()
    params = dict(client_id=transaction["client"] or DYNAMIC, ext_agent_host_id=host,
                  response_type="code", redirect_uri=redirect_uri, resource=API,
                  state=transaction["state"], nonce=transaction["nonce"],
                  scope=SCOPES,
                  code_challenge_method="S256",
                  code_challenge=base64.urlsafe_b64encode(digest).decode().rstrip("="))
    if not transaction["client"]:
        params["agent_name_hint"] = "hushcrew"
    return transaction, ISSUER + "/api/accounts/authorize?" + urlencode(params)


def credential(value):
    return (isinstance(value, str) and 0 < len(value) <= 16384 and value.isascii()
            and value.isprintable() and " " not in value)


def issued_id(transaction, params):
    require(transaction and time.time() < transaction["expires"] and
            secrets.compare_digest(transaction["state"].encode(), params.get("state","").encode()),
            "Sign-in expired. Start again.")
    require("error" not in params and credential(params.get("code")), "Sign-in cancelled.")
    cid = params.get("client_id", transaction["client"])
    require(credential(cid) and cid != DYNAMIC and (not transaction["client"] or transaction["client"] == cid),
            "Registration did not match. Reconnect your plan.")
    return cid


def session_data(plan, data):
    # Refresh may retain or narrow the owner's grant, never expand it.
    scope = data.get("scope", plan.get("scope", ""))
    require(isinstance(scope, str) and DIRECT in scope.split()
            and set(scope.split()) <= set(plan.get("scope", SCOPES).split()) <= set(SCOPES.split()),
            "ChatGPT plan permission is missing. Check your plan access.")
    refresh = data.get("refresh_token", plan.get("refresh_token"))
    lifetime = data.get("expires_in", 1800)
    require(not data.get("error") and credential(data.get("access_token"))
            and (refresh is None and "refresh_token" not in data or credential(refresh))
            and data.get("token_type", "Bearer") in ("Bearer", "bearer")
            and type(lifetime) is int and 0 < lifetime < 2**31, RECONNECT)
    return dict(access_token=data["access_token"], refresh_token=refresh,
                scope=" ".join(scope.split()), expires=time.time()+lifetime)


async def exchange(plan, txn, code):
    cid = plan["client_id"]
    async with client() as http:
        data = await metadata(http, "POST", TOKEN, limit=AUTH_LIMIT, data=dict(
            client_id=cid, grant_type="authorization_code", code=code, code_verifier=txn["verifier"],
            redirect_uri=txn["redirect"], resource=API))
        keys = await metadata(http, "GET", ISSUER+"/.well-known/jwks.json", limit=AUTH_LIMIT)
    token = data["id_token"]
    header = jwt.get_unverified_header(token)
    key = next(k for k in keys["keys"] if k["kid"] == header["kid"])
    claims = jwt.decode(token, jwt.PyJWK.from_dict(key).key, algorithms=["RS256","ES256"],
                        issuer=ISSUER, audience=cid, options={"require":["exp","sub","nonce","iat"]})
    require(claims["nonce"] == txn["nonce"] and claims["sub"] == plan.get("sub",claims["sub"])
            and claims.get("azp", cid) == cid
            and (claims["aud"] in (cid, [cid]) or claims.get("azp") == cid),
            "This account does not match the selected profile.")
    plan.update(session_data({},data), sub=claims["sub"], email=claims.get("email","Connected"))


async def disconnect(s):
    plan = s["private"].get("plan", {})
    revoked = True
    hint = "refresh_token" if plan.get("refresh_token") else "access_token"
    if plan.get(hint):
        try:
            async with client() as http:
                discovery = await metadata(http, "GET", ISSUER+"/.well-known/openid-configuration", limit=AUTH_LIMIT)
                address = discovery["revocation_endpoint"]
                target = urlsplit(address)
                require(target.scheme == "https" and target.netloc == urlsplit(ISSUER).netloc
                        and not target.fragment and not target.query and address.startswith(ISSUER + "/"),
                        "Unknown revocation service.")
                require(gateway.owner(gateway.current()), model_policy.DENIED)
                async with asyncio.timeout(METADATA_TIMEOUT), http.stream("POST", address, data=dict(
                        client_id=plan["client_id"], token=plan[hint], token_type_hint=hint)) as result:
                    revoked = result.status_code == 200
        except Exception:
            revoked = False
    s["private"]["plan"] = {k:v for k,v in plan.items() if k in ("client_id","sub")}
    return revoked


async def headers(s, provider, key=""):
    require(provider in ("plan", "api") and gateway.owner(gateway.current())
            and not s.get("recoveryHold") and not s.get("budgetReview"), model_policy.DENIED)
    if provider == "api":
        token = key or s["private"].get("api")
        require(credential(token), "Enter your OpenAI API key.")
    else:
        plan = s["private"].get("plan", {})
        scope = plan.get("scope", "")
        require(credential(plan.get("access_token")) and credential(plan.get("client_id"))
                and credential(plan.get("sub")) and isinstance(scope, str)
                and DIRECT in scope.split() and set(scope.split()) <= set(SCOPES.split())
                and type(plan.get("expires")) in (int, float) and math.isfinite(plan["expires"]),
                "Connect your ChatGPT plan.")
        if time.time()+90 > plan["expires"]:
            require(credential(plan.get("refresh_token")), RECONNECT)
            before = plan.copy()
            async with client() as http:
                data = await metadata(http, "POST", TOKEN, limit=AUTH_LIMIT, data=dict(
                    client_id=plan["client_id"], resource=API, grant_type="refresh_token",
                    refresh_token=plan["refresh_token"]))
            require(gateway.owner(gateway.current()) and not s.get("budgetReview") and not s.get("recoveryHold")
                    and s["private"].get("plan") is plan and plan == before, model_policy.DENIED)
            plan.update(session_data(plan, data))
        token = plan["access_token"]
    return {"Authorization":"Bearer "+token}


def check(response):
    if response.status_code in (401,403):
        raise Problem("Access denied. Check your key, model access or plan connection.")
    if response.status_code == 429:
        raise Problem("Usage limit reached. Check your provider’s quota.")
    require(response.status_code == 200, f"Provider returned HTTP {response.status_code}. Check the selected model.")


async def response_body(response, media, limit=None):
    """Buffer only bounded, uncompressed replies, including any trailing events."""
    check(response)
    limit = RESPONSE_LIMIT if limit is None else min(RESPONSE_LIMIT, limit)
    require(response.headers.get("Content-Encoding", "identity").lower() == "identity"
            and response.headers.get("Content-Type", "").split(";")[0].strip().lower() in media,
            BAD_OUTPUT)
    declared = response.headers.get("Content-Length")
    if declared is not None:
        require(declared.isascii() and declared.isdigit() and len(declared) <= 10
                and int(declared) <= limit, BAD_OUTPUT)
    body = bytearray()
    async for chunk in response.aiter_bytes():
        require(len(body) + len(chunk) <= limit, BAD_OUTPUT)
        body.extend(chunk)
    require(declared is None or int(declared) == len(body), BAD_OUTPUT)
    try:
        return body.decode("utf-8", errors="strict")
    except UnicodeError:
        raise Problem(BAD_OUTPUT) from None


def json_object(text):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), BAD_OUTPUT)
        return obj

    def reject_constant(_):
        raise Problem(BAD_OUTPUT)

    try:
        data = json.loads(text, object_pairs_hook=unique, parse_constant=reject_constant)
    except (ValueError, RecursionError):
        raise Problem(BAD_OUTPUT) from None
    require(isinstance(data, dict), BAD_OUTPUT)
    return data


async def metadata(http, method, url, *, limit=None, **kwargs):
    require(gateway.owner(gateway.current()), model_policy.DENIED)
    media = ("application/json", "application/jwk-set+json") if url.endswith("jwks.json") else ("application/json",)
    async with asyncio.timeout(METADATA_TIMEOUT), http.stream(method, url, **kwargs) as response:
        data = json_object(await response_body(response, media, limit))
    require(gateway.owner(gateway.current()), model_policy.DENIED)
    require(not data.get("error"), BAD_OUTPUT)
    return data


async def models(s, provider, key=""):
    require(provider in ("plan", "api", "ollama") and not s.get("recoveryHold")
            and not (provider != "ollama" and s.get("budgetReview")), model_policy.DENIED)
    async with client() as http:
        if provider == "ollama":
            data = await metadata(http, "GET", OLLAMA+"/tags")
        else:
            data = await metadata(http, "GET", API+"/models", headers=await headers(s, provider, key))
    rows = data.get("data" if provider == "api" else "models")
    require(isinstance(rows, list) and len(rows) <= 4096, BAD_OUTPUT)
    field = {"ollama": "name", "plan": "slug", "api": "id"}[provider]
    choices, seen = [], set()
    for row in rows:
        require(isinstance(row, dict), BAD_OUTPUT)
        if provider == "plan" and row.get("visibility") != "list":
            continue
        name = row.get(field)
        require(isinstance(name, str) and name not in seen, BAD_OUTPUT)
        seen.add(name)
        if provider == "ollama":
            if row.get("remote_host") or row.get("remote_model") or "cloud" in name.lower():
                continue
            require(row.get("model", name) == name, BAD_OUTPUT)
        elif provider == "api":
            if not name.startswith(("gpt-", "o1", "o3", "o4")) or any(n in name for n in
                    ("realtime", "audio", "transcribe", "tts", "image", "search-preview")):
                continue
        label = row.get("display_name", name) if provider == "plan" else name
        require(isinstance(label, str) and 0 < len(label) <= 200 and label.isprintable(), BAD_OUTPUT)
        choices.append({"id": check_model(name), "name": label})
    return sorted(choices, key=lambda item: item["id"]) if provider == "api" else choices


def events(body):
    """A response is usable only after complete UTF-8 event frames and a clean EOF."""
    text = body.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    require("\0" not in text and text.endswith("\n\n"), BAD_OUTPUT)
    for frame in text.split("\n\n"):
        name, data = None, []
        for line in frame.split("\n"):
            if not line or line.startswith(":"):
                continue
            field, _, value = line.partition(":")
            value = value.removeprefix(" ")
            if field == "event":
                require(name is None, BAD_OUTPUT)
                name = value
            elif field == "data":
                data.append(value)
            else:
                require(field in ("id", "retry"), BAD_OUTPUT)
        if not data:
            require(name is None, BAD_OUTPUT)
            continue
        if data == ["[DONE]"]:
            require(name is None, BAD_OUTPUT)
            yield None
            continue
        event = json_object("\n".join(data))
        require(name is None or name == event.get("type"), BAD_OUTPUT)
        yield event


def text_only(obj):
    return (isinstance(obj, dict) and obj.get("tool_calls") in (None, [])
            and obj.get("tools") in (None, []) and obj.get("function_call") is None
            and obj.get("refusal") is None)


def allowed_item(item):
    if not text_only(item) or item.get("type") not in ("message", "reasoning"):
        return False
    if item["type"] == "reasoning":
        parts = item.get("content")
        return (item.get("role", "assistant") == "assistant" and
                (parts is None or isinstance(parts, list) and all(
                    text_only(p) and p.get("type") == "reasoning_text" for p in parts)))
    parts = item.get("content", [])
    return (item.get("role") == "assistant" and isinstance(parts, list)
            and all(text_only(p) and p.get("type") == "output_text" and isinstance(p.get("text"), str)
                    for p in parts))


def cloud_usage(usage, api):
    if usage is None and not api:
        return 0  # Some plan contracts do not report token counts.
    require(isinstance(usage, dict), BAD_OUTPUT)
    total = usage.get("total_tokens")
    require(type(total) is int and 0 < total < 2**53, BAD_OUTPUT)
    if "input_tokens" in usage or "output_tokens" in usage:
        counts = (usage.get("input_tokens"), usage.get("output_tokens"))
        require(all(type(n) is int and n > 0 for n in counts) and sum(counts) == total
                and (not api or counts[1] <= API_OUTPUT_TOKENS), BAD_OUTPUT)
    return total


async def cloud_text(response, *, api=False):
    body = await response_body(response, ("text/event-stream",))
    chunks = []
    result = None
    ended = False
    response_id = None
    for event in events(body):
        require(not ended, BAD_OUTPUT)
        if event is None:
            require(result is not None, BAD_OUTPUT)
            ended = True
            continue
        require(result is None and text_only(event), BAD_OUTPUT)
        kind = event.get("type")
        if kind in ("response.created", "response.queued", "response.in_progress", "response.completed"):
            snapshot = event.get("response")
            require(text_only(snapshot) and not snapshot.get("error")
                    and isinstance(snapshot.get("output", []), list)
                    and all(allowed_item(item) for item in snapshot.get("output", [])), BAD_OUTPUT)
            if "id" in snapshot:
                require(credential(snapshot["id"]) and response_id in (None, snapshot["id"]), BAD_OUTPUT)
                response_id = snapshot["id"]
            if kind == "response.completed":
                require(snapshot.get("status") == "completed" and not snapshot.get("incomplete_details")
                        and snapshot.get("output") and all(item.get("status", "completed") == "completed"
                                                          for item in snapshot["output"]), BAD_OUTPUT)
                result = snapshot
            else:
                require(snapshot.get("status") in ("queued", "in_progress"), BAD_OUTPUT)
        elif kind == "response.output_text.delta":
            require(isinstance(event.get("delta"), str), BAD_OUTPUT)
            chunks.append(event["delta"])
        elif kind in ("response.output_item.added", "response.output_item.done"):
            require(allowed_item(event.get("item")), BAD_OUTPUT)
        elif kind in ("response.content_part.added", "response.content_part.done"):
            part = event.get("part")
            require(text_only(part) and part.get("type") == "output_text", BAD_OUTPUT)
        elif kind in ("response.incomplete", "response.failed", "error"):
            failed = event.get("response")
            error = failed.get("error") if isinstance(failed, dict) else event.get("error")
            if isinstance(error, dict) and "usage_limit" in str(error.get("code", "")):
                raise Problem("ChatGPT usage limit reached. Manage usage in Settings.")
            raise Problem("Model request incomplete. Check model availability and usage.")
        else:
            # Ignore text and reasoning metadata only. Fail closed on new action types.
            require(kind in ("response.output_text.done", "response.reasoning_text.delta",
                             "response.reasoning_text.done", "response.reasoning_summary_part.added",
                             "response.reasoning_summary_part.done", "response.reasoning_summary_text.delta",
                             "response.reasoning_summary_text.done"), BAD_OUTPUT)
    require(result is not None, "Model stream interrupted. No draft saved.")
    text = "".join(chunks)
    final = "".join(part["text"] for item in result["output"] if item["type"] == "message"
                    for part in item.get("content", []))
    require(text and text == final, BAD_OUTPUT)
    return text, cloud_usage(result.get("usage"), api)


async def complete(s, instruction, payload):
    """Only the app's scoped adapter can submit text. No provider fallback."""
    require(type(s) is dict and set(s) == {"model", "provider", "purpose", "modelAccess", "private"}
            and isinstance(s["model"], str) and model_policy.permits(s, s["purpose"]), model_policy.DENIED)
    purpose, provider, model = s["purpose"], s["provider"], check_model(s["model"])
    policy = model_policy.settings(s)
    require(type(s["private"]) is dict and set(s["private"]) <= (
            {provider} if provider in ("api", "plan") else set()), model_policy.DENIED)

    def recheck():
        require(s.get("modelAccess") == policy and s.get("purpose") == purpose
                and s.get("provider") == provider and s.get("model") == model
                and model_policy.permits(s, purpose), model_policy.DENIED)

    require(type(payload) is dict and isinstance(instruction, str), model_policy.BAD_CONTEXT)
    prompt = RULES + "\n" + instruction
    if isinstance(payload.get("case"), dict) and payload["case"].get("evidence"):
        payload = {**payload, "case": {k:v for k,v in payload["case"].items() if k!="notes"}}
    context = model_policy.encode_context(payload)
    async with client() as http:
        if provider == "ollama":
            require(model in [m["id"] for m in await models(s, "ollama")],
                    "Install a local model in Ollama and select it in Settings.")
            params = {"model": model, "stream": False, "options": {"num_predict": 750},
                      "messages": [{"role":"system","content":prompt},{"role":"user","content":context}]}
            recheck()
            async with http.stream("POST", OLLAMA+"/chat", json=params) as response:
                data = json_object(await response_body(response, ("application/json",)))
            msg = data.get("message")
            require(text_only(data) and not data.get("error") and data.get("done") is True
                    and data.get("model", model) == model and not data.get("remote_host")
                    and not data.get("remote_model") and data.get("done_reason", "stop") == "stop"
                    and text_only(msg) and msg.get("role") == "assistant", BAD_OUTPUT)
            usage = (data.get("eval_count", 0), data.get("prompt_eval_count", 0))
            require(all(type(x) is int and x >= 0 for x in usage), BAD_OUTPUT)
            text, tokens = msg.get("content"), sum(usage)
        else:
            params = dict(model=model, instructions=prompt, input=[dict(role="user", content=context)],
                          store=False, stream=True)
            if provider == "api":
                params["max_output_tokens"] = API_OUTPUT_TOKENS
            auth = await headers(s, provider)
            recheck()
            async with http.stream("POST", API+"/responses", headers=auth, json=params) as response:
                text, tokens = await cloud_text(response, api=provider == "api")
    recheck()
    return model_policy.output(text, tokens, purpose), tokens
