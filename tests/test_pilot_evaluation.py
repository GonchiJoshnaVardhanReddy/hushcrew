"""Paired, fictional observations. The cost ranking never runs a model."""
from copy import deepcopy
import json
import unittest

from tools.evaluate_pilot import evaluate, unique


def fixture():
    data = dict(schema=1, branch=1, development=[1, 2], repeats=2, minimumCases=2,
                minEvidencePct=90, maxMissPct=0, cases=[], arms=[], observations=[])
    for ident, workflow, provider in [(1, "human", "guided"), (2, "draft", "api"), (3, "team", "ollama")]:
        data["arms"].append(dict(id=ident, workflow=workflow, provider=provider, approved=True))
    for incident, severity in [(3, "serious"), (4, "benign")]:
        data["cases"].append(dict(incident=incident, severity=severity, protection="Standard"))
        for arm in (1, 2, 3):
            for repeat in range(1, 2 if arm == 1 else 3):
                data["observations"].append(dict(arm=arm, incident=incident, repeat=repeat,
                    result="escalate" if severity == "serious" else "clear", claims=2, supported=2,
                    missing=0, staffSeconds=30*repeat, delaySeconds=4, staffCents=10,
                    inferenceCents=arm-1, estimateCents=20))
    return data


def independent_fixture():
    """Fictional measurements and demonstrative bounds, not pilot defaults."""
    data = fixture()
    data.update(schema=2, development=[dict(incident=i, date="2026-01-15") for i in data["development"]],
                policy=dict(start="2026-02-01", maxFalsePct=0, maxAnyMissUpperPct=85,
                            minRepeatablePct=100, maxStaffP95Seconds=60, minSavingsPct=25))
    for case in data["cases"]:
        case.update(date="2026-02-02", labels=[dict(reviewer=i, severity=case["severity"]) for i in (7, 8)])
    data["cases"][0]["labels"][1]["severity"] = "benign"
    data["cases"][0]["labels"].append(dict(reviewer=9, severity="serious"))
    for arm in data["arms"]:
        arm["revision"] = 1
    for row in data["observations"]:
        row["operator"] = row["arm"] + 10
        if row["arm"] == 1:
            row.update(staffCents=20, estimateCents=0)
    return data


class PairedReview(unittest.TestCase):
    def test_independent_inputs_and_decision_are_separate(self):
        data = independent_fixture()
        before = deepcopy(data)
        report = evaluate(data)
        self.assertEqual(data, before)
        self.assertEqual(report["adjudicated"], 1)
        self.assertEqual(report["lowestMeasuredCost"], 2)
        self.assertEqual(report["results"][1]["holds"], [])
        self.assertFalse(report["pilotApproved"])
        self.assertEqual(report["independentReview"], "required")
        self.assertNotIn("reviewer", json.dumps(report))
        self.assertNotIn("operator", json.dumps(report))
        human = report["results"][0]["all"]
        self.assertEqual(human["repeatable"], {"rate":None, "count":0, "total":0})
        self.assertIsNone(human["repeatable95"])

    def test_human_only_baseline_cannot_include_model_charges_or_estimates(self):
        data = independent_fixture()
        baseline = [row for row in data["observations"] if row["arm"] == 1]
        for row in baseline:
            row["staffCents"] = 10
        self.assertIsNone(evaluate(data)["lowestMeasuredCost"])
        for field in ("inferenceCents", "estimateCents"):
            with self.subTest(field=field):
                baseline[0][field] = None
                baseline[1][field] = 10
                with self.assertRaises(ValueError):
                    evaluate(data)
                baseline[1][field] = 0
        baseline[0]["staffCents"] = 30
        report = evaluate(data)
        self.assertIsNone(report["results"][0]["all"]["centsPerCorrect"])
        self.assertIsNone(report["lowestMeasuredCost"])
        baseline[0]["inferenceCents"] = 0
        self.assertEqual(evaluate(data)["lowestMeasuredCost"], 2)

    def test_benign_claims_cannot_mask_unsupported_or_absent_serious_evidence(self):
        for serious_claims in (0, 2):
            data = independent_fixture()
            for row in data["observations"]:
                if row["incident"] == 4:
                    row.update(claims=100, supported=100)
                elif row["arm"] == 2:
                    row.update(claims=serious_claims, supported=0)
                elif row["arm"] == 1:
                    row.update(claims=2, supported=0)
            result = evaluate(data)
            self.assertIn("evidence_serious", result["results"][1]["holds"])
            self.assertEqual(result["lowestMeasuredCost"], 3)

    def test_overlap_conflict_self_grading_and_late_development_fail_closed(self):
        for fault in (lambda d: d["cases"][0]["labels"].pop(),
                      lambda d: d["cases"][0]["labels"][2].update(severity="benign"),
                      lambda d: d["cases"][0]["labels"][2].update(reviewer=7),
                      lambda d: d["observations"][0].update(operator=8),
                      lambda d: d["development"][1].update(date=d["policy"]["start"]),
                      lambda d: d["cases"][1].update(date="2026-01-31"),
                      lambda d: d["cases"][1].update(incident=1),
                      lambda d: d["policy"].update(start="2026-02-30"),
                      lambda d: d["arms"][2].update(revision=True),
                      lambda d: d["cases"][1]["labels"][0].update(notes="omitted")):
            data = independent_fixture()
            fault(data)
            with self.assertRaises(ValueError):
                evaluate(data)

    def test_capacity_uncertainty_savings_and_unknown_measurements_hold_selection(self):
        for policy, reason in [({"maxStaffP95Seconds":59}, "staff_time"),
                               ({"maxAnyMissUpperPct":10}, "miss_uncertainty"),
                               ({"minSavingsPct":50}, "savings")]:
            data = independent_fixture()
            data["policy"].update(policy)
            report = evaluate(data)
            self.assertIsNone(report["lowestMeasuredCost"])
            self.assertIn(reason, report["results"][1]["holds"])
        for idx, field in [(0, "staffSeconds"), (1, "inferenceCents"), (0, "staffCents")]:
            data = independent_fixture()
            data["observations"][idx][field] = None
            self.assertIsNone(evaluate(data)["lowestMeasuredCost"])

    def test_new_miss_cannot_be_averaged_away_or_meet_a_lenient_threshold(self):
        data = independent_fixture()
        data.update(maxMissPct=100)
        data["policy"].update(minRepeatablePct=0, maxAnyMissUpperPct=100, minSavingsPct=0)
        data["observations"][1].update(result="clear")
        report = evaluate(data)
        self.assertEqual(report["lowestMeasuredCost"], 3)
        self.assertEqual(report["results"][1]["newSeriousMisses"], 1)
        self.assertIn("new_serious_miss", report["results"][1]["holds"])

    def test_missing_arm_or_severity_leaves_comparison_open(self):
        data = independent_fixture()
        data["arms"][1]["approved"] = False
        data["observations"] = [x for x in data["observations"] if x["arm"] != 2]
        report = evaluate(data)
        self.assertIsNone(report["lowestMeasuredCost"])
        self.assertIn("comparison_incomplete", report["results"][-1]["holds"])
        for item in independent_fixture()["cases"]:
            data = independent_fixture()
            data["cases"] = [item]
            data["observations"] = [x for x in data["observations"] if x["incident"] == item["incident"]]
            report = evaluate(data)
            self.assertIsNone(report["lowestMeasuredCost"])
            self.assertIn("severity_coverage", report["results"][1]["holds"])


