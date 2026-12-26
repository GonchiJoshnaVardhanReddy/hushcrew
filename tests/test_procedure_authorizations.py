"""Defensive learning approvals are bound to current evidence and human decisions."""
import asyncio
from copy import deepcopy
import unittest

from hushcrew.access import boundaries, case_access, members
from hushcrew.agents import academy
from hushcrew.core.domain import Problem


class ProcedureAuthorizations(unittest.TestCase):
    def setUp(self):
        prior = dict(id="prior", agent="analyst", group="Access review", kind="Draft",
                     state="Active", version=1, text="Check date", approvedBy="Owner",
                     approvedAt="2026-12-01", sources=[dict(case="record", version=1)])
        pending = dict(id="pending", agent="analyst", group="Access review", kind="Draft",
                       state="Pending", version=2, name="Review", proposal="Cite decision",
                       origin="Local review", sources=[dict(case="record", version=1)])
        self.state = dict(boundary=boundaries.identity(), profile={"name": "Owner"}, agents=[dict(id="analyst", active=True)],
                          cases=[dict(id="record", evidenceVersion=1, protection="Standard",
                                      sharing="Team")], rules=[prior, pending], log=[])
        for row in [*self.state["agents"], *self.state["cases"], prior, pending]:
            row["spaceId"] = self.state["boundary"]["workspace"]

    def test_foreign_source_rule_or_target_cannot_authorize_reuse(self):
        rule = self.state["rules"][1]
        self.assertTrue(case_access.rules_allowed(self.state, rule, "record"))
        self.assertFalse(case_access.rules_allowed(self.state, rule, "unlisted"))
        self.assertFalse(case_access.rules_allowed(self.state, dict(rule, spaceId="foreign")))
        del self.state["cases"][0]["spaceId"]
        self.assertFalse(case_access.rules_allowed(self.state, rule, "record"))
        with self.assertRaises(Problem):
            self.change("approveRule")

    def change(self, action, id="pending", reviewer=None):
        return asyncio.run(academy.change(self.state, None, action,
                                          dict(id=id, text="Cite decision"), None,
                                          reviewer=reviewer))

    def test_stale_evidence_cannot_publish_or_restore(self):
        self.state["cases"][0]["evidenceVersion"] = 2
        self.state["rules"][0]["state"] = "Archived"
        baseline = deepcopy(self.state)
        with self.assertRaises(Problem):
            self.change("approveRule")
        with self.assertRaises(Problem):
            self.change("restoreRule", "prior")
        self.assertEqual(self.state, baseline)
        self.assertEqual(members.assignment(self.state, "learning", "pending"), (None, None))

    def test_revoked_source_and_recovered_suggestion_cannot_be_delegated(self):
        pending = self.state["rules"][1]
        self.state["cases"][0]["sharing"] = "Owner"
        with self.assertRaises(Problem):
            self.change("approveRule")
        self.assertEqual(members.assignment(self.state, "learning", "pending"), (None, None))
        self.state["cases"][0]["sharing"] = "Team"
        pending["needsReview"] = True
        self.assertEqual(members.assignment(self.state, "learning", "pending"), (None, None))
        with self.assertRaises(Problem):
            self.change("approveRule", reviewer="Delegate")
        self.change("approveRule")
        self.assertEqual(pending["approvedBy"], "Owner")

    def test_rollback_requires_prior_human_approval_and_records_superseded_version(self):
        self.change("approveRule", reviewer="Delegate")
        prior, pending = self.state["rules"]
        self.assertEqual((prior["state"], pending["state"]), ("Archived", "Active"))
        self.assertEqual(pending["approvedBy"], "Delegate")
        with self.assertRaises(Problem):
            self.change("restoreRule", "prior", reviewer="Delegate")
        del prior["approvedAt"]
        with self.assertRaises(Problem):
            self.change("restoreRule", "prior")
        prior["approvedAt"] = "2026-12-01"
        self.change("restoreRule", "prior")
        self.assertEqual((prior["state"], pending["state"]), ("Active", "Archived"))
        events = [x for x in self.state["log"] if x["action"] == "Procedure authorization"]
        self.assertIn("restoreRule · Owner · supersedes pending", events[0]["detail"])

    def test_unknown_action_does_not_restore_a_rule(self):
        self.state["rules"][0]["state"] = "Archived"
        baseline = deepcopy(self.state)
        with self.assertRaises(Problem):
            self.change("unrecognized", "prior")
        self.assertEqual(self.state, baseline)


if __name__ == "__main__":
    unittest.main()
