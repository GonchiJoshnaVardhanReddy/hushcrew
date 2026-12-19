"""Opt-in outbound Slack summaries. Content is built from typed local metadata only."""
import asyncio
import re
import time
import httpx
from domain import CLOSED, field, require, log, now, uid

URL=re.compile(r"https://hooks\.slack\.com/services/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+")
MAX_ATTEMPTS=4


def settings(s):
    return s["private"].get("notifications",{})


def configure(s,data):
    require(type(data.get("enabled")) is bool,"Choose enable or disable.")
    if data["enabled"]:
        value=field(data,"url",512)
        require(URL.fullmatch(value),"Enter a Slack incoming webhook URL.")
        s["private"]["notifications"]=dict(url=value,connectionId=uid(),attempts=0,next=0,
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
        if c["number"]<=cfg["after"] or c.get("feed") in (None,"sample") or c["state"] in CLOSED:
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
                attempts=cfg.get("attempts",0),blocked=cfg.get("attempts",0)>=MAX_ATTEMPTS)


async def deliver(s,transport=None):
    cfg=settings(s)
    rows=pending(s)[:20]
    if not rows or cfg["attempts"]>=MAX_ATTEMPTS or cfg["next"]>time.time():
        return False
    labels={"urgent":"Urgent alert","overdue":"Acknowledgment overdue","held":"Review needs attention"}
    body="Hushcrew · Open the local inbox\n"+"\n".join(
        f"SEC-{int(c['number']):03} · {labels[event]}" for c,event in rows)
    delay=min(900,30*2**cfg["attempts"])
    try:
        async with asyncio.timeout(6),httpx.AsyncClient(timeout=5,follow_redirects=False,
                trust_env=False,transport=transport) as client:
            require(URL.fullmatch(cfg["url"]),"Invalid channel.")
            response=await client.post(cfg["url"],json={"text":body})
            if response.status_code==429:
                delay=max(delay,min(86400,int(response.headers.get("Retry-After","60"))))
            if response.status_code!=200 or response.text.strip()!="ok":
                raise ValueError()
    except Exception:
        cfg["attempts"]+=1
        cfg["next"]=time.time()+delay
        log(s,"Slack delivery paused" if cfg["attempts"]>=MAX_ATTEMPTS else "Slack retry scheduled",
            "Review the connection in Integrations.")
    else:
        for c,event in rows:
            c.setdefault("notified",{})[event]=now()
        cfg.update(attempts=0,next=time.time()+1,sent=cfg["sent"]+len(rows))
        log(s,"Slack summary delivered",f"{len(rows)} status updates")
    return True
