"""hushcrew web service. Run one process on 127.0.0.1."""
import asyncio
from contextlib import closing, contextmanager
import os
from hushcrew import ROOT
import secrets
import time

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from hushcrew.access import boundaries
from hushcrew.access import approvals
from hushcrew.web import bulletin
from hushcrew.access import gateway
from hushcrew.access import case_access
from hushcrew.access import members
from hushcrew.access import staff_directory
from hushcrew.access import model_policy
from hushcrew.agents import academy
from hushcrew.integrations import alerts
from hushcrew.agents import bridge
from hushcrew.integrations import connectors
from hushcrew.integrations import providers
from hushcrew.agents import lineage, memory, note_index
from hushcrew.agents import intelligence
from hushcrew.agents import planning, runtime, verification
from hushcrew.core import vault
from hushcrew.operations import watch
from hushcrew.integrations import notifications
from hushcrew.core import recovery
from hushcrew.core.domain import (CLOSED, GROUPS, ROLES, Problem, active, assignment, check_model, choose, field,
                    hire, log, new_case, now, pick, profile, public, replace,
                    require, reserve, resolve, review, uid)

PORT = int(os.environ.get("HUSHCREW_PORT","8741"))
HOST = f"127.0.0.1:{PORT}"
COOKIE = f"hushcrew_{PORT}"
BASE = f"http://{HOST}"
STATIC = ROOT / "static"
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/assets",StaticFiles(directory=STATIC),name="assets")
gate = asyncio.Lock()
session = {}
attempts = []
pending = {}


def failure(message, status=400):
    return JSONResponse({"error":message},status_code=status)


@app.middleware("http")
async def boundary(request, call_next):
    origin, principal, expires = BASE, None, None
    if gateway.enabled():
        try:
            origin, principal, expires = gateway.verify(request.headers)
        except Exception:
            return failure("Sign in through the workspace identity proxy.", 403)
    if request.headers.getlist("host") != [origin.split("://", 1)[1]]:
        return failure("Open the local hushcrew address.",403)
    if request.method != "GET":
        if (request.headers.getlist("origin") != [origin] or request.headers.get("x-hushcrew") != "1"
                or request.headers.get("content-type") != "application/json"):
            return failure("Use this workspace’s own window.",403)
        length=request.headers.get("content-length","")
        if not length.isascii() or not length.isdigit() or len(length)>6 or int(length)>150000:
            return failure("Shorten the submitted record.",413)
    actor = gateway.identity.set(principal)
    expiry = gateway.deadline.set(expires)
    try:
        response = await call_next(request)
        if not gateway.fresh(principal):
            return failure("Sign in again.", 403)
    finally:
        gateway.identity.reset(actor)
        gateway.deadline.reset(expiry)
    response.headers.update({"Cache-Control":"no-store","Referrer-Policy":"no-referrer",
        "X-Content-Type-Options":"nosniff","X-Frame-Options":"DENY",
        "Content-Security-Policy":"default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"})
    return response


@app.get("/")
async def home():
    return FileResponse(STATIC/"index.html")


def locked_state():
    exists = vault.exists()
    status = dict(locked=True, exists=exists)
    if session and not session["id"] and session["until"] > time.monotonic():
        status["teamDesk"] = True
    if not exists and recovery.available():
        status["restore"] = True
    if exists and vault.legacy():
        status["upgrade"] = True
    if boundaries.location()[0] != "private":
        status["location"] = boundaries.location()
    return status


def expire_session():
    if session and (session["until"] <= time.monotonic() or session.get("root") != vault.workspace_dir().absolute()):
        session.clear()
        pending.clear()


def current(req, refresh=True):
    expire_session()
    if session.get("id") and session.get("principal") == gateway.current() and secrets.compare_digest(req.cookies.get(COOKIE,"").encode(), session["id"].encode()):
        if refresh:
            session["until"] = time.monotonic()+3600
        return session["key"]


@app.get("/api/state")
async def state(request: Request):
    async with gate:
        key = current(request)
        if not key:
            token = request.cookies.get(COOKIE, "")
            if members.digest(token) in session.get("employees", {}):
                try:
                    workspace = vault.load(session["key"])
                    with employee_access(token, workspace, refresh=True) as row:
                        if row:
                            return members.member_view(workspace, row)
                except Problem:
                    session.get("employees", {}).pop(members.digest(token), None)
            return locked_state()
        try:
            state = vault.load(key)
        except Problem:
            session.clear()
            pending.clear()
            return locked_state()
        if not watch.running(state):recover_interrupted(state)
        return owner_view(state)


