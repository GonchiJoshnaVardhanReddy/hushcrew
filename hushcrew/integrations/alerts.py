"""Opt-in local alert inbox. No listener, remote actions, or commands from records."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
import stat

from hushcrew.access import gateway
from hushcrew.core.domain import Problem, field, log, now, require, uid
from hushcrew.core.workspace import workspace_dir

SOURCES = {"app": "Custom app", "grafana": "Grafana", "alertmanager": "Alertmanager"}
SAMPLES = {
    "app": {"id": "billing-42", "title": "Audit export delayed", "priority": "High",
            "summary": "The billing audit export is late. The owner has not confirmed the reporting window."},
    **{key: {"alerts": [{"status": "firing", "labels": {"alertname": "Audit export delayed", "severity":"warning"},
                        "annotations": {"summary": "No delivery receipt for the latest audit export."},
                        "startsAt": "2026-12-01T09:00:00Z", "fingerprint": "example-42"}]}
       for key in ("grafana", "alertmanager")}
}
MAX_BYTES = 65536


def folder(kind):
    return workspace_dir().absolute() / "alerts" / kind


def binding(s):
    # Consent is scoped to the provider and model choices in force at connection time.
    return [s["provider"], s.get("model",""), sorted(
        [[a["id"], a["models"][s["provider"]]] for a in s["agents"]
         if a["active"] and a.get("models",{}).get(s["provider"])])]


def connected(s, kind, connection):
    grants = s["private"].get("watch", {}).get("feedPrincipals", {})
    return (not s.get("recoveryHold") and s.get("feeds", {}).get(kind) == connection
            and gateway.owner(grants.get(kind)))


def describe(s):
    connection = binding(s)
    result = []
    for kind, name in SOURCES.items():
        enabled = connected(s, kind, connection)
        result.append(dict(id=kind, name=name, path=str(folder(kind)), sample=SAMPLES[kind],
                           enabled=enabled, paused=kind in s.get("feeds", {}) and not enabled,
                           count=sum(c.get("feed") == kind for c in s["cases"])))
    return result


def validate_folder(path):
    for p in (path.parent, path):
        require(p.is_dir() and not p.is_symlink() and not getattr(p,"is_junction",lambda:False)(),
                "Use the original local alerts folder.")


def suspend_work(s, kind=None):
    """A reconnect cannot revive the source's old grants."""
    from hushcrew.operations import watch
    for item in s["private"].get("watch", {}).get("queue", []):
        if kind is None or item["row"][0] == kind:
            item["pendingConsent"] = True
            item.pop("principal", None)
    for case in s["cases"]:
        job = case.get("watchJob")
        if (case.get("feed") and (kind is None or case["feed"] == kind)
                and job and not job.get("held") and case.get("automation") in ("Assigned", "Paused")):
            watch.hold(s, case, "Source authorization ended. Review the case before resuming.")


def pause(s):
    suspend_work(s)
    if s.get("studio",{}).pop("continuous",None):
        s["studio"]["auto"]=False
    watch = s["private"].get("watch", {})
    watch.pop("feedPrincipals", None)
    pager=watch.get("pager")
    if pager: pager["binding"]=None
    for k in s.get("feeds",{}):
        s["feeds"][k]=None


def connect(s,data):
    k=field(data,"feed")
    require(k in SOURCES and type(data.get("enabled")) is bool, "Choose an alert source.")
    feeds=s.setdefault("feeds",{})
    grants = s["private"].setdefault("watch", {}).setdefault("feedPrincipals", {})
    if data["enabled"]:
        require(not s.get("recoveryHold") and gateway.owner(gateway.current()), "Check source authorization.")
        path=folder(k)
        try:
            path.parent.mkdir(mode=0o700,exist_ok=True)
            require(not path.parent.is_symlink() and not getattr(path.parent,"is_junction",lambda:False)(),
                    "Use a local alerts folder.")
            path.mkdir(mode=0o700,exist_ok=True)
            validate_folder(path)
        except OSError:
            raise Problem("Could not create the local alerts folder. Check folder permissions.")
        feeds[k]=binding(s)
        grants[k] = gateway.current()
    else:
        suspend_work(s, k)
        grants.pop(k, None)
        feeds.pop(k,None)
    log(s,"Alert source connected" if data["enabled"] else "Alert source disconnected",SOURCES[k])


