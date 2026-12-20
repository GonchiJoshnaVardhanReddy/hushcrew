"""Local review checks. No network, credentials, mutable indexes or model calls."""
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from math import sqrt
import re

from hushcrew.core.domain import CLOSED, log, require

# Narrow vocabulary reduces accidental matches from common report language.
GROUPS = (
    "consent authorization permission permissions approval approvals authorised authorized",
    "expiration expiry expires expiring", "retain retention retained",
    "employees employee staff personnel", "manager supervisor approver",
    "signoff signature signed signer", "escalate escalation escalated",
    "deleted deletion delete erase purged purge", "supplier vendor vendors suppliers",
    "mfa 2fa multifactor", "evidence documentation proof",
)
ALIASES = {word: group.split()[0] for group in GROUPS for word in group.split()}
STOP = set("the and for are with from this that have has who all review case report record records "
           "quarterly monthly annual check note notes should must will needs need was were please".split())


def vector(text):
    # Sparse, normalized term vectors with binary term frequency.
    return {ALIASES.get(w, w) for w in re.findall(r"\w{3,}", text.casefold()) if w not in STOP}


def similarity(left, right):
    return len(left & right) / sqrt(len(left)*len(right)) if left and right else 0.0


def conflict(left, right):
    """Conservative screen for two common forms of conflicting policy guidance."""
    def split(text):
        text = re.sub(r"\b(do not|must not|never|cannot|not|prohibited|forbidden|don't)\b",
                      " NEG ", text.casefold())
        durations = set(re.findall(r"\b(\d+)\s*days?\b", text))
        return vector(text.replace("NEG", "")), "NEG" in text, durations
    a, na, da = split(left)
    b, nb, db = split(right)
    return (len(a & b) >= 2 and similarity(a,b) >= .6
            and (na != nb or bool(da and db and da.isdisjoint(db))))


def screen(notes):
    disputed = set()
    for i, item in enumerate(notes):
        for other in notes[:i]:
            if conflict(item["text"], other["text"]):
                disputed.update((item["id"], other["id"]))
    return [n for n in notes if n["id"] not in disputed], sorted(disputed)


def compact(agent, key, entry):
    """One short extract per kind. Replaced when a newer item ages out."""
    digest = agent.setdefault("digests", {}).setdefault(key, {})
    digest.pop(entry["kind"], None)
    digest[entry["kind"]] = " ".join(entry["text"].split())[:180]
    if len(digest) > 5:
        del digest[next(iter(digest))]


def evidence(case):
    # Character-stable chunks. Labels are local to one immutable run, never cross-case.
    text = case["notes"]
    return {f"E{i//360+1}":text[i:i+360] for i in range(0,len(text),360)}


def inspect_output(case, text):
    entries = evidence(case)
    refs = set(re.findall(r"\[(E[0-9]+)\]", text))
    exact = sorted(refs & entries.keys())
    missing = sorted(refs - entries.keys())
    return dict(version=case.get("evidenceVersion",0)+1, source=case["source"],
                digest=sha256(case["notes"].encode()).hexdigest(),
                references={key:entries[key] for key in exact}, invalid=missing,
                status="Unknown reference" if missing else "References present" if exact else "No references")


def related(state, case):
    """Suggest existing cases by shared source and subject. Never merge or copy evidence."""
    tokens = vector(case["title"])
    if not tokens:
        return []
    same = [c for c in state["cases"] if c["id"]!=case["id"] and c["group"]==case["group"]
            and ((case.get("feed") and case.get("feed")==c.get("feed")) or
                 (not case.get("feed") and c["source"].strip().casefold()==case["source"].strip().casefold()))]
    links = []
    for other in same[:500]:
        previous = vector(other["title"])
        if len(previous & tokens)>=2 and similarity(previous,tokens)>=.65:
            links.append(other["id"])
            if len(links)==3:
                break
    return links


def measurements(s):
    runs = s["runs"]
    checks = [r["evidence"] for r in runs if "evidence" in r]
    grades = Counter(item["grade"]["verdict"] for c in s["cases"]
                     for group in ("work","decisions","opinions","messages")
                     for item in c.get(group,[]) if item.get("grade"))
    return dict(completed=sum(r["status"]=="Complete" for r in runs),
                interrupted=sum(r["status"] in ("Failed","Interrupted") for r in runs),
                checked=len(checks), cited=sum(c["status"]=="References present" for c in checks),
                disputed=sum(bool(r.get("conflicts")) for r in runs), grades=dict(grades))


def mark_due(state, today=None):
    """One reminder per still-open task or expired decision. No automatic decisions."""
    today = today or datetime.now(timezone.utc).date().isoformat()
    count = 0
    for c in state["cases"]:
        if c["state"]=="Risk accepted" and c.get("signoffs"):
            sign = c["signoffs"][-1]
            if sign["detail"] <= today and not sign.get("reminded"):
                sign["reminded"] = today
                log(state,"Risk acceptance expired",f"SEC-{c['number']:03}")
                count += 1
        if c["state"] in CLOSED:
            continue
        for task in c.get("followups",[]):
            if not task["done"] and task["due"] < today and not task.get("reminded"):
                task["reminded"] = today
                log(state,"Overdue follow-up",f"SEC-{c['number']:03} · {task['id']}")
                count += 1
    return count


def configure_budget(s, data):
    if "allocation" not in data:
        return
    spec = data["allocation"]
    require(isinstance(spec,dict) and type(spec.get("enabled")) is bool and
            type(spec.get("cents")) is int and 0 <= spec["cents"] <= 100_000_000 and
            type(spec.get("perCall")) is int and 1 <= spec["perCall"] <= 1_000_000,
            "Use whole USD cents and a positive per-call allowance.")
    s["allocation"] = {k:spec[k] for k in ("enabled","cents","perCall")}


def allocate(s, usage):
    spec = s.get("allocation",{})
    if s["provider"]=="api" and spec.get("enabled"):
        total = usage.get("allocatedCents",0)+spec["perCall"]
        require(total <= spec["cents"],"Monthly API allowance reached. Check Settings.")
        usage["allocatedCents"] = total
