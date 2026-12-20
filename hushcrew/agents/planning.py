"""Shared, evidence-aware plan for the case view, chief and reviewer runs."""
from hushcrew.core.domain import CLOSED, active, pick

def plan(s,c):
    chief=active(s,"chief")
    specialist=pick(s["agents"],c["agent"])
    work=c["work"][-1] if c["work"] else None
    fresh=work and work.get("evidenceVersion",0)==c.get("evidenceVersion",0)
    if not fresh or (work.get("grade") and c["state"]=="Assigned"):
        work=None
    peer=next((p for p in c["opinions"] if work and p["draft"]==work["id"]),None)
    handoff=next((m for m in c["messages"] if work and m.get("handoff")==work["id"]),None)
    decision=c["state"] in CLOSED
    steps=[]
    def step(title,owner,done):
        steps.append(dict(title=title,owner=owner,done=bool(done)))
    step("Assign a reviewer",pick(s["agents"],c["decisions"][-1]["author"])["name"] if c["decisions"] else chief["name"],True)
    step("Prepare a brief",pick(s["agents"],work["author"])["name"] if work else specialist["name"],work)
    can_review=not work or not work.get("grade")
    if peer or (can_review and c.get("automation")):
        step("Check the brief",pick(s["agents"],peer["author"])["name"] if peer else "Second reviewer",peer)
    if handoff or (can_review and c.get("automation")):
        step("Prepare handoff",pick(s["agents"],handoff["author"])["name"] if handoff else chief["name"],handoff)
    step("Review the evidence",c["owner"],work and work.get("grade") and all(p["grade"] for p in c["opinions"]))
    step("Record a decision",c["owner"],decision)
    pending=sorted((t for t in c.get("followups",[]) if not t["done"]),key=lambda t:t["due"])
    next_step=next((x for x in steps if not x["done"]),None)
    if pending and next_step==steps[-1]:
        waiting={t["id"] for t in pending}
        first=next((t for t in pending if t.get("requires") not in waiting),None)
        next_step=dict(title=first["title"],owner=first["owner"],done=False) if first else dict(
            title="Review outstanding to-dos",owner=c["owner"],done=False)
    return dict(steps=steps,next=None if decision else next_step,outstanding=len(pending),
                version=c.get("evidenceVersion",0)+1)


CHECKS={
    "Alert review": "Confirm the alert and time window with the source owner",
    "Incident handoff": "Confirm the incident timeline and the owner of the next update",
    "Access review": "Match the access request to a dated approval and expiry",
    "Report follow-up": "Confirm the report reference, author and outstanding sign-off",
    "Fix verification": "Request the dated release record and independent verification",
    "AI security": "Confirm the approved data use, retention period and human reviewer",
    "Control review": "Match the control attestation to its reporting period and owner",
}


def owner_checks(s,c):
    """Schedule concrete owner checks without a fourth model request."""
    from datetime import datetime,timedelta,timezone
    from hushcrew.agents import runtime
    version=c.get("evidenceVersion",0)
    if c.get("checkedVersion")==version:
        return
    due=datetime.now(timezone.utc).date()+timedelta(days={"Urgent":0,"High":1,"Normal":3,"Low":7}[c["priority"]])
    for title in (CHECKS[c["group"]],"Compare both reviews and record the evidence for your decision"):
        runtime.change_task(s,c,dict(title=f"Evidence {version+1} · {title}",owner=c["owner"],
                                      due=due.isoformat()),"task")
        c["followups"][-1].update(origin="Continuous review",plannedVersion=version)
    c["checkedVersion"]=version


def parse_titles(text):
    import json
    from hushcrew.core.domain import Problem, require
    try:
        titles=json.loads(text)
    except (ValueError,RecursionError):
        raise Problem("The model returned an invalid task list. No tasks were added.")
    require(isinstance(titles,list) and 1<=len(titles)<=3 and
            all(isinstance(t,str) and 0<len(t.strip())<=160 and t.isprintable()
                and "://" not in t and not any(0xD800<=ord(a)<=0xDFFF for a in t)
                for t in titles),"Check the model’s task list. No tasks were added.")
    return titles


async def add_tasks(s,key,c,infer):
    """Use the model for titles only. Scope, due dates and ownership stay server-side."""
    from hushcrew.agents import runtime
    from datetime import datetime, timedelta, timezone
    from hushcrew.core.domain import require
    version=c.get("evidenceVersion",0)
    require(not any(t.get("plannedVersion")==version for t in c["followups"]),
            "This evidence version already has a plan. Add a follow-up or new evidence.")
    source="Guided"
    if s["provider"]=="guided":
        titles=[CHECKS[c["group"]],"Compare the brief and second opinion, then record your decision"
                if c.get("automation") else "Record the review decision and cite the supporting evidence"]
    else:
        head=active(s,"chief")
        titles,source=await runtime.perform(s,key,c,head,"Plan to-dos",infer)
    existing={t["title"].casefold() for t in c["followups"]}
    today=datetime.now(timezone.utc).date()
    due=today+timedelta(days={"Urgent":0,"High":1,"Normal":3,"Low":7}[c["priority"]])
    count=0
    for t in titles:
        title=t.strip()
        if title.casefold() in existing:
            continue
        runtime.change_task(s,c,dict(title=title,due=due.isoformat(),owner=c["owner"]),"task")
        c["followups"][-1].update(origin="Chief suggestion",plannedVersion=version,planRun=source)
        existing.add(title.casefold())
        count+=1
    require(count,"These actions are already in Follow-ups.")