@app.get("/api/live")
async def progress(request: Request):
    # One owner, one serialized writer. Publish stage metadata only, without taking
    # the command lock or reading the mutable case record.
    if not current(request,refresh=False):
        return failure("Locked",401)
    return {"stage":dict(runtime.live)}


def recover_interrupted(state):
    # The dispatcher holds the process-wide lock throughout each run. An in-flight
    # record still present when another command begins was interrupted previously.
    state.pop("reviewReservation", None)
    for run in state.get("runs", []):
        if run["status"]=="Running":
            run.update(status="Interrupted",finished=now())


def unlock(data):
    now_s = time.monotonic()
    attempts[:] = [t for t in attempts if t>now_s-60]
    require(len(attempts)<8,"Too many attempts. Wait a minute.")
    attempts.append(now_s)
    if data.get("restore") is True:
        require(data.get("create") is True,"Choose an empty workspace.")
        key=recovery.restore(data.get("password"))
    else:
        require(not (data.get("create") is True and recovery.available()),"Recovery file found. Reload to restore or move restore.hcrew out first.")
        key = vault.unlock(data.get("password"), data.get("create") is True, allow_upgrade=data.get("upgrade") is True)
    attempts.clear()
    session.clear()
    session.update(principal=gateway.current(), root=vault.workspace_dir().absolute(), id=secrets.token_urlsafe(32),key=key,until=now_s+3600)
    pending.clear()
    response = JSONResponse({"state":owner_view(vault.load(key))})
    response.set_cookie(COOKIE,session["id"],httponly=True,secure=gateway.enabled(),samesite="lax",max_age=86400)
    return response


@app.get("/auth/callback")
async def callback(request: Request):
    async with gate:
        key = current(request)
        params = request.query_params
        if not key or not pending or params.get("state")!=pending.get("state"):
            return RedirectResponse("/?connection=expired")
        return await finish_connection(key,params)


async def finish_connection(key,params):
    try:
        with watch.mutex("writer"):
            return await finish_locked(key,params)
    except watch.Busy:
        pending.clear()
        return RedirectResponse("/?connection=failed")


async def finish_locked(key,params):
    """Complete a confirmed consent in the current workspace while the gate is held."""
    transaction = pending.copy()
    pending.clear()
    try:
        cid = providers.issued_id(transaction,params)
        s = vault.load(key)
        plan = s["private"].setdefault("plan",{})
        plan.update(client_id=cid)
        vault.save(s,key)
        await providers.exchange(plan,transaction,params["code"])
        if s.get("provider")=="plan":
            alerts.pause(s)
            s["chatConnection"] = uid()
        log(s,"ChatGPT plan connected","Model permission granted")
        vault.save(s,key)
        return RedirectResponse("/?connection=ok")
    except Exception:
        return RedirectResponse("/?connection=failed")



async def infer(s,key,role,instruction,context,*,purpose,step=None):
    require(gateway.owner(gateway.current()), boundaries.DENIED)
    model_policy.validate_context(s, role, purpose, context, step)
    model = memory.selected_model(s,active(s,role))
    adapter = model_policy.adapter(s, purpose, model)
    usage, receipt = reserve(s, role, purpose=purpose, step=step)
    vault.save(s,key)
    try:
        async with asyncio.timeout(125):
            text, tokens = await providers.complete(adapter,instruction,context)
        require(gateway.owner(gateway.current()), boundaries.DENIED)
        text = model_policy.output(text, tokens, purpose)
        require(adapter == model_policy.adapter(s, purpose, memory.selected_model(s, active(s, role))),
                model_policy.DENIED)
        usage["tokens"] += tokens
        receipt.update(tokens=tokens, status="Returned")
        return text
    except Exception:
        log(s,"Model request incomplete",ROLES[role][0] + " · score unchanged")
        raise
    finally:
        # The reservation and any rotated provider authorization survive an interrupted job.
        vault.save(s,key)


