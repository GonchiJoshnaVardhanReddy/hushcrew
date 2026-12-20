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


if __name__ == "__main__":
    print(json.dumps({"0.2":measure(old),"c66a0ea":measure(previous),"current":measure(recall)},indent=2))
