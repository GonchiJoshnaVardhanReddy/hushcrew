"""The synthetic report is useful for regression review but never authorizes rollout."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from rehearse import queue_counts
from tools import release_evidence as evidence


class Probe(unittest.TestCase):
    def passed(self):
        pass

    def skipped(self):
        self.skipTest("Absent environment")

    def failed(self):
        self.fail("Synthetic negative control")


class ReleaseEvidence(unittest.TestCase):
    def test_missing_failed_and_skipped_tests_do_not_count_as_passes(self):
        self.assertEqual(evidence.run_gate([]), "not run")
        prefix = __name__ + ".Probe."
        for name, status in [("passed","pass"), ("failed","fail"), ("skipped","not run"), ("absent","fail")]:
            self.assertEqual(evidence.run_gate([prefix+name]), status)
        self.assertEqual(evidence.run_gate([prefix+"passed", prefix+"skipped"]), "not run")

    def test_all_verification_rows_are_mapped_to_named_tests(self):
        expected = {phase+str(n+1) for phase, count in zip("ABCDEFGH", [2,2,6,3,2,2,2,2])
                    for n in range(count)}
        self.assertEqual(set(evidence.GATES), expected)
        for methods in evidence.GATES.values():
            self.assertTrue(methods)
            for name in methods:
                self.assertRegex(name, r"^test_\w+\.\w+\.test_\w+$")

    def test_queue_reconciliation_checks_identity_and_measures_duplicate_inputs(self):
        events = ["amber", "violet", "amber", "amber"]
        def case(name):
            return {"alertKey": sha256(b"app\0" + name.encode()).hexdigest()}
        amber, violet, foreign = map(case, ("amber", "violet", "foreign"))
        self.assertEqual(queue_counts(events, [violet, amber]), {"unique": 2, "duplicates": 2})
        for cases in ([amber], [amber, amber], [amber, foreign], [violet, amber, amber]):
            with self.subTest(cases=cases), self.assertRaises(AssertionError):
                queue_counts(events, cases)

    def test_replay_rejects_changed_types_extra_evidence_or_claimed_approval(self):
        record = {"pilotApproved":False, "ownerApproval":None, "count":1, "checks":["pass"]}
        evidence.compare(record, deepcopy(record))
        for change in (dict(pilotApproved=True), dict(pilotApproved=0), dict(count=True),
                       dict(ownerApproval="self"), dict(notes="omitted"), dict(checks=[])):
            with self.assertRaises(ValueError):
                evidence.compare(dict(record, **change), record)
        with self.assertRaises(ValueError):
            evidence.check_pair({"fixture":"recovery-pair-v1","branches":[]})

    def test_report_reader_bounds_and_duplicate_approval_rejection(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"report.json"
            for payload in (b'{"pilotApproved":false,"pilotApproved":true}', b" "*(1024*1024)+b"{}"):
                path.write_bytes(payload)
                with self.assertRaises(ValueError):
                    evidence.read_report(path)

    def test_stale_or_dirty_checkout_cannot_claim_the_ci_candidate(self):
        with patch.dict("os.environ", GITHUB_SHA="1"*40, GITHUB_ACTIONS="true"):
            with patch.object(evidence, "git", return_value="2"*40), self.assertRaises(ValueError):
                evidence.source()
            with patch.object(evidence, "git", side_effect=["1"*40,"parent "+"2"*40," M app.py"]):
                with self.assertRaises(ValueError):
                    evidence.source()