async def route_case(s, key, data, *, feed=None, token=None):
    for flag in ("auto","fromChief","smart"):
        require(flag not in data or type(data[flag]) is bool, "Choose a review option.")
    case = new_case(data)
    case["spaceId"] = boundaries.workspace(s)
    case_access.create(s, case, data, feed)
    case_access.attach(session, s, case, data)
    case["number"] = len(s["cases"])+1
    if feed:
        case.update(feed=feed,alertKey=token)
        alerts.tasks(case)
    require(not data.get("smart"), "Model routing has been retired. Refresh and use local assignment.")
    preferred = {"Urgent": "lead", "High": "analyst"}.get(case["priority"]) if feed else None
    role, reasons = choose(s, case["group"], preferred=preferred)
    require(role, "No available specialist. Appoint an eligible role before starting this workflow.")
    method = "Role match and review history"
    if role == preferred:
        method = case["priority"]+" alert escalation"
    _, run_id = await runtime.perform(s, key, case, active(s, "chief"), "Assignment", infer,
                                      extra={"recommendation": role})
    assignment(s, case, role, method, run_id)
    case["decisions"][-1]["eligibility"] = reasons
    case["related"] = intelligence.related(s, case)
    s["cases"].insert(0,case)
    if not feed and s["studio"].get("continuous") and data.get("auto",True):
        case["continuous"]=s["studio"]["continuous"]
        return await watch.continuous_review(s,key,case)
    return await bridge.arrange(s,key,case,data,team_review,vault.save)


async def team_review(s,key,case):
    """Resume saved work for the same evidence, including a brief graded during a pause."""
    require(case["state"] not in CLOSED, "Reopen this case first.")
    last, peer, handoff = verification.stages(case)
    accepted = last and (last.get("grade") or {}).get("verdict") == "correct"
    view = lineage.View(s)
    resume = (accepted and case["state"] == "Ready" and verification.current(case, last)
              and all(view.reusable(case, row["run"], row["author"])
                      for row in (last, peer, handoff) if row))
    require(not (resume and handoff), "This draft already has a team handoff.")
    with planning.reserve_review(s, case, resume=resume):
        await finish_review(s, key, case, last, resume)


async def finish_review(s, key, case, last, resume):
    payload = {"id":case["id"]}
    # Persist with the first reservation or completed step. A denied request changes nothing.
    case["teamRequired"] = True
    if not last or (last["grade"] and not resume):
        await case_action(s,key,"draft",payload)
        vault.save(s,key)
    last, peer, handoff = verification.stages(case)
    require(not handoff, "This draft already has a team handoff.")
    if not peer:
        await case_action(s,key,"peer",payload)
        vault.save(s,key)
        peer=case["opinions"][-1]
    chief = active(s,"chief")
    text, run_id = await runtime.perform(s,key,case,chief,"Chief handoff",infer,
        extra=verification.comparison(s, case))
    memory.remember(chief,case,"Team handoff",text,run_id)
    case["messages"].append(verification.checkpoint(case, dict(
        id=uid(), author=chief["id"], handoff=last["id"], peer=peer["id"], text=text,
        method=memory.selected_model(s,chief) or "Guided handoff", grade=None, run=run_id, at=now())))
    log(s,chief["id"]+" completed a team handoff",case["id"])


