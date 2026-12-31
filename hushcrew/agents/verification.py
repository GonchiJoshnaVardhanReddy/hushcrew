"""Server-owned review checkpoints and human evidence checks for defensive cases."""
from hashlib import sha256
import json
import re

from hushcrew.agents import intelligence
from hushcrew.core.domain import GROUPS, Problem, pick, require


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def source_key(case):
    """Bind a record to one case, workspace and exact version of the supplied evidence."""
    return digest([case.get(k) for k in ("spaceId", "id", "title", "source", "group", "priority",
                                         "notes", "owner", "attachment")] + [case.get("evidenceVersion", 0)])


def source_context(case):
    """No other agent's output, personalization, history or guidance enters the peer request."""
    record = {k: case[k] for k in ("title", "source", "priority", "notes", "owner", "group")}
    record["evidence"] = intelligence.evidence(case)
    step = dict(title="Assess the supplied evidence independently", owner="Second reviewer", done=False)
    return dict(case=record, reviewPlan=dict(version=case.get("evidenceVersion", 0)+1, steps=[step]))


def seal(case, record):
    # Human grading is appended later. Only the original assessment is frozen.
    return digest([source_key(case)] + [record.get(k) for k in
                  ("id", "run", "author", "text", "at", "method", "evidenceVersion",
                   "draft", "handoff", "peer", "sourceOnly")])


def checkpoint(case, record):
    record["evidenceVersion"] = case.get("evidenceVersion", 0)
    record["checkpoint"] = seal(case, record)
    return record


def current(case, item):
    return bool(item and item.get("evidenceVersion") == case.get("evidenceVersion", 0)
                and item.get("checkpoint") == seal(case, item))


def stages(case):
    draft = case["work"][-1] if case["work"] else None
    if not draft:
        return None, None, None
    peer = next((o for o in case["opinions"] if o["draft"] == draft["id"]), None)
    handoff = next((m for m in case["messages"] if m.get("handoff") == draft["id"]), None)
    return draft, peer, handoff


def require_peer(state, case, role):
    draft, peer, _ = stages(case)
    from hushcrew.agents import lineage
    require(current(case, draft), "Prepare a new brief against the current evidence first.")
    require(lineage.View(state).reusable(case, draft["run"], draft["author"]), lineage.STALE)
    author = pick(state["agents"], draft["author"])
    require(role in GROUPS[case["group"]] and role != author["role"] and not peer,
            "A different qualified role must make the first independent assessment.")


def pair_ready(state, case, draft, peer):
    return (current(case, draft) and current(case, peer) and peer.get("sourceOnly") is True
            and peer["draft"] == draft["id"] and
            pick(state["agents"], draft["author"])["role"] != pick(state["agents"], peer["author"])["role"])


def comparison(state, case):
    draft, peer, handoff = stages(case)
    require(not handoff and pair_ready(state, case, draft, peer),
            "The chief needs two unchanged reviews of this evidence. Start a fresh review.")
    from hushcrew.agents import lineage
    lineage.View(state).parents(case, "Chief handoff", ())
    return dict(specialistBrief=draft["text"], secondOpinion=peer["text"])


def team_case(case):
    return bool(case.get("teamRequired") or case.get("automation") or
                any(m.get("handoff") for m in case.get("messages", ())))


def findings(record, passages):
    """Match source labels only. An owner decides whether the passage actually supports the line."""
    lines = [line.strip() for line in record["text"].splitlines() if line.strip()]
    if not 1 <= len(lines) <= 8:
        return []
    items = []
    for i, line in enumerate(lines):
        refs = sorted(set(re.findall(r"\[(E[0-9]+)\]", line)))
        if not refs or len(refs) > 4 or any(ref not in passages for ref in refs):
            return []
        if not re.sub(r"\[E[0-9]+\]", "", line).strip():
            return []
        items.append(dict(id=f"{record['id']}.{i}", text=line, refs=refs))
    return items


def status(state, case, runs, view=None):
    """Build an owner-only checklist. Never pass this projection back to the peer."""
    draft, peer, handoff = stages(case)
    from hushcrew.agents import lineage
    view = view or lineage.View(state)
    blockers, checks = [], []
    passages = intelligence.evidence(case)
    if case.get("automation") == "Paused" and case.get("watchJob", {}).get("held"):
        blockers.append("Review the hold and resume the team review before verifying this case.")
    if not current(case, draft):
        blockers.append("Prepare a fresh brief for this evidence.")
    elif not pair_ready(state, case, draft, peer):
        blockers.append("Complete the independent assessment for this brief.")
    elif (not current(case, handoff) or handoff.get("peer") != peer["id"]
          or pick(state["agents"], handoff["author"])["role"] != "chief"):
        blockers.append("Complete the chief’s comparison of both reviews.")
    elif case["state"] == "Assigned" and (draft.get("grade") or {}).get("verdict") == "correct":
        blockers.append("Prepare a fresh review after reopening or changing the assignment.")
    for label, item, kind in (("Brief", draft, "Brief"), ("Independent review", peer, "Second opinion"),
                              ("Chief handoff", handoff, "Chief handoff")):
        if not current(case, item):
            continue
        run = runs.get(item["run"])
        if (not run or run["case"] != case["id"] or run["agent"] != item["author"]
                or run["kind"] != kind or run["status"] != "Complete"
                or run.get("sourceKey") != source_key(case)):
            blockers.append(f"{label} is missing a valid run. Prepare a fresh review.")
            continue
        if not view.reusable(case, item["run"], item["author"]):
            if lineage.STALE not in blockers:
                blockers.append(lineage.STALE)
            continue
        if not item["grade"]:
            blockers.append(f"{label} needs your grade.")
        elif item["grade"]["verdict"] != "correct":
            blockers.append(f"Address the issue in the {label.lower()} and rerun the review.")
        if run["provider"] != "guided":
            rows = findings(item, passages)
            if not rows:
                blockers.append(f"{label} needs a new review with a passage citation on every line.")
            checks.extend(dict(row, stage=label) for row in rows)
    if any(not t["done"] for t in case.get("followups", ())):
        blockers.append("Finish the outstanding follow-ups.")
    return dict(blockers=blockers, checks=checks, staleMemory=lineage.STALE in blockers,
                passages={ref: passages[ref] for row in checks for ref in row["refs"]})


def owner_checks(state):
    from hushcrew.agents import lineage
    view = lineage.View(state)
    return {case["id"]: status(state, case, view.runs, view) for case in state["cases"] if team_case(case)}


def confirmation(state, case, data):
    report = status(state, case, {r["id"]: r for r in state["runs"]})
    if report["blockers"]:
        raise Problem(report["blockers"][0])
    expected = [row["id"] for row in report["checks"]]
    require(data.get("checkedClaims", []) == expected,
            "Check each finding against the supplied passages before verifying this case.")
    return dict(reviewRecords=[r["id"] for r in stages(case)], checkedClaims=expected)
