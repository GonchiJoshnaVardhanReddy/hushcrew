"""Model adapters and a local, single-profile Sign in with ChatGPT connection."""
import base64
import hashlib
import json
import secrets
import time
from urllib.parse import urlencode, urlsplit
import uuid

import httpx
import jwt

from domain import Problem, require, RULES

ISSUER = "https://auth.openai.com"
API = "https://api.openai.com/v1"
TOKEN = ISSUER + "/api/accounts/oauth/token"
DIRECT = "chatgpt.tokens.use.direct"
OLLAMA = "http://127.0.0.1:11434/api"
DYNAMIC = "dynamic_agent_client"


def client():
    return httpx.AsyncClient(timeout=httpx.Timeout(90, connect=8), trust_env=False)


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
                  scope="openid profile email offline_access resource.invoke " + DIRECT,
                  code_challenge_method="S256",
                  code_challenge=base64.urlsafe_b64encode(digest).decode().rstrip("="))
    if not transaction["client"]:
        params["agent_name_hint"] = "hushcrew"
    return transaction, ISSUER + "/api/accounts/authorize?" + urlencode(params)


def issued_id(transaction, params):
    require(transaction and time.time() < transaction["expires"] and
            secrets.compare_digest(transaction["state"].encode(), params.get("state","").encode()),
            "Sign-in expired. Start again.")
    require("error" not in params and params.get("code"), "Sign-in cancelled.")
    cid = params.get("client_id", transaction["client"])
    require(cid and cid != DYNAMIC and (not transaction["client"] or transaction["client"] == cid),
            "Registration did not match. Reconnect your plan.")
    return cid


def session_data(plan, data):
    scopes = data.get("scope", plan.get("scope", "")).split()
    require(DIRECT in scopes, "ChatGPT plan permission is missing. Check your plan access.")
    require(data.get("access_token"), "Please reconnect your ChatGPT plan.")
    return dict(access_token=data["access_token"], refresh_token=data.get("refresh_token",plan.get("refresh_token")),
                scope=" ".join(scopes), expires=time.time()+int(data.get("expires_in", 1800)))


async def exchange(plan, txn, code):
    cid = plan["client_id"]
    async with client() as http:
        response = await http.post(TOKEN, data=dict(client_id=cid, grant_type="authorization_code",
            code=code, code_verifier=txn["verifier"], redirect_uri=txn["redirect"], resource=API))
        data = response.raise_for_status().json()
        keys = (await http.get(ISSUER+"/.well-known/jwks.json")).raise_for_status().json()
    token = data["id_token"]
    header = jwt.get_unverified_header(token)
    key = next(k for k in keys["keys"] if k["kid"] == header["kid"])
    claims = jwt.decode(token, jwt.PyJWK.from_dict(key).key, algorithms=["RS256","ES256"],
                        issuer=ISSUER, audience=cid, options={"require":["exp","sub","nonce","iat"]})
    require(claims["nonce"] == txn["nonce"] and claims["sub"] == plan.get("sub",claims["sub"]),
            "This account does not match the selected profile.")
    plan.update(session_data({},data), sub=claims["sub"], email=claims.get("email","Connected"))


async def disconnect(s):
    plan = s["private"].get("plan", {})
    revoked = True
    if plan.get("refresh_token"):
        try:
            async with client() as http:
                discovery = (await http.get(ISSUER+"/.well-known/openid-configuration")).raise_for_status().json()
                address = discovery["revocation_endpoint"]
                require(urlsplit(address).scheme == "https" and urlsplit(address).hostname == "auth.openai.com",
                        "Unknown revocation service.")
                result = await http.post(address, data=dict(client_id=plan["client_id"],
                         token=plan["refresh_token"],token_type_hint="refresh_token"))
                revoked = result.status_code == 200
        except Exception:
            revoked = False
    s["private"]["plan"] = {k:v for k,v in plan.items() if k in ("client_id","sub")}
    return revoked