async def case_action(s,key,action,data):
    if action in ("ask", "draft"):
        require(data.get("plan", False) is False, "Model tool selection has been retired. Refresh to use fixed reads.")
    case = pick(s["cases"],data.get("id"))
    agent = pick(s["agents"],case["agent"])
    latest = case["work"][-1] if case["work"] else None
    scheduled=case.get("watchJob",{})
    if scheduled.get("scheduled") and action in ("assign","draft","amend","resolve","teamReview") and not scheduled["attempts"]:
        watch.schedule(s,case,{"cancel":True})
    if action=="scheduleReview":
        watch.schedule(s,case,data)
    elif action=="teamReview":
        await team_review(s,key,case)
        if case.get("automation")=="Paused":
            case["automation"]="Ready for human review"
            if case.get("watchJob"):
                case["watchJob"]["held"] = False
                case["watchJob"].pop("holdReason", None)
            bridge.add_turn(active(s,"chief"),case["title"],"Resumed team handoff ready for human review.","Team review",case["id"])
    elif action=="review":
        review(s,case,data)
        academy.propose(s,case,data["kind"],pick(case[data["kind"]],data["item"]))
        if data.get("saveLesson") is True:
            graded = pick(case[data["kind"]], data.get("item"))
            author = pick(s["agents"], graded["author"])
            if author["active"]:
                memory.memory_change(s,"remember",dict(id=author["id"],scope=case["group"],
                    text=data.get("lesson"),source=case["id"]))
        if (watch.enrolled(s,case) and case["state"]=="Assigned" and data["kind"]=="work"
                and latest and latest["id"]==data["item"] and data["verdict"]=="error"
                and case.get("correctedVersion")!=case.get("evidenceVersion",0)):
            case["correctedVersion"]=case.get("evidenceVersion",0)
            log(s,"One correction requested",case["id"])
            return await watch.continuous_review(s,key,case)
    elif action=="planTasks":
        require(case["state"] not in CLOSED,"Reopen the case first.")
        await planning.add_tasks(s,key,case,infer)
    elif action in ("task", "toggleTask","dismissSuggestion"):
        runtime.change_task(s,case,data,action)
    elif action=="ask":
        require(case["state"] not in CLOSED,"Reopen the case first.")
        target = active(s,"chief") if data.get("to")=="chief" else agent
        question = field(data,"question",800)
        text, run_id = await runtime.perform(s,key,case,target,"Case question",infer,
            extra={"question":question})
        memory.remember(target,case,"Owner",question,run_id)
        memory.remember(target,case,"Reply",text,run_id)
        case["messages"].append(dict(id=uid(),author=target["id"],question=question,
            text=text,method=memory.selected_model(s,target) or "Guided checklist",grade=None,run=run_id,at=now()))
        log(s, target["id"]+" responded", case["id"])
    elif action=="peer":
        require(case["state"] not in CLOSED and latest,"Prepare a specialist brief first.")
        require(latest.get("evidenceVersion",0)==case.get("evidenceVersion",0),
                "Evidence changed. Prepare a new brief before requesting a second opinion.")
        require(not any(o["draft"]==latest["id"] for o in case["opinions"]),
                "This draft already has a second opinion.")
        author = pick(s["agents"], latest["author"])
        role, reasons = planning.peer_role(s, case, author)
        require(role, "No independent reviewer is available. Check appointments and remaining role limits.")
        peer = active(s,role) or hire(s,role,"Second opinion requested by "+active(s,"chief")["name"])
        text, run_id = await runtime.perform(s,key,case,peer,"Second opinion",infer)
        memory.remember(peer, case, "Second opinion",text,run_id)
        case["opinions"].append(verification.checkpoint(case, dict(
            id=uid(), author=peer["id"], draft=latest["id"], sourceOnly=True, eligibility=reasons, text=text,
            method=memory.selected_model(s,peer) or "Guided checklist", grade=None, run=run_id, at=now())))
        log(s,peer["id"]+" provided a second opinion",case["id"])
    elif action=="resolve":
        resolve(s,case,data)
    elif action=="reopen":
        require(case["state"] in CLOSED,"This case is already open.")
        case["state"]="Assigned"
        if not agent["active"]:
            case["agent"]=(active(s,agent["role"]) or hire(s,agent["role"],"Reopened case"))["id"]
        log(s,"Case reopened",case["id"])
    else:
        require(case["state"] not in CLOSED,"Reopen this case first.")
        require(not latest or latest["grade"], "Review the pending draft first.")
        if action=="assign":
            assignment(s,case,field(data,"role"),"Owner override")
            case.pop("continuous",None)
            case["state"]="Assigned"
        elif action=="amend":
            note = field(data,"note",3000)
            require(len(case["notes"])+len(note)<11997,"Case notes are full.")
            case["notes"]+="\n\n"+note
            case["owner"]=field(data,"owner",100)
            case["evidenceVersion"]=case.get("evidenceVersion",0)+1
            note_index.discard(s)
            case["related"] = intelligence.related(s, case)
            for other in s["cases"]:
                if case["id"] in other.get("related", ()):
                    other["related"] = intelligence.related(s, other)
            case["state"]="Assigned"
            log(s,"Evidence added",case["id"])
            if watch.enrolled(s,case):
                return await watch.continuous_review(s,key,case)
        elif action=="draft":
            text, run_id = await runtime.perform(s,key,case,agent,"Brief",infer)
            memory.remember(agent,case,"Brief",text,run_id)
            case["work"].append(verification.checkpoint(case, dict(
                id=uid(), at=now(), text=text, author=agent["id"], grade=None,
                method=memory.selected_model(s,agent) or "Guided template", run=run_id)))
            case["state"]="Review"
            log(s, agent["id"]+" prepared a brief",case["id"])
        else:
            raise Problem("Unknown case action.")
    case["updated"]=now()
    return {"case":case["id"]}


