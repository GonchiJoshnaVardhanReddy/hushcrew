"""Deterministic retrieval checks, not an LLM accuracy estimate. Run with Python 3.12."""
import json
from hushcrew.agents.memory import keywords, recall, ensure_agent, now, RECALL
from hushcrew.core.domain import GROUPS


def previous(agent, case, question=""):
    """Scope first, then prioritize pinned notes, explicit matches and recent approvals."""
    ensure_agent(agent)
    terms = keywords(" ".join([case["title"], case["group"], case["notes"], question]))
    ranked = []
    for index, note in enumerate(agent["lessons"]):
        if note.get("expires") and note["expires"]<=now()[:10]:
            continue
        if note["scope"] not in ("All workflows", case["group"]):
            continue
        overlap = len(terms & keywords(note["text"]))
        specific = note["scope"] == case["group"]
        if not specific and not note["pinned"] and not overlap:
            continue
        ranked.append((note["pinned"], overlap, specific, index, note))
    return [entry[-1] for entry in sorted(ranked, reverse=True)[:RECALL]]


def old(agent, case):
    """0.2 selector, with the unused optional question omitted."""
    terms = keywords(" ".join([case["title"], case["group"], case["notes"]]))
    ranked=[]
    for index,note in enumerate(agent["lessons"]):
        if note["scope"] not in ("All workflows",case["group"]):
            continue
        overlap=len(terms & keywords(note["text"]))
        ranked.append((note["pinned"],overlap,index,note))
    return [row[-1] for row in sorted(ranked, reverse=True)[:4]]


def examples():
    def note(text,scope="All workflows",pinned=False,expires=""):
        return dict(text=text,scope=scope,pinned=pinned,expires=expires)
    for i,group in enumerate(GROUPS):
        other=list(GROUPS)[(i+1)%len(GROUPS)]
        c=dict(group=group,title="Quarterly register",notes="Pending consent")
        unrelated=note("Inventory rotation")
        wrong=note("Pending consent",other,True)
        expired=note("Pending consent",pinned=True,expires="2001-03-10")
        exact=note("Check consent")
        scoped=note("Owner signature",group)
        synonym=note("Check authorization")
        pinned=note("Record signer",pinned=True)
        for label,notes,relevant in [
            ("unrelated",[unrelated,wrong],[]),
            ("expired",[expired,wrong],[]),
            ("one match",[unrelated,exact,wrong],[exact]),
            ("scope",[scoped,unrelated,wrong],[scoped]),
            ("pinned",[pinned,wrong],[pinned]),
            ("paraphrase",[synonym,wrong],[synonym]),
            ("mixed",[unrelated,exact,wrong,expired,scoped,pinned],[exact,scoped,pinned]),
            ("generic overlap",[note("Quarterly inventory")],[]),
        ]:
            yield label,dict(role=GROUPS[group][0],lessons=notes),c,relevant


def measure(fn):
    counts=dict(cases=0,targets=0,hits=0,returned=0,exact_sets=0,
                no_target=0,abstained_correctly=0,expired=0,wrong_scope=0)
    for _,agent,c,target in examples():
        got=fn(agent,c)
        counts["cases"]+=1
        counts["targets"]+=len(target)
        counts["returned"]+=len(got)
        counts["hits"]+=sum(n in target for n in got)
        counts["exact_sets"]+=int(len(got)==len(target) and all(n in target for n in got))
        counts["no_target"]+=int(not target)
        counts["abstained_correctly"]+=int(not target and not got)
        counts["expired"]+=sum(bool(n["expires"]) for n in got)
        counts["wrong_scope"]+=sum(n["scope"] not in ("All workflows",c["group"]) for n in got)
    return counts


def lifecycle():
    """Exercise real candidate filters with a fixed UTC day and synthetic note content."""
    from unittest.mock import patch
    from hushcrew.agents import intelligence, memory
    from hushcrew.core import domain

    totals = dict(checks=0, exact=0, abstentions=0, failures=[])
    for group in GROUPS:
        state = domain.initial()
        agent = state["agents"][0]
        scope = agent["spaceId"]
        case = dict(id="current", spaceId=scope, group=group, title="Roster", notes="Receipt authorization",
                    protection="Standard")
        origin = dict(case, id="previous", evidenceVersion=3)
        state["cases"] = [case, origin]
        note = dict(id="confirmed", text="Receipt approval", scope="All workflows", source="SEC-001",
                    spaceId=scope, sourceCase=origin["id"], sourceVersion=3, pinned=False)
        unrelated = [dict(id=str(i), text=f"Warehouse item_{i}", scope="All workflows", spaceId=scope,
                          source="Owner note", pinned=False) for i in range(10)]

        def check(label, rows, expected):
            agent["lessons"] = unrelated + rows
            for mode, scores in [("terms", None), ("simulated scores", {n["id"]: 1.0 for n in rows})]:
                picked = memory.recall(agent, case, scores=scores, state=state)
                screened, _ = intelligence.screen(picked)
                actual = [n["id"] for n in screened]
                totals["checks"] += 1
                totals["exact"] += int(expected == actual)
                totals["abstentions"] += int(not expected and not actual)
                if expected != actual:
                    totals["failures"].append([group, label, mode])

        with patch.object(memory, "now", return_value="2032-03-01T00:00:00+00:00"):
            check("direct", [note], ["confirmed"])
            check("missing", [], [])
            check("valid tomorrow", [dict(note, expires="2032-03-02")], ["confirmed"])
            check("expires today", [dict(note, pinned=True, expires="2032-03-01")], [])
            check("stale revision", [dict(note, sourceVersion=2)], [])
            check("correction", [dict(note, id="corrected", replaces="confirmed")], ["corrected"])
            check("restored", [dict(note, needsReview=True)], [])
            check("conflict", [dict(note, text="Retain receipt approval for 30 days"),
                               dict(note, text="Retain receipt approval for 60 days", id="other")], [])
            origin["sharing"] = "Owner"
            check("permission withdrawn", [note], [])
            origin["sharing"] = "Delegatable"
            origin["spaceId"] = "another-workspace"
            check("other workspace", [note], [])
    return totals


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail on an unexpected current retrieval set")
    args = parser.parse_args()
    current = measure(recall)
    checks = lifecycle()
    print(json.dumps({"0.2":measure(old), "c66a0ea":measure(previous), "current":current,
                      "lifecycle":checks}, indent=2))
    if args.check and (current["cases"] != current["exact_sets"] or checks["failures"]):
        raise SystemExit("Memory evaluation failed")