class PilotEvaluation(unittest.TestCase):
    def test_paired_cost_effort_repeatability_and_undefined_denominators(self):
        report = evaluate(fixture())
        self.assertFalse(report["pilotApproved"])
        self.assertEqual(report["lowestMeasuredCost"], 2)
        draft = report["results"][1]
        self.assertEqual(draft["all"]["staffSeconds"], {"median":45, "p95":60})
        self.assertEqual(draft["all"]["centsPerCorrect"], 11)
        self.assertEqual(draft["all"]["estimatedInferenceCents"], 80)
        self.assertIsNone(draft["bySeverity"]["benign"]["seriousMiss"]["rate"])
        self.assertEqual(draft["all"]["repeatable"]["total"], 2)
        self.assertEqual(draft["all"]["correct"]["total"], 4)
        self.assertLess(draft["all"]["repeatable95"][0], 1)

    def test_missing_charges_and_assessments_cannot_become_zero_or_success(self):
        data = fixture()
        trial = data["observations"][1]
        trial.update(inferenceCents=None, staffSeconds=None)
        report = evaluate(data)
        self.assertIsNone(report["lowestMeasuredCost"])
        self.assertIsNone(report["results"][1]["all"]["staffSeconds"])
        for result in ("hold", "failure", "clear"):
            trial.update(result=result)
            report = evaluate(data)
            self.assertEqual(report["lowestMeasuredCost"], 3)
            scores = report["results"][1]["all"]
            self.assertEqual(scores["seriousMiss"]["rate"], .5)
            self.assertEqual(scores["anyMiss"]["rate"], 1)
            self.assertEqual(scores["anyMiss"]["total"], 1)
            self.assertEqual(scores["repeatable"]["rate"], .5)
            self.assertEqual(scores["externalFailures"], int(result=="failure"))
            self.assertEqual(scores["held"], int(result=="hold"))
        for change in ({"supported":0}, {"missing":1}):
            data = fixture()
            data["observations"][1].update(change)
            self.assertEqual(evaluate(data)["lowestMeasuredCost"], 3)

    def test_scope_and_approval_come_before_comparing_model_prices(self):
        data = fixture()
        data["cases"][0]["protection"] = "Local"
        with self.assertRaises(ValueError):
            evaluate(data)
        data["observations"] = [x for x in data["observations"] if x["arm"] != 2]
        result = evaluate(data)
        self.assertEqual((result["excluded"], result["lowestMeasuredCost"]), ([2], 3))
        data["arms"][2]["approved"] = False
        data["observations"] = [x for x in data["observations"] if x["arm"] == 1]
        self.assertIsNone(evaluate(data)["lowestMeasuredCost"])

    def test_reject_incomplete_or_overlapping_sets_and_free_text(self):
        for change in (lambda d: d["observations"].pop(),
                       lambda d: d["observations"].append(deepcopy(d["observations"][0])),
                       lambda d: d["development"].append(3),
                       lambda d: d["cases"][0].update(notes="private"),
                       lambda d: d["observations"][0].update(staffCents=True),
                       lambda d: d["observations"][0].update(supported=3)):
            data = fixture()
            change(data)
            with self.assertRaises(ValueError):
                evaluate(data)
        with self.assertRaises(ValueError):
            json.loads('{"arm":1,"arm":2}', object_pairs_hook=unique)