async def commands(s,key,action,data):
    require(not s.get("recoveryHold") or action in recovery.LOCAL_REVIEW, recovery.HELD)
    if action == "reconcileRecovery":
        recovery.reconcile(s, data)
        return {}
    if action == "modelAccess":
        return model_policy.configure(s, data)
    if action in bridge.ACTIONS:
        return await bridge.command(s,key,action,data,infer,runtime.live)
    if action=="connect":
        pending.clear()
        transaction,url = providers.start(s,BASE+"/auth/callback")
        pending.update(transaction)
        return {"url":url}
    if action=="welcome":
        s["welcomed"]=True
    elif action=="disconnect":
        provider=field(data,"provider")
        if provider=="plan":
            pending.clear()
            revoked=await providers.disconnect(s)
        else:
            require(provider=="api","Unknown connection.")
            s["private"].pop("api",None)
            revoked=True
        for person in s["agents"]:
            person["models"].pop(provider,None)
        if provider==s["provider"]:
            s["chatConnection"] = uid()
            alerts.pause(s)
            s["studio"]["auto"]=False
            s.update(provider="guided",model="")
        log(s,"Connection removed",provider)
        return {"revoked":revoked}
    elif action in ("models","provider"):
        provider=field(data,"provider")
        require(not s.get("budgetReview") or provider in ("guided", "ollama"),
                "Reconcile this month’s usage in Settings before reconnecting a cloud provider.")
        api_key=field(data,"apiKey",500,True)
        require(provider in ["api","guided","plan","ollama"],"Choose a connection.")
        if action=="models":
            try:
                choices=await providers.models(s,provider,api_key)
            finally:
                if provider=="plan":
                    vault.save(s,key)
            return {"models":choices}
        model=""
        if provider!="guided":
            model=check_model(field(data,"model"))
            try:
                choices=await providers.models(s,provider,api_key)
            finally:
                if provider=="plan":
                    vault.save(s,key)
            require(model in [m["id"] for m in choices],"Choose an available model.")
        if provider=="api" and api_key:
            s["private"]["api"]=api_key
            for person in s["agents"]:
                person["models"].pop("api",None)
        if provider!=s["provider"] or model!=s["model"] or api_key:
            s["chatConnection"] = uid()
            alerts.pause(s)
            s["studio"]["auto"]=False
        s.update(provider=provider,model=model)
        log(s,"Connection selected",provider)
    elif action=="question":
        require(s["provider"],"Select a connection first.")
        setup=profile(data)
        s["onboarding"]=setup
        if not model_policy.permits(s, "setup"):
            query=f"What decision should we help you make at {setup['company']}, and who signs off?"
        else:
            query=await infer(s,key,"chief",
                memory.instruction(s,active(s,"chief")) + "\nAsk one short, friendly follow-up question about the person's stated defensive goal or responsibilities. "
                "Do not ask for secrets or identifiers. Output only this question, under 30 words.",
                dict(setup,preferences=bridge.preferences(active(s,"chief"))), purpose="setup")
        setup["question"]=query[:300]
        s["studio"]["step"]=5
    elif action=="profile":
        require(s["provider"],"Select a connection first.")
        s["profile"]=profile(data)
        s.pop("chatConnection", None)
        s["studio"]["named"]=True
        s["onboarding"]={}
        log(s,"Workspace brief saved","Owner settings")
    elif action=="reconcileBudget":
        intelligence.reconcile(s, data)
    elif action=="limits":
        caps=data.get("caps")
        require(isinstance(caps,dict) and set(caps)==set(ROLES),"Check the role limits.")
        require(all(type(x) is int and 0<=x<=100000 for x in [data.get("limit"),*caps.values()]),
                "Use whole numbers from 0 to 100,000.")
        intelligence.configure_budget(s,data)
        s.update(caps=caps,limit=data["limit"])
        log(s,"Monthly limits changed",f"{s['limit']} model requests")
    elif action in ("browse","addServer","removeServer"):
        if action=="addServer":
            conn=dict(id=uid(), name=field(data,"name",60),
                url=str(connectors.endpoint(field(data,"url",600))),bearer=field(data,"bearer",2000,True))
            require(not any(c["url"]==conn["url"] for c in s["connectors"]),"Server already connected.")
            result=await connectors.browse(conn)
            s["connectors"].append(conn)
            log(s,"MCP connected",conn["id"])
            return {"catalog":result,"id":conn["id"]}
        cid=data.get("id")
        if action=="browse":
            require(cid!="builtin" or "handbook" in s["installed"],"Install Review handbook first.")
            conn={"id":cid} if cid=="builtin" else pick(s["connectors"],cid)
            require(cid == "builtin" or conn.get("identity"),
                    "Remove and reconnect this older MCP server to verify its identity.")
            resource = field(data, "uri", 2000, True)
            catalog = await connectors.browse(conn, resource, field(data, "stamp", 64, True))
            if resource:
                catalog["preview"] = case_access.preview(session, s, conn, resource, catalog)
            return {"catalog":catalog}
        conn=pick(s["connectors"],cid)
        s["connectors"].remove(conn)
        log(s,"MCP disconnected",conn["id"])
    else:
        require(s["profile"],"Finish your security brief first.")
        if action in staff_directory.ADMIN:
            return staff_directory.administer(s, action, data, vault.header(s, key))
        if action in members.ADMIN:
            return members.administer(s, action, data)
        if action in ("shareChecklist","inspectChecklist","revokeChecklist"):
            return bulletin.manage(s, data, action, vault.header(s, key))
        if action == "protectCase":
            require(set(data) == {"rev", "id", "protection"} and data["id"], case_access.MISSING)
            case_access.tighten(s, data)
            return {}
        if action == "defaultProtection":
            require(set(data) == {"rev", "protection"}, case_access.MISSING)
            case_access.tighten(s, data)
            return {}
        if action == "exportCase":
            return case_access.export_case(s, data)
        if action == "restrictSharing":
            boundaries.restrict_sharing(s, data)
            return {}
        if action == "issueReview":
            return boundaries.issue(s, data, vault.header(s, key))
        if action == "revokeReview":
            boundaries.revoke(s, data)
            return {}
        if action == "authorizeQueue":
            watch.authorize_queue(s)
            return {}
        if action=="backup":
            try:
                path=recovery.snapshot(key)
            except OSError:
                raise Problem("Could not save a recovery copy. Check disk space and folder permissions.") from None
            log(s,"Recovery copy verified",path.name)
            return {"path":str(path)}
        if action=="signIn":
            watch.startup(s,key,data)
        elif action=="notifications":
            notifications.configure(s,data)
        elif action=="reconcileDelivery":
            notifications.reconcile(s, data)
        elif action=="retryNotifications":
            channel=notifications.settings(s)
            require(channel and channel["attempts"]>=notifications.MAX_ATTEMPTS,"No held notifications.")
            channel["attempts"]=0
            log(s,"Slack delivery resumed","Retry on next eligible cycle")
        elif action=="background":
            watch.control(s,key,data)
        elif action=="pager":
            await watch.connect_pager(s,data)
        elif action=="acknowledge":
            c=pick(s["cases"],data.get("id"))
            require(c.get("feed") and c["state"] not in CLOSED and not c.get("acknowledged"),
                    "Choose an unacknowledged alert.")
            c["acknowledged"]=dict(at=now(),by=s["profile"]["name"])
            log(s,"Alert acknowledged",f"SEC-{c['number']:03}")
        elif action=="alertSource":
            alerts.connect(s,data)
        elif action in ("testAlert","pollAlerts","checkAlerts"):
            require(action=="testAlert" or not watch.running(s),"Background monitoring owns the queue. Refresh status instead.")
            return await alerts.process(s,key,route_case,test=action=="testAlert")
        elif action in academy.MARKET_ACTIONS:
            academy.market(s,action,data)
        elif action in academy.LEARNING_ACTIONS:
            if action=="reflectRule":
                procedure=pick(s["rules"],data.get("id"))
                person=pick(s["agents"],procedure["agent"])
                runtime.live.update(agent=person["name"],role=person["role"],phase="Editing a suggestion")
            await academy.change(s,key,action,data,infer)
        elif action=="curation":
            s["curation"]["enabled"]=data.get("enabled") is True
            log(s,"Learning preferences changed","Enabled" if s["curation"]["enabled"] else "Suggestions paused")
        elif action in ("remember","reviseNote","forget","clearContext"):
            memory.memory_change(s,action,data)
        elif action=="modelOverride":
            target = pick(s["agents"],data.get("id"))
            provider=s["provider"]
            require(target["active"] and provider!="guided","Choose a model connection first.")
            value=field(data,"model",160,True)
            if value:
                check_model(value)
                try:
                    models=await providers.models(s,provider)
                finally:
                    if provider=="plan":
                        vault.save(s,key)
                require(value in [row["id"] for row in models],"Choose an available model.")
                target["models"][provider]=value
            else:
                target["models"].pop(provider,None)
            if target["role"] == "chief":
                s.pop("chatConnection", None)
            alerts.pause(s)
            log(s,"Agent model changed",target["id"])
        elif action=="configure":
            memory.configure(s,data)
        elif action=="hire":
            hire(s,field(data,"role"),"Requested by workspace owner")
        elif action=="dismiss":
            target=pick(s["agents"],data.get("id"))
            require(target["active"] and target["role"]!="chief","The security chief needs a successor.")
            require(not any(c["agent"]==target["id"] and c["state"] not in CLOSED for c in s["cases"]),
                    "Reassign the open cases first, or replace the specialist.")
            target.update(active=False,retired=now(),reason="Released by the workspace owner")
            log(s,"Specialist dismissed",target["id"])
        elif action=="replace":
            replace(s,pick(s["agents"],data.get("id")),field(data,"reason"))
        elif action=="create":
            return await route_case(s,key,data)
        else:
            return await case_action(s,key,action,data)
    return {}


