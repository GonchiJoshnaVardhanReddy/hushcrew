"""Opt-in defensive review worker. No network listener. Optional outbound status updates."""
import argparse
import asyncio
import tempfile
from contextlib import closing, contextmanager
from datetime import datetime
from getpass import getpass
import hashlib
import json
import os
from pathlib import Path
from hushcrew import ROOT
import re
import sqlite3
import subprocess
import sys
import time

import httpx
from hushcrew.integrations import alerts
from hushcrew.access import gateway
from hushcrew.access import boundaries
from hushcrew.access import case_access
from hushcrew.agents import memory, planning, verification
from hushcrew.integrations import notifications
from hushcrew.core import recovery
from hushcrew.operations import signin
from hushcrew.core import vault
from hushcrew.core.domain import CLOSED, GROUPS, Problem, active, field, log, now, require, uid
from hushcrew.core.workspace import workspace_dir

try:
    from hushcrew_recall import rank_deadlines as _native_rank
except ImportError:
    _native_rank = None

MAX_QUEUE=500
WINDOW=30
SLA={"Urgent":15,"High":60,"Normal":240,"Low":1440}
HOSTS={"US":"https://api.pagerduty.com/incidents","EU":"https://api.eu.pagerduty.com/incidents"}


class Busy(Problem):
    pass


@contextmanager
def mutex(name):
    """Separate OS-backed SQLite locks. Closing a crashed process releases its locks."""
    path=workspace_dir()
    path.mkdir(parents=True,exist_ok=True,mode=0o700)
    db=sqlite3.connect(path/(name+".sqlite"),timeout=0,isolation_level=None)
    try:
        try:
            db.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            raise Busy("Another review is running. Try again shortly.") from exc
        yield
    finally:
        db.close()


def config(s):
    return s["private"].setdefault("watch",{})


def running(s):
    return live_grant(s, config(s).get("generation"))


def pager_ready(s, binding=None):
    pager = config(s).get("pager", {})
    return (not s.get("recoveryHold") and pager.get("binding") == (binding or alerts.binding(s))
            and gateway.owner(pager.get("principal")))


def enabled(s):
    return not s.get("recoveryHold") and (bool(s.get("studio",{}).get("continuous")) or pager_ready(s)
                                          or any(f["enabled"] for f in alerts.describe(s)))


