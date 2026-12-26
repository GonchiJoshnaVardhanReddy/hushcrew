"""Offline paired evaluation of adjudicated observations. No vault, network or provider calls."""
import argparse
from collections import defaultdict
import json
from math import ceil, sqrt
from pathlib import Path
from statistics import median

from hushcrew.access import case_access


def check(condition):
    if not condition:
        raise ValueError("Invalid evaluation fields, scope, pairing or measurements.")


def fields(row, names):
    check(type(row) is dict and set(row) == set(names.split()))


def count(number, maximum=1_000_000_000):
    check(type(number) is int and 0 <= number <= maximum)
    return number


def rate(part, total):
    return {"count": part, "total": total, "rate": part / total if total else None}


def interval(part, total):
    """Wilson 95% interval on distinct incidents, never on correlated repeats."""
    if not total:
        return None
    z = 1.959963984540054
    p = part / total
    center = p + z*z/(2*total)
    radius = z * sqrt((p*(1-p) + z*z/(4*total))/total)
    scale = 1 + z*z/total
    return [max(0.0, (center-radius)/scale), min(1.0, (center+radius)/scale)]


def summarize(rows):
    by_incident = defaultdict(list)
    incidents = {"serious": set(), "benign": set()}
    exceptions = {"serious": set(), "benign": set()}
    misses = escalations = serious = correct = 0
    for row in rows:
        urgent = row["severity"] == "serious"
        raised = row["result"] == "escalate"
        incidents[row["severity"]].add(row["incident"])
        if urgent != raised:
            exceptions[row["severity"]].add(row["incident"])
        right = raised if urgent else row["result"] == "clear"
        by_incident[row["incident"]].append(right)
        serious += urgent
        misses += urgent and not raised
        escalations += not urgent and raised
        correct += right
    repeated = sum(all(group) for group in by_incident.values())
    seconds = [r["staffSeconds"] for r in rows]
    effort = None
    if seconds and None not in seconds:
        effort = {"median": median(seconds), "p95": sorted(seconds)[ceil(.95*len(seconds))-1]}
    def total(column):
        values = [r[column] for r in rows]
        return sum(values) if values and None not in values else None
    staff, processing = total("staffCents"), total("inferenceCents")
    def incident_risk(label):
        n, total = len(exceptions[label]), len(incidents[label])
        return dict(**rate(n, total), interval95=interval(n, total))
    return dict(seriousMiss=rate(misses, serious), falseEscalation=rate(escalations, len(rows)-serious),
                anyMiss=incident_risk("serious"), anyFalseEscalation=incident_risk("benign"),
                evidence=rate(sum(r["supported"] for r in rows), sum(r["claims"] for r in rows)),
                correct=rate(correct, len(rows)), repeatable=rate(repeated, len(by_incident)),
                repeatable95=interval(repeated, len(by_incident)), staffSeconds=effort,
                held=sum(r["result"] == "hold" for r in rows),
                externalFailures=sum(r["result"] == "failure" for r in rows),
                missingAnswers=sum(r["missing"] for r in rows), delaySeconds=total("delaySeconds"),
                estimatedInferenceCents=total("estimateCents"), inferenceCents=processing, staffCents=staff,
                centsPerCorrect=(staff+processing)/correct if correct and None not in (staff, processing) else None)


def evaluate(data):
    """One pseudonymous branch and one held-out split. Never change the registered model."""
    fields(data, "schema branch development repeats minimumCases minEvidencePct maxMissPct cases arms observations")
    check(count(data["schema"]) == 1 and count(data["branch"]) > 0 and count(data["minimumCases"]) > 0)
    repeats = count(data["repeats"], 100)
    check(repeats and all(type(data[key]) is list for key in ("development","cases","arms","observations")))
    floor = count(data["minEvidencePct"], 100) / 100
    ceiling = count(data["maxMissPct"], 100) / 100
    development = {count(i) for i in data["development"]}
    cases, arms, excluded = {}, {}, []
    for case in data["cases"]:
        fields(case, "incident severity protection")
        key = count(case["incident"])
        check(key not in development and key not in cases and case["severity"] in ("serious","benign")
              and case["protection"] in case_access.LEVELS)
        cases[key] = case
    check(cases)
    for arm in data["arms"]:
        fields(arm, "id workflow provider approved")
        key = count(arm["id"])
        check(key not in arms and key not in excluded and type(arm["approved"]) is bool
              and arm["provider"] in ("guided", "ollama", "plan", "api")
              and arm["workflow"] in ("human","draft","team"))
        check(arm["workflow"] != "human" or arm["provider"] == "guided")
        if arm["approved"] and all(case_access.allows(c, arm["provider"]) for c in cases.values()):
            arms[key] = arm
        else:
            excluded.append(key)
    check(sum(a["workflow"] == "human" for a in arms.values()) == 1)
    observed, rows = set(), defaultdict(list)
    for row in data["observations"]:
        fields(row, "arm incident repeat result claims supported missing staffSeconds delaySeconds staffCents inferenceCents estimateCents")
        arm, incident, attempt = (count(row[name]) for name in ("arm","incident","repeat"))
        check(arm in arms and incident in cases and (arm, incident, attempt) not in observed)
        check(1 <= attempt <= (1 if arms[arm]["workflow"] == "human" else repeats))
        check(row["result"] in ("escalate","clear","hold","failure"))
        check(count(row["supported"]) <= count(row["claims"]))
        count(row["missing"])
        for name in ("staffSeconds","delaySeconds","staffCents","inferenceCents","estimateCents"):
            if row[name] is not None:
                count(row[name])
        observed.add((arm, incident, attempt))
        rows[arm].append(dict(row, severity=cases[incident]["severity"]))
    results, candidates = [], []
    for key, arm in sorted(arms.items()):
        group = rows[key]
        check(len(group) == len(cases)*(1 if arm["workflow"] == "human" else repeats))
        scores = summarize(group)
        strata = {label: summarize([r for r in group if r["severity"] == label])
                  for label in ("serious","benign")}
        results.append(dict(id=key, workflow=arm["workflow"], all=scores, bySeverity=strata))
        support, miss = scores["evidence"]["rate"], scores["seriousMiss"]["rate"]
        if (arm["workflow"] != "human" and arm["provider"] != "guided"
                and len(cases) >= data["minimumCases"] and scores["falseEscalation"]["total"]
                and support is not None and support >= floor and miss is not None and miss <= ceiling
                and not scores["externalFailures"] and not scores["held"] and not scores["missingAnswers"]):
            candidates.append((scores["centsPerCorrect"], key))
    comparable = candidates and all(cost is not None for cost, _ in candidates)
    return dict(schema=1, branch=data["branch"], incidents=len(cases), excluded=sorted(excluded),
                criteria={k:data[k] for k in ("repeats","minimumCases","minEvidencePct","maxMissPct")},
                results=results, lowestMeasuredCost=min(candidates)[1] if comparable else None,
                pilotApproved=False, independentReview="required")


def unique(pairs):
    result = dict(pairs)
    check(len(result) == len(pairs))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    args = parser.parse_args()
    try:
        with args.observations.open("rb") as file:
            raw = file.read(8*1024*1024+1)
        check(len(raw) <= 8*1024*1024)
        report = evaluate(json.loads(raw, object_pairs_hook=unique))
    except (OSError, ValueError, TypeError, RecursionError):
        parser.error("Use one valid, paired, de-identified evaluation file up to 8 MiB.")
    print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
