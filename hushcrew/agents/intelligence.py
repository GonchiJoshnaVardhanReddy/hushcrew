"""Local review checks. No network, credentials, mutable indexes or model calls."""
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from itertools import islice
from math import sqrt
import re

from hushcrew.access import case_access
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


# Python owns the vocabulary. Pass a read-only copy once, never case data.
try:
    from hushcrew_recall import Lexicon
except ImportError:
    _lexicon = None
else:
    _lexicon = Lexicon({**ALIASES, **dict.fromkeys(STOP, "")})


def vector(text):
    # Sparse, normalized term vectors with binary term frequency.
    return {ALIASES.get(w, w) for w in re.findall(r"\w{3,}", text.casefold()) if w not in STOP}


def similarity(left, right):
    return len(left & right) / sqrt(len(left)*len(right)) if left and right else 0.0


def lexical_scores(query, texts):
    """Yield (shared terms, similarity) in input order, using bounded native batches."""
    native = _lexicon if len(query) <= 32768 and query.isascii() else None
    terms = None
    for offset in range(0, len(texts), 64):
        batch = texts[offset:offset + 64]
        if native is not None and all(len(t) <= 2048 and t.isascii() for t in batch):
            yield from native.scores(query, batch)
            continue
        # Keep Python's Unicode casefold and word boundaries exactly, including mixed batches.
        if terms is None:
            terms = vector(query)
        for text in batch:
            row = vector(text)
            common = len(terms & row)
            yield common, common / sqrt(len(terms) * len(row)) if common else 0.0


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
    from hushcrew.agents.verification import digest as fingerprint
    sources = agent.setdefault("excerptSources", {}).setdefault(key, {})
    sources[entry["kind"]] = {k: entry.get(k) for k in ("kind", "run", "version", "at", "historyOnly")}
    sources[entry["kind"]]["hash"] = fingerprint(digest[entry["kind"]])
    if len(digest) > 5:
        oldest = next(iter(digest))
        del digest[oldest]
        sources.pop(oldest, None)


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
    from hushcrew.access import boundaries
    boundaries.check(state, case)
    if not case_access.standard(case):
        return []
    feed = case.get("feed")
    source = case["source"].strip().casefold() if not feed else None
    matching = (c for c in state["cases"]
                if c.get("spaceId") == case["spaceId"] and case_access.shareable_source(c)
                and c["id"] != case["id"] and c["group"] == case["group"]
                and (c.get("feed") == feed if feed else c["source"].strip().casefold() == source))
    # Preserve the 500-case scan limit. Filter before passing any title to a scorer.
    candidates = list(islice(matching, 500))
    links = []
    scores = lexical_scores(case["title"], [c["title"] for c in candidates])
    for other, (common, score) in zip(candidates, scores, strict=True):
        if common >= 2 and score >= .65:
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
    estimate = spec.get("estimate")
    maximum = spec.get("jobLimit", 9)
    require(estimate is None or type(estimate) is int and 0 <= estimate <= 1_000_000,
            "Leave the estimate empty or enter whole US cents.")
    require(type(maximum) is int and 1 <= maximum <= 9, "Choose one to nine requests per team job.")
    s["allocation"] = dict(enabled=spec["enabled"], cents=spec["cents"], perCall=spec["perCall"],
                           estimate=estimate, jobLimit=maximum)


def allocate(s, usage):
    spec = s.get("allocation",{})
    if s["provider"]=="api" and spec.get("enabled"):
        total = usage.get("allocatedCents",0)+spec["perCall"]
        require(total <= spec["cents"],"Monthly API allowance reached. Check Settings.")
        usage["allocatedCents"] = total
        return spec["perCall"]
    return 0


def reconcile(s, data):
    """Apply an owner-checked month-to-date floor. Never return spent capacity."""
    from hushcrew.core.domain import ROLES, month, now
    period = now()[:7]
    require(set(data) == {"rev", "period", "roles", "reserved", "actual", "confirmed"}
            and data["period"] == period and data["confirmed"] is True,
            "Review the current UTC month and confirm the totals.")
    usage = month(s)
    roles, reserved, actual = data["roles"], data["reserved"], data["actual"]
    require(type(roles) is dict and set(roles) == set(ROLES) and all(
        type(v) is int and usage["roles"].get(k, 0) <= v <= 100_000 for k, v in roles.items()),
        "Use current or higher request totals for every role.")
    require(type(reserved) is int and usage.get("allocatedCents", 0) <= reserved <= 100_000_000
            and type(actual) is int and 0 <= actual <= 100_000_000,
            "Enter checked API charges and keep all prior reservations.")
    require(sum(roles.values()) >= usage["runs"], "Check the workspace request total.")
    usage.update(roles=roles.copy(), runs=sum(roles.values()), allocatedCents=reserved,
                 actualCents=actual, reconciledAt=now(), reconciledBy=s["boundary"]["owner"],
                 unknownCharges=0)
    s.pop("budgetReview", None)
    log(s, "Monthly usage reconciled", f"{period} · {usage['runs']} requests · {reserved} reserved · {actual} reported cents")