def owner_view(s):
    return dict(public(s), recoveryMatrix=recovery.matrix(s), verification=verification.owner_checks(s), teamAccess=members.owner_view(s), bulletins=bulletin.view(s),
                identityProxy=gateway.enabled(), checklistTemplates=planning.CHECKS)


@contextmanager
def employee_access(token, s, *, refresh=False):
    row = members.lookup(session, token, s, refresh=refresh) if gateway.owner(session.get("principal")) else None
    if not row:
        yield None
        return
    with staff_directory.access(row) as status:
        if status not in ("Local", "Linked"):
            members.drop_sessions(session, row["id"])
            row = None
        yield row


async def employee_command(action, request, data):
    """Called under the web gate. This path never invokes owner commands or public()."""
    expire_session()
    token = request.cookies.get(COOKIE, "")
    if not gateway.owner(session.get("principal")) or not gateway.fresh(gateway.current()):
        return failure(members.INVALID, 401)
    if action in members.AUTH:
        if gateway.enabled() and str(data.get("handle","")).strip().lower() != gateway.current()["login"]:
            return failure(members.INVALID, 401)
        if not session or current(request, refresh=False):
            return failure(members.INVALID, 401)
        key = session["key"]
        failures = session.setdefault("loginAttempts", [])
        stamp = time.monotonic()
        failures[:] = [t for t in failures if t > stamp-60]
        if len(failures) >= 8:
            return failure("Too many sign-in attempts. Wait a minute.", 429)
        failures.append(stamp)
        with watch.mutex("writer"):
            s = vault.load(key)
            row = members.authenticate(s, action, data)
            with staff_directory.access(row) as status:
                require(status in ("Local", "Linked"), members.INVALID)
                require(session["until"] > time.monotonic(), members.INVALID)
                if action == "memberEnroll":
                    vault.save(s, key)
                session.get("employees", {}).pop(members.digest(token), None)
                response = JSONResponse({"state": members.member_view(s, row)})
                response.set_cookie(COOKIE, members.start_session(session, row), httponly=True,
                                    samesite="strict", secure=gateway.enabled(), max_age=members.LIFETIME)
        failures.pop()
        return response
    clients = session.get("employees", {})
    ref = members.digest(token)
    if ref not in clients:
        return failure("Employee access ended. Sign in again.", 401)
    if action == "memberLogout":
        del clients[ref]
        response = JSONResponse({"state": locked_state()})
        response.delete_cookie(COOKIE)
        return response
    key = session["key"]
    if action == "memberSync":
        s = vault.load(key)
        with employee_access(token, s) as row:
            if not row:
                return failure("Employee access ended. Sign in again.", 401)
            return {"state": members.member_view(s, row)}
    with watch.mutex("writer"):
        s = vault.load(key)
        with employee_access(token, s, refresh=True) as row:
            if not row:
                return failure("Employee access ended. Sign in again.", 401)
            if members.ACTIONS[members.role_of(row)] != action:
                return failure("This action is unavailable for your role.", 403)
            await members.decide(s, row, action, data)
            vault.save(s, key)
            return {"state": members.member_view(s, row)}


