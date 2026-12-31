"""Offline paired evaluation of adjudicated observations. No vault, network or provider calls."""
import argparse
from collections import defaultdict
from datetime import date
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
    repeats = [group for group in by_incident.values() if len(group) > 1]
    repeated = sum(all(group) for group in repeats)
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
                correct=rate(correct, len(rows)), repeatable=rate(repeated, len(repeats)),
                repeatable95=interval(repeated, len(repeats)), staffSeconds=effort,
                held=sum(r["result"] == "hold" for r in rows),
                externalFailures=sum(r["result"] == "failure" for r in rows),
                missingAnswers=sum(r["missing"] for r in rows), delaySeconds=total("delaySeconds"),
                estimatedInferenceCents=total("estimateCents"), inferenceCents=processing, staffCents=staff,
                centsPerCorrect=(staff+processing)/correct if correct and None not in (staff, processing) else None)


def day(value):
    check(type(value) is str and len(value) == 10)
    parsed = date.fromisoformat(value)
    check(value == parsed.isoformat())
    return parsed


def labels(records, severity):
    """A conflict needs a third adjudicator. IDs alone cannot prove actual independence."""
    check(type(records) is list and 2 <= len(records) <= 3)
    reviewers = set()
    for row in records:
        fields(row, "reviewer severity")
        reviewer = count(row["reviewer"])
        check(reviewer and reviewer not in reviewers and row["severity"] in ("serious", "benign"))
        reviewers.add(reviewer)
    conflict = records[0]["severity"] != records[1]["severity"]
    check(len(records) == 2 + conflict and records[-1]["severity"] == severity)
    return reviewers


def adjudicated(data):
    """Validate the held-out split and human labels before reusing the common scorer."""
    fields(data, "schema branch development repeats minimumCases minEvidencePct maxMissPct cases arms observations policy")
    check(count(data["schema"]) == 2 and count(data["repeats"], 100) >= 2)
    check(all(type(data[key]) is list for key in ("development", "cases", "arms", "observations")))
    policy = data["policy"]
    fields(policy, "start maxFalsePct maxAnyMissUpperPct minRepeatablePct maxStaffP95Seconds minSavingsPct")
    cutoff = day(policy["start"])
    for key in ("maxFalsePct", "maxAnyMissUpperPct", "minRepeatablePct", "minSavingsPct"):
        count(policy[key], 100)
    check(count(policy["maxStaffP95Seconds"]) > 0)
    base = dict(data, schema=1, development=[], cases=[], arms=[], observations=[])
    base.pop("policy")
    historical = set()
    for item in data["development"]:
        fields(item, "incident date")
        key = count(item["incident"])
        check(key not in historical and day(item["date"]) < cutoff)
        historical.add(key)
        base["development"].append(key)
    reviewers, serious = {}, set()
    for case in data["cases"]:
        fields(case, "incident severity protection date labels")
        key = count(case["incident"])
        check(day(case["date"]) >= cutoff and key not in historical and key not in reviewers)
        reviewers[key] = labels(case["labels"], case["severity"])
        if case["severity"] == "serious":
            serious.add(key)
        base["cases"].append({k:case[k] for k in ("incident", "severity", "protection")})
    revisions = {}
    for arm in data["arms"]:
        fields(arm, "id workflow provider approved revision")
        check((arm["workflow"] == "human") == (arm["provider"] == "guided"))
        check(count(arm["revision"]) > 0)
        revisions[count(arm["id"])] = arm["revision"]
        base["arms"].append({k:v for k,v in arm.items() if k != "revision"})
    human_arms = {a["id"] for a in base["arms"] if a["workflow"] == "human"}
    escalated, misses = defaultdict(set), defaultdict(set)
    for observation in data["observations"]:
        check(type(observation) is dict and "operator" in observation)
        row = observation.copy()
        operator = count(row.pop("operator"))
        check("incident" in row and "arm" in row and "result" in row)
        incident, arm = count(row["incident"]), count(row["arm"])
        check(incident in reviewers and operator and operator not in reviewers[incident])
        if arm in human_arms:
            # A human-only comparison cannot include a model bill or a model estimate.
            check(all(row.get(key) in (None, 0) for key in ("inferenceCents", "estimateCents")))
        if row["result"] == "escalate":
            escalated[arm].add(incident)
        elif incident in serious:
            misses[arm].add(incident)
        base["observations"].append(row)
    report = evaluate(base)
    report.update(schema=2, policy=policy, adjudicated=sum(len(r)==3 for r in reviewers.values()))
    human = next(r for r in report["results"] if r["workflow"] == "human")
    baseline = human["all"]
    workflows = {r["workflow"] for r in report["results"]}
    options, unknown_cost = [], False
    for result in report["results"]:
        result["revision"] = revisions[result["id"]]
        if result is human:
            continue
        scores = result["all"]
        reasons = []
        def need(condition, reason):
            if not condition:
                reasons.append(reason)

        need({"draft", "team"} <= workflows, "comparison_incomplete")
        need(report["incidents"] >= data["minimumCases"], "sample")
        need(0 < len(serious) < report["incidents"], "severity_coverage")
        need(not any(s[k] for s in (baseline, scores) for k in ("held", "externalFailures", "missingAnswers")),
             "incomplete_answers")
        for label in ("serious", "benign"):
            support = result["bySeverity"][label]["evidence"]["rate"]
            reference = human["bySeverity"][label]["evidence"]["rate"]
            need(None not in (support, reference) and support >= max(reference, data["minEvidencePct"]/100),
                 "evidence_" + label)
        new_misses = len(escalated[human["id"]] & misses[result["id"]])
        result["newSeriousMisses"] = new_misses
        need(not new_misses, "new_serious_miss")
        bound = scores["anyMiss"]["interval95"]
        need(bound and bound[1] <= policy["maxAnyMissUpperPct"]/100, "miss_uncertainty")
        miss = scores["seriousMiss"]["rate"]
        need(miss is not None and miss <= data["maxMissPct"]/100, "serious_misses")
        false = scores["falseEscalation"]["rate"]
        need(false is not None and false <= policy["maxFalsePct"]/100, "false_escalations")
        need(scores["repeatable"]["rate"] >= policy["minRepeatablePct"]/100, "repeatability")
        need(baseline["staffSeconds"] and scores["staffSeconds"]
             and scores["staffSeconds"]["p95"] <= policy["maxStaffP95Seconds"], "staff_time")
        reference_cost, cost = baseline["centsPerCorrect"], scores["centsPerCorrect"]
        if None in (reference_cost, cost):
            unknown_cost |= not reasons
            reasons.append("unmeasured_cost")
        else:
            need(reference_cost > 0 and cost <= reference_cost*(100-policy["minSavingsPct"])/100, "savings")
        result["holds"] = reasons
        if not reasons:
            options.append((cost, result["id"]))
    report["lowestMeasuredCost"] = min(options)[1] if options and not unknown_cost else None
    return report


def evaluate(data):
    """One pseudonymous branch and one held-out split. Never change the registered model."""
    if type(data) is dict and data.get("schema") == 2:
        return adjudicated(data)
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