async def headers(s, provider, key=""):
    if provider == "api":
        token = key or s["private"].get("api")
        require(token, "Enter your OpenAI API key.")
    else:
        plan = s["private"].get("plan", {})
        require(plan.get("access_token") and DIRECT in plan.get("scope","").split(), "Connect your ChatGPT plan.")
        if time.time()+90 > plan["expires"]:
            require(plan.get("refresh_token"), "Reconnect your ChatGPT plan.")
            async with client() as http:
                response = await http.post(TOKEN, data=dict(client_id=plan["client_id"], resource=API,
                   grant_type="refresh_token", refresh_token=plan["refresh_token"]))
                require(response.is_success, "ChatGPT access expired. Please reconnect.")
                plan.update(session_data(plan,response.json()))
        token = plan["access_token"]
    return {"Authorization":"Bearer "+token}


def check(response):
    if response.status_code in (401,403):
        raise Problem("Access denied. Check your key, model access or plan connection.")
    if response.status_code == 429:
        raise Problem("Usage limit reached. Check your provider’s quota.")
    require(response.is_success, f"Provider returned HTTP {response.status_code}. Check the selected model.")


async def models(s, provider, key=""):
    async with client() as http:
        if provider == "ollama":
            response = await http.get(OLLAMA+"/tags")
            check(response)
            return [{"id": m["name"],"name":m["name"]} for m in response.json()["models"]
                    if not m.get("remote_host") and "cloud" not in m["name"].lower()]
        require(provider in ("plan","api"), "Select a provider.")
        response = await http.get(API+"/models",headers=await headers(s,provider,key))
        check(response)
        data = response.json()
        if provider == "plan":
            return [{"id":m["slug"], "name":m.get("display_name",m["slug"])}
                    for m in data["models"] if m.get("visibility")=="list"]
        return [{"id":m,"name":m} for m in sorted(row["id"] for row in data["data"])
                if m.startswith(("gpt-","o1","o3","o4")) and not any(n in m for n in
                   ["realtime","audio","transcribe","tts","image","search-preview"])]


async def complete(s, instruction, payload):
    provider, model = s["provider"], s["model"]
    prompt = RULES + "\n" + instruction
    if isinstance(payload.get("case"),dict) and payload["case"].get("evidence"):
        payload = {**payload,"case":{k:v for k,v in payload["case"].items() if k!="notes"}}
    context = json.dumps(payload, ensure_ascii=False)
    async with client() as http:
        if provider == "ollama":
            require(model in [m["id"] for m in await models(s,"ollama")],
                    "Install a local model in Ollama and select it in Settings.")
            r = await http.post(OLLAMA+"/chat",json={"model":model,"stream":False,
                  "messages":[{"role":"system","content":prompt},{"role":"user","content":context}],
                  "options":{"num_predict":750}})
            check(r)
            data = r.json()
            return data["message"]["content"], data.get("eval_count",0)+data.get("prompt_eval_count",0)
        params = dict(model=model, instructions=prompt, input=[dict(role="user",content=context)],
                      store=False, stream=True)
        if provider == "api":
            params["max_output_tokens"] = 1400
        chunks = []
        async with http.stream("POST",API+"/responses",headers=await headers(s,provider),json=params) as response:
            check(response)
            async for line in response.aiter_lines():
                if not line.startswith("data:") or line[5:].strip()=="[DONE]":
                    continue
                data = json.loads(line[5:])
                kind = data.get("type")
                if kind == "response.output_text.delta":
                    chunks.append(data["delta"])
                if kind == "response.completed":
                    return "".join(chunks), (data["response"].get("usage") or {}).get("total_tokens",0)
                if kind in ("response.incomplete","response.failed","error"):
                    error = data.get("response",{}).get("error") or data.get("error") or {}
                    if isinstance(error,dict) and "usage_limit" in error.get("code",""):
                        raise Problem("ChatGPT usage limit reached. Manage usage in Settings.")
                    raise Problem("Model request incomplete. Check model availability and usage.")
    raise Problem("Model stream interrupted. No draft saved.")