def records(kind, data):
    require(isinstance(data,dict),"Expected a JSON object.")
    if kind=="app":
        priority=field(data,"priority",10,True).title() or "Normal"
        require(priority in ("Low","Normal","High","Urgent"),"Unknown priority.")
        return [(field(data,"id",100),field(data,"title",130),field(data,"summary",3000),priority)]
    items=data.get("alerts")
    require(isinstance(items,list) and 1<=len(items)<=50,"Expected 1–50 alert records.")
    out=[]
    for a in items:
        require(isinstance(a,dict) and a.get("status") in ("firing","resolved"),"Check alert status.")
        if a["status"]=="resolved":
            continue  # Never trust a source to sign off a case.
        labels,annotations=a.get("labels"),a.get("annotations")
        require(isinstance(labels,dict) and isinstance(annotations,dict),"Missing labels or annotations.")
        start=field(a,"startsAt",48)
        event=field(a,"fingerprint",80)+" / "+start
        title=field(labels,"alertname",130)
        note=field(annotations,"summary",3000,True) or field(annotations,"description",3000)
        priority={"critical":"Urgent","high":"High","warning":"High","info":"Low"}.get(
            field(labels,"severity",32,True).lower(),"Normal")
        out.append((event,title,start+" · "+note,priority))
    return out


def read_record(file):
    info=file.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_size<=MAX_BYTES and info.st_nlink==1,"Use a small regular file.")
    fd=os.open(file,os.O_RDONLY | getattr(os,"O_NOFOLLOW",0) | getattr(os,"O_NONBLOCK",0))
    with os.fdopen(fd,"rb") as stream:
        current=os.fstat(fd)
        require(os.path.samestat(info,current) and stat.S_ISREG(current.st_mode),"File changed.")
        raw=stream.read(MAX_BYTES+1)
        require(len(raw)<=MAX_BYTES,"Record too large.")
        return json.loads(raw.decode("utf-8-sig"),parse_constant=lambda _: None)


def scan(s):
    known={c.get("alertKey") for c in s["cases"]}
    issues=[]
    queue=[]
    for feed in describe(s):
        if not feed["enabled"]:
            continue
        k=feed["id"]
        path=folder(k)
        try:
            validate_folder(path)
            for file in sorted(path.glob("*.json")):
                try:
                    rows=records(k,read_record(file))
                    for event,title,note,priority in rows:
                        (event+title+note).encode("utf-8")
                        token=sha256((k+"\0"+event).encode()).hexdigest()
                        if token not in known:
                            queue.append((k,token,event,title,note,priority))
                            known.add(token)
                except (OSError,ValueError,OverflowError,RecursionError):
                    issues.append(feed["name"]+" · "+file.name.encode("utf-8","replace").decode()[:90])
        except (OSError,Problem):
            issues.append(feed["name"]+" · folder unavailable")
    queue.sort(key=lambda rec: ("Urgent","High","Normal","Low").index(rec[-1]))
    return queue,issues


def tasks(case):
    today=datetime.now(timezone.utc).date()
    days={"Urgent":0,"High":1,"Normal":3,"Low":7}[case["priority"]]
    for title in ("Confirm the alert and time window with the source owner",
                  "Compare the brief and second opinion, then record your decision"):
        case["followups"].append(dict(id=uid(),sourceCase=case["id"],owner=case["owner"],title=title,created=now(),
            due=(today+timedelta(days=days)).isoformat(),done=None,origin="Alert plan"))


async def process(s,key,route_case,test=False):
    if test:
        queue=[("sample",uid(),*records("app",SAMPLES["app"])[0])]
        issues=[]
    else:
        queue,issues=scan(s)
        # A foreground poll must not bypass the authorization of an existing job.
        pending = {q["row"][1] for q in s["private"].get("watch", {}).get("queue", [])}
        queue = [row for row in queue if row[1] not in pending]
    report={"errors":issues[:5],"invalid":len(issues),"waiting":max(0,len(queue)-1),"checked":now()}
    if not queue:
        return {"report":report,"unchanged":True}
    kind,token,event,title,note,priority=queue[0]
    info={"group":"Alert review","title":("[Test] " if test else "")+title,
          "source":SOURCES.get(kind,"Sample")+" · "+event,"notes":note,"priority":priority,
          "owner":s["profile"]["name"],"auto":True}
    result=await route_case(s,key,info,feed=kind,token=token)
    return {**result,"report":report}
