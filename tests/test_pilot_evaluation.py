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
