"""Opt-in outbound Slack summaries. Content is built from typed local metadata only."""
import asyncio
import re
import time
import httpx
from hushcrew.access import case_access
from hushcrew.access import gateway
from hushcrew.core.domain import CLOSED, field, require, log, now, uid

URL=re.compile(r"https://hooks\.slack\.com/services/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+")
MAX_ATTEMPTS=4


def settings(s):
    return s["private"].get("notifications",{})


def configure(s,data):
    require(type(data.get("enabled")) is bool,"Choose enable or disable.")
    if data["enabled"]:
        require(not settings(s).get("uncertain"), "Resolve the pending Slack delivery first.")
        value=field(data,"url",512)
        require(URL.fullmatch(value),"Enter a Slack incoming webhook URL.")
        s["private"]["notifications"]=dict(principal=gateway.current(),url=value,connectionId=uid(),attempts=0,next=0,
                                               after=len(s["cases"]),sent=0)
        log(s,"Slack notifications enabled","Future urgent, overdue and held reviews only")
    else:
        s["private"].pop("notifications",None)
        log(s,"Slack notifications disabled","No more delivery attempts")


def pending(s):
    cfg=settings(s)
    if not cfg:
        return []
    rows=[]
    for c in reversed(s["cases"]):
        if not case_access.standard(c) or c["number"]<=cfg["after"] or c.get("feed") in (None,"sample") or c["state"] in CLOSED:
            continue
        events=[]
        if not c.get("acknowledged"):
            if c.get("escalatedAt"):events.append("overdue")
            elif c["priority"]=="Urgent":events.append("urgent")
        if c.get("watchJob",{}).get("held") and c.get("automation")=="Paused":
            events.append("held")
        for event in events:
            if event not in c.get("notified",{}):
                rows.append((c,event))
    return rows


def status(s):
    cfg=settings(s)
    return dict(enabled=bool(cfg),pending=len(pending(s)),sent=cfg.get("sent",0),
                attempts=cfg.get("attempts",0),blocked=cfg.get("attempts",0)>=MAX_ATTEMPTS,
                uncertain=cfg.get("uncertain"))


def finish(s, delivered):
    cfg = settings(s)
    batch = cfg.pop("uncertain")
    if delivered:
        cases = {case["id"]:case for case in s["cases"]}
        for cid, event in batch["events"]:
            cases[cid].setdefault("notified", {})[event] = now()
        cfg["sent"] += len(batch["events"])
    cfg.update(attempts=0,next=time.time()+1)


def reconcile(s, data):
    cfg = settings(s)
    batch = cfg.get("uncertain")
    require(set(data) == {"id","decision","rev"} and batch and data.get("id") == batch["id"] and batch["connection"] == cfg["connectionId"]
            and data.get("decision") in ("delivered", "retry"), "Check the current delivery before deciding.")
    finish(s, data["decision"] == "delivered")
    log(s, "Slack reconciled · "+data["decision"], batch["id"])


async def deliver(s, key, transport=None):
    from hushcrew.core import vault
    cfg=settings(s)
    rows=pending(s)[:20]
    if not gateway.owner(cfg.get("principal")) or not rows or cfg.get("uncertain") or cfg["attempts"]>=MAX_ATTEMPTS or cfg["next"]>time.time():
        return False
    require(URL.fullmatch(cfg["url"]), "Invalid channel.")
    labels={"urgent":"Urgent alert","overdue":"Acknowledgment overdue","held":"Review needs attention"}
    body="Hushcrew · Open the local inbox\n"+"\n".join(
        f"SEC-{int(c['number']):03} · {labels[event]}" for c,event in rows)
    batch = dict(id=uid(), connection=cfg.setdefault("connectionId",uid()), at=now(),
                 events=[[c["id"],event] for c,event in rows])
    cfg["uncertain"] = batch
    # Persist before any network I/O. A crash anywhere after this point requires reconciliation.
    vault.save(s, key)
    delay = min(900,30*2**cfg["attempts"])
    try:
        async with asyncio.timeout(6),httpx.AsyncClient(timeout=5,follow_redirects=False,
                trust_env=False,transport=transport) as client:
            require(gateway.owner(gateway.current()) and gateway.owner(cfg.get("principal")), "Access ended.")
            response=await client.post(cfg["url"],json={"text":body})
        if response.status_code==200 and response.text.strip()=="ok":
            finish(s, True)
            log(s, "Slack summary delivered", batch["id"])
        elif response.status_code == 429:
            raw = response.headers.get("Retry-After","60")
            delay=max(delay,min(86400,int(raw) if re.fullmatch(r"[0-9]{1,8}",raw) else 60))
            cfg.pop("uncertain")
            cfg["attempts"]+=1
            cfg["next"]=time.time()+delay
            log(s,"Slack delivery paused" if cfg["attempts"]>=MAX_ATTEMPTS else "Slack retry scheduled",batch["id"])
    except (httpx.HTTPError, TimeoutError):
        pass
    if cfg.get("uncertain"):
        log(s, "Check Slack delivery", batch["id"])
    return True