@app.post("/api/{action}")
async def command(action: str, request: Request):
    try:
        try:
            data=await request.json()
        except (UnicodeError, ValueError):
            return failure("Invalid request. Reload this page.")
        require(isinstance(data,dict),"Enter a record.")
        require(not set(data).intersection({"boundary", "branch", "department", "spaceId", "workspace",
                                            "actor", "membership", "classification", "ownerId"}),
                "Workspace and access are chosen by the server.")
        async with gate:
            if action.startswith("member"):
                return await employee_command(action, request, data)
            if not gateway.owner(gateway.current()):
                return failure("Owner access required.", 403)
            if gateway.enabled() and action in ("inspectReview","issueReview","connect","signIn"):
                return failure("This action requires the local workspace.", 403)
            if action == "inspectReview":
                require(set(data) == {"code"}, boundaries.NO_REVIEW)
                with closing(vault.database()) as db:
                    return {"review": boundaries.inspect_review(db, data["code"], vault.TAG_LENGTH)}
            if action=="unlock":
                return unlock(data)
            key=current(request,refresh=action not in ('pollAlerts','syncWatch'))
            if not key:
                return failure("Workspace locked. Unlock to continue.",401)
            if action=="teamDesk":
                require(vault.load(key)["private"].get("members"), "Invite an employee first.")
                session.update(id=None, until=time.monotonic()+members.LIFETIME)
                pending.clear()
                response=JSONResponse({"state":locked_state()})
                response.delete_cookie(COOKIE)
                return response
            if action=="lock":
                session.clear()
                pending.clear()
                response=JSONResponse({"state":locked_state()})
                response.delete_cookie(COOKIE)
                return response
            if action in ("pollAlerts","syncWatch"):
                latest=vault.load(key)
                if action=="syncWatch" or watch.running(latest):
                    return {"state":owner_view(latest),"synced":True}
            with watch.mutex("writer"):
                s=vault.load(key)
                require(action == "revokeMember" or data.get("rev")==s["rev"],"Workspace changed. Refresh before retrying.")
                require(not s.get("recoveryHold") or action in recovery.LOCAL_REVIEW, recovery.HELD)
                tokens=request.headers.getlist("x-hushcrew-approval")
                require(len(tokens)<=1,approvals.INVALID)
                challenge=approvals.check(session,s,action,data,tokens[0] if tokens else None)
                if challenge:
                    # The web client explicitly asks to receive an interactive preview.
                    status = 200 if request.headers.get("x-hushcrew-preview")=="1" else 428
                    return JSONResponse(challenge,status_code=status)
                memory.prepare(s)
                recover_interrupted(s)
                academy.curate(s)
                try:
                    result=await commands(s,key,action,data)
                    require(gateway.owner(gateway.current()), boundaries.DENIED)
                finally:
                    runtime.live.clear()
                if action not in ("models","browse") and not result.get("unchanged"):
                    academy.curate(s)
                    vault.save(s,key)
                if action in ("revokeMember", "assignMember", "requestLink"):
                    members.drop_sessions(session, data["id"])
                return {"state":owner_view(s),**result}
    except Problem as exc:
        return failure(str(exc))
    except (httpx.HTTPError,TimeoutError):
        return failure("Couldn’t reach the provider. For Ollama, check that it’s running on port 11434.")
    except Exception:
        return failure("Couldn’t complete the request. Check the selected service and try again.",502)

