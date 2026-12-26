"""Shared, evidence-aware plan for the case view, chief and reviewer runs."""
from collections import Counter
from contextlib import contextmanager
from hushcrew.core.domain import CLOSED, active, choose, log, month, now, pick, require, uid
from hushcrew.agents import verification

def plan(s,c, *, for_model=False):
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
    team = verification.team_case(c)
    if peer or team:
        step("Assess the evidence independently",pick(s["agents"],peer["author"])["name"] if peer else "Second reviewer",peer)
    if handoff or team:
        step("Compare both reviews",pick(s["agents"],handoff["author"])["name"] if handoff else chief["name"],handoff)
    required = (work, peer, handoff) if team else (work, peer) if peer else (work,)
    step("Review the evidence", c["owner"], all(
        row and (row.get("grade") or {}).get("verdict") == "correct" for row in required))
    step("Record a decision",c["owner"],decision)
    pending=sorted((t for t in c.get("followups",[]) if not t["done"]),key=lambda t:t["due"])
    next_step=next((x for x in steps if not x["done"]),None)
    if pending and next_step==steps[-1]:
        waiting={t["id"] for t in pending}
        first=next((t for t in pending if t.get("requires") not in waiting),None)
        next_step=dict(title="Review outstanding to-dos" if for_model else first["title"],
                       owner=first["owner"],done=False) if first else dict(
            title="Review outstanding to-dos",owner=c["owner"],done=False)
    return dict(steps=steps,next=None if decision else next_step,outstanding=len(pending),
                version=c.get("evidenceVersion",0)+1)


def peer_role(state, case, author):
    preferred = "analyst" if case.get("feed") and case["priority"] == "Urgent" else None
    return choose(state, case["group"], exclude=author["role"], preferred=preferred)


def remaining_roles(state, case, *, resume=False):
    """Plan exactly the steps a retry would run. Already saved work costs no new call."""
    draft, peer, handoff = verification.stages(case)
    if not draft or draft["grade"] and not resume:
        author = pick(state["agents"], case["agent"])
        return [author["role"], peer_role(state, case, author)[0], "chief"]
    if not peer:
        author = pick(state["agents"], draft["author"])
        return [peer_role(state, case, author)[0], "chief"]
    return [] if handoff else ["chief"]


def within_budget(state, case, *, roles=None):
    if roles is None:
        roles = remaining_roles(state, case)
    if None in roles:
        return False
    if state["provider"] == "guided":
        return True
    usage = month(state)
    allowance = state.get("allocation", {})
    job = case.get("watchJob", {})
    # A held job can only be resumed by a separate owner action.
    spent = 0 if job.get("held") else job.get("reservedCalls", 0)
    if spent + len(roles) > allowance.get("jobLimit", 9):
        return False
    if state["provider"] == "api" and allowance.get("enabled"):
        if usage.get("allocatedCents", 0) + len(roles) * allowance["perCall"] > allowance["cents"]:
            return False
    return (usage["runs"] + len(roles) <= state["limit"]
            and all(usage["roles"].get(role, 0) + count <= state["caps"][role]
                    for role, count in Counter(roles).items()))


@contextmanager
def reserve_review(state, case, *, resume):
    """Hold the complete remaining plan under the existing exclusive writer lease."""
    roles = remaining_roles(state, case, resume=resume)
    require(None not in roles, "Check independent reviewer availability and remaining role limits.")
    if state["provider"] == "guided":
        yield
        return
    require(not state.get("reviewReservation") and within_budget(state, case, roles=roles),
            "The remaining team review exceeds a job, role or workspace limit. Check Settings.")
    allowance = state.get("allocation", {})
    rate = allowance["perCall"] if state["provider"] == "api" and allowance.get("enabled") else 0
    job = dict(id=uid(), case=case["id"], period=now()[:7], provider=state["provider"],
               maximum=len(roles), maximumCents=rate*len(roles), remaining=roles)
    state["reviewReservation"] = job
    log(state, "Team review reserved", f"{job['id']} · {job['maximum']} requests · {job['maximumCents']} cents")
    try:
        yield
    finally:
        # Only requests never handed to the provider become available again.
        state.pop("reviewReservation", None)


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