def heartbeat(status,**metrics):
    # Only health counters, never case data, IDs or provider settings.
    with closing(sqlite3.connect(workspace_dir()/"health.sqlite",timeout=2)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS health (id INTEGER PRIMARY KEY, body TEXT)")
        db.execute("INSERT OR REPLACE INTO health VALUES(1,?)",
                   (json.dumps(dict(checked=time.time(),status=status,**metrics)),))


def health():
    try:
        path=workspace_dir()/"health.sqlite"
        if path.is_file():
            with closing(sqlite3.connect(path,timeout=.1)) as db:
                result=json.loads(db.execute("SELECT body FROM health WHERE id=1").fetchone()[0])
                if result["status"]!="Stopped" and not 0<=time.time()-result["checked"]<125:
                    result["status"]="Stale"
                return result
    except (sqlite3.Error,TypeError,KeyError,ValueError):
        pass
    return {"status":"Offline"}


def rank_deadlines(rows):
    """Return stable (deadline, input index) pairs and the earliest receipt time."""
    if _native_rank is not None and 0 < len(rows) <= 4096:
        try:
            return _native_rank(rows)
        except ValueError:
            # Older vaults may have fractional seconds or another UTC offset.
            # Parse the whole batch together. Invalid dates still fail closed.
            pass
    order = []
    oldest = None
    for index, (stamp, minutes) in enumerate(rows):
        received = datetime.fromisoformat(stamp).timestamp()
        order.append((received + minutes * 60, index))
        if oldest is None or received < oldest:
            oldest = received
    order.sort()
    return order, oldest


def queue_times(queue):
    return [(entry["received"], SLA[entry["row"][-1]]) for entry in queue]


def queue_metrics(s, clock):
    queue = config(s).get("queue", [])
    order, oldest = rank_deadlines(queue_times(queue))
    return dict(queued=len(queue),
                suspended=len(queue) - sum(1 for _ in approved_entries(s, queue)),
                queueOverdue=sum(deadline <= clock for deadline, _ in order),
                oldestWait=0 if oldest is None else max(0, int(clock - oldest)))


def attention(s, clock):
    cases = [c for c in s["cases"] if c.get("feed") not in (None, "sample")
             and c["state"] not in CLOSED and not c.get("acknowledged")]
    order, _ = rank_deadlines([(c.get("received", c["created"]), SLA[c["priority"]]) for c in cases])
    rows = []
    for deadline, index in order:
        c = cases[index]
        rows.append(dict(id=c["id"], number=c["number"], priority=c["priority"],
                         deadline=deadline, overdue=clock >= deadline))
    return rows


def held_cases(s):
    return [c["id"] for c in s["cases"] if c.get("watchJob", {}).get("held")
            and c["state"] not in CLOSED and c.get("automation") == "Paused"]


def describe(s):
    cfg=config(s)
    pager=cfg.get("pager",{})
    info=health()
    if not running(s):
        info={"status":"Stopped"}
    info={key:val for key,val in info.items() if key in
          ("status","checked","invalid","capacity","overdue","held","suspended","pagerError","queued","sourcesReady","deliveryError","deliveryPending","backupError","queueOverdue","oldestWait")}
    if info.get("status") not in ("Running","Reviewing","Attention","Error","Starting","Stale","Stopped","Offline"):
        info={"status":"Offline"}
    return dict(enabled=running(s),health=info, **consent_summary(s),
                signIn=signin.status(),slack=notifications.status(s),queued=len(cfg.get("queue",[])),
                pager=bool(pager),connected=pager_ready(s),service=pager.get("service",""),
                region=pager.get("region","US"),attention=attention(s,time.time()),
                held=held_cases(s))


def safe_text(text):
    require(text.isprintable(),"Expected printable incident metadata.")
    return text


async def fetch_pager(pager,transport=None,*,authorized=None):
    """Bounded snapshot of open incidents. Only explicit service, region and read methods."""
    headers={"Authorization":"Token token="+pager["token"],
             "Accept":"application/vnd.pagerduty+json;version=2"}
    rows=[]
    async with httpx.AsyncClient(timeout=8,trust_env=False,follow_redirects=False,
                                 transport=transport) as client:
        offset=0
        for _ in range(5):
            require(gateway.owner(gateway.current()) and gateway.owner(pager.get("principal"))
                    and (authorized is None or authorized()),
                    "Incident source authorization ended.")
            params={"service_ids[]":pager["service"],"statuses[]":["triggered","acknowledged"],
                    "limit":100,"offset":offset,"date_range":"all","sort_by":"created_at:desc"}
            async with client.stream("GET",HOSTS[pager["region"]],headers=headers,params=params) as res:
                res.raise_for_status()
                raw=bytearray()
                async for chunk in res.aiter_bytes():
                    require(len(raw)+len(chunk)<=4194304,"PagerDuty page too large.")
                    raw.extend(chunk)
                page=json.loads(raw)
            require(isinstance(page,dict) and isinstance(page.get("incidents"),list)
                    and len(page["incidents"])<=100,"Invalid PagerDuty page.")
            for item in page["incidents"]:
                require(isinstance(item,dict) and isinstance(item.get("service"),dict)
                        and item["service"].get("id")==pager["service"],"Check service scope.")
                if item.get("status") not in ("triggered","acknowledged"):
                    continue
                event=safe_text(field(item,"id",80))
                title=safe_text(field(item,"title",4096))[:130]
                created=safe_text(field(item,"created_at",60))
                note=f"PagerDuty incident {event} · {item['status']} · opened {created}. {title}"
                priority="Urgent" if item.get("urgency")=="high" else "Normal"
                token=hashlib.sha256(("pagerduty:"+pager["region"]+":"+pager["service"]+":"+event).encode()).hexdigest()
                rows.append(("pagerduty",token,event,title,note,priority))
            if not page.get("more"):
                return rows,False
            require(page["incidents"],"Invalid PagerDuty pagination.")
            offset+=len(page["incidents"])
    return rows,True


async def connect_pager(s,data):
    cfg=config(s)
    if data.get("enabled") is False:
        alerts.suspend_work(s, "pagerduty")
        cfg.pop("pager",None)
        log(s,"PagerDuty disconnected","Read access removed from workspace")
        return
    require(not s.get("recoveryHold") and gateway.owner(gateway.current()), boundaries.DENIED)
    require(data.get("enabled") is True,"Choose a connection mode.")
    region=field(data,"region",2)
    service=field(data,"service",48)
    token=field(data,"token",512)
    require(region in HOSTS and re.fullmatch("[A-Z0-9]+",service) and token.isascii()
            and token.isprintable() and " " not in token,"Check the service ID, region and read-only key.")
    pager=dict(service=service,token=token,region=region,binding=alerts.binding(s),principal=gateway.current())
    try:
        async with asyncio.timeout(30):
            await fetch_pager(pager)
    except Exception:
        raise Problem("PagerDuty read failed. Check region, service ID, permissions and availability.") from None
    require(gateway.owner(gateway.current()), boundaries.DENIED)
    if cfg.get("pager"):
        alerts.suspend_work(s, "pagerduty")
    cfg["pager"]=pager
    log(s,"PagerDuty connected",service+" · "+region)


def source_scopes(s):
    """Snapshot source settings for a single synchronous pass. Never cache grants."""
    binding = alerts.binding(s)
    scopes = {kind: [binding] for kind in alerts.SOURCES if alerts.connected(s, kind, binding)}
    pager = config(s).get("pager", {})
    if pager_ready(s, binding):
        scopes["pagerduty"] = [binding, pager["region"], pager["service"]]
    return scopes


def scope(s, kind):
    return source_scopes(s).get(kind)


def review_settings(state, group):
    from hushcrew.access import model_policy
    from hushcrew.agents import academy
    roles = ["chief", *GROUPS[group]]
    settings = [model_policy.settings(state),
                [(r, state["policies"][r], state["caps"][r]) for r in roles],
                state["limit"], state.get("allocation"), sorted(state["installed"]),
                *[(p["id"], p["activation"]) for p in academy.skills(state, group) if p.get("activation")]]
    if state["provider"] != "guided":
        # Another month's allowance needs a fresh decision for unfinished work.
        settings.append(now()[:7])
    return settings


def queue_policy(s):
    # Waiting records predate the assigned case. Save the applicable settings at intake.
    return verification.digest([boundaries.workspace(s), s["profile"], *review_settings(s, "Alert review")])


def needs_consent(row, policy):
    return (bool(row.get("pendingConsent")) or row.get("queuePolicy") != policy
            or row.get("protection") not in case_access.LEVELS
            or "principal" not in row or not gateway.owner(row["principal"]))


def matches(row, workspace, scopes):
    return (row.get("spaceId") == workspace and row.get("protection") in case_access.LEVELS
            and bool(row.get("scope")) and row["scope"] == scopes.get(row["row"][0]))


def approved_entries(s, queue):
    if not queue or s.get("recoveryHold"):
        return
    workspace = boundaries.workspace(s)
    scopes = source_scopes(s)
    policy = queue_policy(s)
    for row in queue:
        if matches(row, workspace, scopes) and not needs_consent(row, policy):
            yield row


def pending_entries(s):
    queue = config(s).get("queue", [])
    if not queue:
        return [], []
    workspace = boundaries.workspace(s)
    scopes = source_scopes(s)
    policy = queue_policy(s)
    pending = [row for row in queue if needs_consent(row, policy)]
    return pending, [row for row in pending if matches(row, workspace, scopes)]


def consent_summary(s, entries=None):
    pending, eligible = pending_entries(s) if entries is None else entries
    sources = {}
    for row in eligible:
        name = alerts.SOURCES.get(row["row"][0], "PagerDuty")
        sources[name] = sources.get(name, 0) + 1
    return dict(awaitingConsent=len(pending), matchingQueued=len(eligible), matchingSources=sources)


def authorize_queue(s):
    require(not s.get("recoveryHold"), recovery.HELD)
    require(gateway.owner(gateway.current()), boundaries.DENIED)
    _, eligible = pending_entries(s)
    require(eligible, "Reconnect the original source and model before approving queued work.")
    policy = queue_policy(s)
    for entry in eligible:
        entry.pop("pendingConsent", None)
        entry.update(principal=gateway.current(), queuePolicy=policy)
    log(s, "Queued work approved", f"{len(eligible)} records")


def add_queue(s,rows):
    require(not s.get("recoveryHold") and gateway.owner(gateway.current()), boundaries.DENIED)
    cfg=config(s)
    queue=cfg.setdefault("queue",[])
    known={c.get("alertKey") for c in s["cases"]}|{x["row"][1] for x in queue}
    overflow=False
    scopes = source_scopes(s)
    workspace = boundaries.workspace(s)
    policy = queue_policy(s)
    for row in sorted(rows,key=lambda x:SLA[x[-1]]):
        if row[1] in known:
            continue
        consent=scopes.get(row[0])
        if not consent:
            continue
        if len(queue)>=MAX_QUEUE:
            overflow=True
            break
        queue.append(dict(spaceId=workspace, protection=s["defaultProtection"], principal=gateway.current(),
                          row=list(row), scope=consent, received=now(), queuePolicy=policy))
        known.add(row[1])
    order, _ = rank_deadlines(queue_times(queue))
    queue[:] = [queue[i] for _, i in order]
    return overflow


def enrolled(s,c):
    return bool(c.get("continuous")) and c["continuous"]==s["studio"].get("continuous")


def review_policy(state, case):
    """A saved job may only resume under the same evidence, grants and spending limits."""
    return verification.digest([
        verification.source_key(case), case["protection"], case.get("sharing", "Delegatable"),
        case["agent"], active(state, "chief")["id"], alerts.binding(state), *review_settings(state, case["group"]),
    ])


def hold(state, case, reason):
    case["watchJob"].update(held=True, holdReason=reason)
    case["automation"] = "Paused"
    log(state, "Review held for operator", f"SEC-{case['number']:03} · {reason}")


async def continuous_review(s,key,c):
    """Persist a single owner-authorized review before calling any provider."""
    version=c.get("evidenceVersion",0)
    planning.owner_checks(s,c)
    c.update(automation="Assigned",watchJob=dict(reviewPolicy=review_policy(s,c),principal=gateway.current(),spaceId=boundaries.workspace(s),sourceCase=c["id"],attempts=0,next=0,scope=alerts.binding(s),
             agent=c["agent"],version=version,held=False,continuous=c["continuous"],
             prior=c["work"][-1]["id"] if c["work"] else None))
    await run_job(s,key,c,time.time())
    return dict(case=c["id"],paused=c["automation"]=="Paused")


def schedule(s,c,data):
    """One owner-authorized first review tied to this monitoring session."""
    if data.get("cancel") is True:
        require(c.get("watchJob",{}).get("scheduled"),"No scheduled review.")
        c.pop("watchJob")
        c.pop("automation",None)
        log(s,"Scheduled review cancelled",c["id"])
        return
    require(running(s),"Start monitoring before scheduling a review.")
    require(not c.get("feed") and not c["work"] and c["state"]=="Assigned" and
            len(c["decisions"])==1 and not c.get("watchJob"),"Choose an unstarted manual case.")
    at=data.get("at")
    require(type(at) is int and time.time()<at<=time.time()+90*86400,
            "Choose a future time within 90 days.")
    c.update(automation="Assigned",watchJob=dict(reviewPolicy=review_policy(s,c),principal=gateway.current(),spaceId=boundaries.workspace(s),sourceCase=c["id"],scheduled=at,next=at,attempts=0,
        generation=config(s)["generation"],agent=c["agent"],scope=alerts.binding(s),
        version=c.get("evidenceVersion",0),held=False))
    log(s,"Review scheduled",c["id"])


def retryable(s,c):
    job=c.get("watchJob")
    if (s.get("recoveryHold") or not job or "principal" not in job or not gateway.owner(job["principal"])
            or job.get("spaceId") != boundaries.workspace(s) or job.get("sourceCase") != c["id"]):
        return False
    if job.get("reviewPolicy") != review_policy(s, c):
        return False
    if c["state"] in CLOSED or c.get("automation") not in ("Assigned","Paused"):
        return False
    if c.get("evidenceVersion",0)!=job["version"] or c["agent"]!=job["agent"] or len(c["decisions"])!=1:
        return False
    if job.get("scheduled"):
        return (job["generation"]==config(s).get("generation") and job["scope"]==alerts.binding(s)
                and (not c["work"] or (job["attempts"] and not c["work"][-1]["grade"])))
    if job.get("continuous"):
        if not enrolled(s,c) or job["continuous"]!=c["continuous"] or job["scope"]!=alerts.binding(s):
            return False
        return not c["work"] or not c["work"][-1]["grade"] or c["work"][-1]["id"]==job["prior"]
    if c["work"] and c["work"][-1]["grade"]:
        return False
    return job["scope"]==scope(s,c["feed"])


async def run_job(s,key,c,clock):
    from hushcrew.web import app
    job=c["watchJob"]
    boundaries.check(s,c,job)
    from hushcrew.access import model_policy
    require(gateway.owner(gateway.current()) and retryable(s, c) and not job["held"], boundaries.DENIED)
    if (not case_access.allows(c, s["provider"]) or
            (s["provider"] != "guided" and not model_policy.permits(s, "cases"))):
        hold(s, c, "Check case protection and model access before resuming.")
        vault.save(s, key)
        return
    if not planning.within_budget(s, c):
        hold(s, c, "Check the remaining workspace, role and API budgets before resuming.")
        vault.save(s, key)
        return
    if job["attempts"]>=3:
        hold(s, c, "Retry limit reached. Review the case before resuming.")
        vault.save(s,key)
        return
    if job.get("scheduled") and not job["attempts"]:
        planning.owner_checks(s,c)
    job["attempts"]+=1
    job["next"]=clock+60*2**(job["attempts"]-1)
    c["automation"]="Paused"
    vault.save(s,key)
    try:
        async with asyncio.timeout(90):
            await app.case_action(s,key,"teamReview",{"id":c["id"]})
        job["held"]=False
        if job.get("scheduled"):
            c.pop("watchJob",None)
    except Exception:
        # Never print provider output or include it in the health channel.
        app.recover_interrupted(s)
        job["next"]=time.time()+60*2**(job["attempts"]-1)
        if not gateway.owner(gateway.current()) or not retryable(s, c):
            hold(s, c, "Evidence, assignment or authorization changed. Check the case before resuming.")
        elif job["attempts"] >= 3:
            hold(s, c, "Retry limit reached. Review the case before resuming.")
        else:
            log(s, "Review retry scheduled", f"SEC-{c['number']:03}")
    finally:
        app.runtime.live.clear()
    vault.save(s,key)


def ready_jobs(s, clock):
    for case in s["cases"]:
        job = case.get("watchJob")
        if (job and case.get("automation") in ("Assigned", "Paused")
                and not job.get("held") and job["next"] <= clock and retryable(s, case)):
            yield case


async def dispatch(s,key,clock):
    """Commit assignment and queue removal together before reviews consume budget."""
    from hushcrew.web import app
    require(not s.get("recoveryHold"), recovery.HELD)
    require(running(s) and gateway.owner(gateway.current()), boundaries.DENIED)
    boundaries.validate(s)
    queue=config(s).get("queue",[])
    existing={c.get("alertKey") for c in s["cases"]}
    before = len(queue)
    queue[:]=[e for e in queue if e["row"][1] not in existing]
    changed = len(queue) != before
    if queue:
        policy = queue_policy(s)
        for row in queue:
            # Restoring an earlier policy cannot silently release an observed hold.
            if not row.get("pendingConsent") and row.get("queuePolicy") != policy:
                row["pendingConsent"] = True
                row.pop("principal", None)
                changed = True
    for case in s["cases"]:
        job = case.get("watchJob")
        if (job and not job.get("held") and case.get("automation") in ("Assigned", "Paused")
                and case["state"] not in CLOSED and not retryable(s, case)):
            hold(s, case, "Evidence, assignment or authorization changed. Check the case before resuming.")
            changed = True
    if changed:
        vault.save(s, key)
    jobs = list(ready_jobs(s, clock))
    times = [(c.get("received", c["created"]), SLA[c["priority"]]) for c in jobs]
    # The waiting queue is already in deadline order. On ties, retry existing work first.
    entry = next(approved_entries(s, queue), None)
    if entry is not None:
        times.append((entry["received"], SLA[entry["row"][-1]]))
    if not times:
        return False
    order, _ = rank_deadlines(times)
    index = order[0][1]
    if index == len(jobs):
        item = entry
        kind,token,event,title,note,priority=item["row"]
        data=dict(group="Alert review",title=title,notes=note,priority=priority,auto=False,
                  protection=item["protection"],
                  source=alerts.SOURCES.get(kind,"PagerDuty")+" · "+event,owner=s["profile"]["name"])
        await app.route_case(s,key,data,feed=kind,token=token)
        c=s["cases"][0]
        queue.remove(item)
        c.update(received=item["received"],automation="Assigned",watchJob=dict(reviewPolicy=review_policy(s,c),principal=gateway.current(),spaceId=boundaries.workspace(s),sourceCase=c["id"],attempts=0,next=0,scope=item["scope"],
                 agent=c["agent"],version=0,held=False))
    else:
        c = jobs[index]
    await run_job(s,key,c,clock)
    return True


def mark_overdue(s,overdue):
    changed=False
    for c in s["cases"]:
        if c["id"] in overdue and not c.get("escalatedAt"):
            c["escalatedAt"]=now()
            log(s,"Acknowledgment overdue",f"SEC-{c['number']:03} · {c['priority']}")
            changed=True
    return changed


def live_grant(s, generation):
    cfg = config(s)
    return bool(not s.get("recoveryHold") and generation and cfg.get("generation") == generation and gateway.owner(cfg.get("principal")))


async def cycle(key,generation,*,drain=False):
    s = vault.load(key)
    if not live_grant(s, generation):
        return False
    token = gateway.identity.set(config(s).get("principal"))
    try:
        return await run_cycle(key, generation, drain, s)
    finally:
        gateway.identity.reset(token)


async def run_cycle(key, generation, drain, s):
    from hushcrew.web import app
    rows,issues=await asyncio.to_thread(alerts.scan,s)
    limited=failed=False

    def can_collect():
        return live_grant(s, generation) and vault.is_current(s, key)

    if pager_ready(s) and can_collect():
        try:
            async with asyncio.timeout(30):
                more,limited=await fetch_pager(config(s)["pager"], authorized=can_collect)
                rows+=more
        except Exception:
            failed=True
    with mutex("writer"):
        fresh=vault.load(key)
        if not live_grant(fresh, generation):
            return False
        if fresh["rev"]!=s["rev"]:
            raise Busy("Workspace updated during collection.")
        memory.prepare(s)
        interrupted = ("reviewReservation" in s or any(run["status"] == "Running" for run in s["runs"]))
        app.recover_interrupted(s)
        before=len(config(s).get("queue",[]))
        overflow=add_queue(s,rows)
        queue=config(s)["queue"]
        if interrupted or len(queue)!=before:
            vault.save(s,key)
        clock=time.time()
        due=attention(s,clock)
        overdue={r["id"] for r in due if r["overdue"]}
        from hushcrew.agents.intelligence import mark_due
        changed=mark_overdue(s,overdue)
        changed=mark_due(s) or changed
        if changed:
            vault.save(s,key)
        metrics=dict(**queue_metrics(s,clock),invalid=len(issues),pagerError=failed,capacity=limited or overflow,
                     overdue=len(overdue),sourcesReady=enabled(s),held=len(held_cases(s)))
        heartbeat("Reviewing",**metrics)
        worked=await dispatch(s,key,clock)
    # Yield the writer lease between jobs, and abandon the batch if an operator intervenes.
    if drain:
        start=time.monotonic()
        for _ in range(9):
            if not worked or time.monotonic()-start>20:
                break
            if not queue and next(ready_jobs(s, time.time()), None) is None:
                break
            await asyncio.sleep(.1)
            with mutex("writer"):
                fresh=vault.load(key)
                if not live_grant(fresh, generation):
                    return False
                if fresh["rev"]!=s["rev"]:
                    raise Busy("Workspace changed.")
                heartbeat("Reviewing",**metrics)
                worked=await dispatch(s,key,time.time())
    with mutex("writer"):
        fresh=vault.load(key)
        if not live_grant(fresh, generation):
            return False
        # Recompute after assignment, which can take longer than a deadline.
        clock=time.time()
        late={r["id"] for r in attention(fresh,clock) if r["overdue"]}
        changed=mark_overdue(fresh,late)
        metrics.update(**queue_metrics(fresh,clock),held=len(held_cases(fresh)),
                       overdue=len(late),sourcesReady=enabled(fresh))
        if await notifications.deliver(fresh,key) or changed:
            vault.save(fresh,key)
        try:
            recovery.snapshot(key,daily=True)
            metrics["backupError"]=False
        except Exception:
            metrics["backupError"]=True
        channel=notifications.status(fresh)
        metrics.update(deliveryError=bool(channel["attempts"] or channel["uncertain"]),deliveryPending=channel["pending"])
    bad=not metrics["sourcesReady"] or any(metrics[k] for k in ("invalid","pagerError","capacity","overdue","held","suspended","deliveryError","backupError","queueOverdue"))
    heartbeat("Attention" if bad else "Running",**metrics)
    return True


async def serve(key,generation):
    with mutex("worker"):
        delay=0
        while True:
            try:
                if not await cycle(key,generation,drain=True):
                    heartbeat("Stopped")
                    return
                delay=0
            except Busy:
                await asyncio.sleep(3)
                continue
            except Exception:
                delay=min(300,max(30,delay*2))
                heartbeat("Error")
            previous = principal = None
            for _ in range((delay or WINDOW)//3):
                await asyncio.sleep(3)
                db=vault.database()
                try:
                    revision=db.execute("SELECT version FROM vault WHERE id=1").fetchone()[0]
                finally:
                    db.close()
                if previous == revision and gateway.owner(principal):
                    continue
                current = vault.load(key)
                if not live_grant(current, generation):
                    heartbeat("Stopped")
                    return
                previous = current["rev"]
                principal = config(current).get("principal")


def launch(key,generation,mode):
    # One-time private pipe. No passphrase, key in process arguments, or key file.
    flags=(subprocess.DETACHED_PROCESS|subprocess.CREATE_NEW_PROCESS_GROUP) if os.name=="nt" else 0
    python=Path(sys.executable)
    if python.name.lower()=="pythonw.exe":
        python=python.with_name("python.exe")
    child=subprocess.Popen([str(python),"-E","-s","-B",str(ROOT/"watch.py"),mode],
             stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
             start_new_session=os.name!="nt",creationflags=flags,close_fds=True)
    with child.stdin as stream:
        stream.write(key+generation.encode("ascii"))
    return child


def spawn(key,generation):
    import threading
    supervisor=launch(key,generation,"--supervise")
    threading.Thread(target=supervisor.wait,daemon=True).start()


def authorized(key,generation):
    return live_grant(vault.load(key), generation)


def supervise(key,generation):
    # The supervisor never restarts a worker after explicit stop or generation change.
    with mutex("supervisor"):
        failures=0
        while authorized(key,generation):
            started=time.monotonic()
            try:
                child=launch(key,generation,"--pipe")
                rc=child.wait()
            except OSError:
                rc=1
            if rc==0 or not authorized(key,generation):
                return
            if time.monotonic()-started>300:
                failures=0
            failures+=1
            if failures>3:
                heartbeat("Error")
                return
            heartbeat("Starting")
            for _ in range(2**failures):
                time.sleep(1)
                if not authorized(key,generation):
                    return


def startup(s,key,data):
    require(type(data.get("enabled")) is bool and signin.supported(),"Check the Windows desktop installation.")
    if data["enabled"]:
        require(not gateway.enabled() and running(s) and enabled(s), "Start local monitoring first.")
        signin.install(key,config(s)["generation"])
        log(s,"Windows sign-in enabled","Starts after this user signs in")
    else:
        signin.remove()
        log(s,"Windows sign-in disabled","The current worker can continue")


def control(s,key,data):
    cfg=config(s)
    require(type(data.get("enabled")) is bool,"Choose start or stop.")
    if not data["enabled"]:
        cfg.pop("generation",None)
        cfg.pop("principal", None)
        alerts.suspend_work(s)
        vault.save(s,key)
        try:
            signin.remove()
        except Exception:
            raise Problem("Stopped. Check the Windows sign-in setting and remove the Hushcrew startup shortcut.") from None
        log(s,"Background reviews stopped","No new checks will start.")
        return
    require(gateway.owner(gateway.current()) and not s.get("recoveryHold"), boundaries.DENIED)
    require(enabled(s),"Connect an alert source or enable continuous review first.")
    with mutex("supervisor"),mutex("worker"):
        generation=uid()
        cfg["generation"]=generation
        cfg["principal"]=gateway.current()
        log(s,"Background reviews enabled","Runs while the workspace is locked")
        vault.save(s,key)
        try:
            heartbeat("Starting")
            spawn(key,generation)
        except OSError:
            cfg.pop("generation",None)
            cfg.pop("principal", None)
            vault.save(s,key)
            raise Problem("Could not start the background process.") from None


def healthy(result):
    return result.get("status") in ("Running","Reviewing") and result.get("sourcesReady") and not any(
        result.get(k) for k in ("invalid","pagerError","capacity","overdue","held","suspended","deliveryError","backupError","queueOverdue"))


def export_metrics(path,result):
    """A separate probe can export even if the review worker has crashed."""
    require(path.suffix==".prom","Choose a Prometheus textfile ending in .prom.")
    data=dict(healthy=int(bool(healthy(result))),heartbeat_seconds=int(result.get("checked",0)))
    for key in ("queued","invalid","overdue","held","suspended","capacity","pagerError","deliveryError","deliveryPending","backupError","queueOverdue","oldestWait"):
        data[key.lower()]=int(result.get(key,0))
    text="".join(f"hushcrew_{name} {value}\n" for name,value in data.items())
    with tempfile.NamedTemporaryFile(mode="w",dir=path.parent,delete=False) as out:
        out.write(text)
    try:
        os.replace(out.name,path)
    finally:
        Path(out.name).unlink(missing_ok=True)


async def main():
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_mutually_exclusive_group(required=True)
    for option in ("pipe","supervise","signin","run","health","stop","enable"):
        modes.add_argument("--"+option,action="store_true")
    parser.add_argument("--metrics",type=Path,help="Write health counters to a .prom file with --health")
    args=parser.parse_args()
    if args.health:
        result=health()
        if args.metrics:export_metrics(args.metrics,result)
        print(json.dumps(result))
        return 0 if healthy(result) else 1
    if args.signin:
        key,generation=signin.load()
        supervise(key,generation)
        return 0
    if args.pipe or args.supervise:
        data=sys.stdin.buffer.read(53)
        require(len(data)==52,"Invalid startup message.")
        key,generation=data[:32],data[32:].decode("ascii")
        await asyncio.sleep(.5)
        if args.supervise:
            supervise(key,generation)
            return 0
    else:
        directory=os.getenv("CREDENTIALS_DIRECTORY")
        password=(Path(directory)/"workspace").read_text().rstrip("\r\n") if directory else getpass("Workspace passphrase: ")
        key=vault.unlock(password,False)
        del password
        with mutex("writer"):
            state=vault.load(key)
            memory.prepare(state)
            cfg=config(state)
            if args.stop:
                control(state,key,{"enabled":False})
                vault.save(state,key)
                return 0
            if args.enable:
                # A service passphrase cannot renew a signed owner grant from a previous session.
                require(not gateway.enabled() and not state.get("recoveryHold"), boundaries.DENIED)
                require(enabled(state),"Connect a source first.")
                with mutex("supervisor"), mutex("worker"):
                    cfg["generation"]=uid()
                    cfg["principal"]=None
                    log(state,"Background service authorized","Service manager may resume reviews")
                    vault.save(state,key)
                return 0
            if not running(state):
                return 0  # An intentional stop must survive a service restart.
            generation=cfg["generation"]
    await serve(key,generation)
    return 0


def cli():
    try:
        sys.exit(asyncio.run(main()))
    except (OSError,Problem,sqlite3.Error,ValueError):
        sys.exit("Could not run the worker. Check workspace access and running processes.")
