"""Independent review, checkpoint and decision checks using disposable workspaces."""
import asyncio
from copy import deepcopy
import time
import unittest
from unittest.mock import patch

import httpx

import test_watch
import test_workspace
from hushcrew.access import model_policy
from hushcrew.agents import memory, runtime, verification
from hushcrew.core import domain, vault
from hushcrew.integrations import alerts
from hushcrew.operations import watch
from hushcrew.web import app


class Team(unittest.TestCase):
    setUp = test_workspace.Workspace.setUp
    post = test_workspace.Workspace.post
    create = test_workspace.Workspace.create
    finish_profile = test_workspace.Workspace.finish_profile
    connect_model = test_workspace.Workspace.connect_model

    def grade(self, kind, verdict="correct", reason="Compared source"):
        item = self.state["cases"][0][kind][-1]
        self.post("review", id=self.cid, kind=kind, item=item["id"], verdict=verdict, reason=reason)

    def verify(self, expected=400, **fields):
        self.post("resolve", id=self.cid, outcome="Verified", detail="Owner review", signer="Kim",
                  evidence="Approval register", expect=expected, **fields)

    def test_peer_is_source_only_and_handoff_uses_frozen_pair(self):
        self.connect_model()
        self.cid = self.create(auto=False)
        key = app.session["key"]
        state = vault.load(key)
        case = state["cases"][0]
        peer = domain.hire(state, "policy", "Test reviewer")
        peer["persona"]["soul"] = "private-persona"
        for _ in range(10):
            memory.remember(peer, case, "Owner", "private-history")
        memory.memory_change(state, "remember", dict(id=peer["id"], text="private-lesson",
                                                       scope=case["group"], pinned=True))
        state["policies"]["policy"]["tools"] = ["tasks", "history", "record", "dates"]
        vault.save(state, key)
        self.state = self.client.get("/api/state").json()
        self.post("task", id=self.cid, owner="Kim", due="2099-01-01", title="private-task")
        replies = [("specialist-view [E1]", 1), ("peer-view [E1]", 1), ("handoff [E1]", 1)]
        with patch("hushcrew.integrations.providers.complete", side_effect=replies) as calls, \
                patch("hushcrew.agents.memory.embedding_scores", return_value=None) as embed:
            self.post("teamReview", id=self.cid)
        self.assertEqual(calls.call_count, 3)
        self.assertEqual(embed.await_count, 2)
        context = calls.call_args_list[1].args[2]
        self.assertEqual(set(context), {"case", "reviewPlan", "toolResults"})
        self.assertEqual(context["case"]["evidence"], {"E1": case["notes"]})
        self.assertEqual(set(context["toolResults"]), {"record", "dates"})
        for hidden in ["specialist-view", "private-history", "private-persona", "private-lesson", "private-task"]:
            self.assertNotIn(hidden, str(calls.call_args_list[1].args))
        chief = calls.call_args_list[2].args[2]
        self.assertEqual((chief["specialistBrief"], chief["secondOpinion"]), (replies[0][0], replies[1][0]))
        reviewed = self.state["cases"][0]
        self.assertTrue(reviewed["opinions"][0]["sourceOnly"])
        self.assertEqual(reviewed["messages"][-1]["peer"], reviewed["opinions"][0]["id"])
        run = next(r for r in self.state["runs"] if r["kind"] == "Second opinion")
        self.assertEqual((run["working"], run["notes"], run["procedures"], run["skillPacks"]), (0, [], [], []))

    def test_reject_context_injection_cross_case_replay_and_changed_draft(self):
        self.connect_model()
        case_id = self.create(auto=False)
        with patch("hushcrew.integrations.providers.complete", return_value=("Brief [E1]", 2)):
            self.post("draft", id=case_id)
        state = vault.load(app.session["key"])
        case = state["cases"][0]
        peer = domain.hire(state, "policy", "Independent")
        step = runtime.authorize(state, case, peer, "Second opinion")
        base = verification.source_context(case)
        base["toolResults"] = {k: runtime.tool_result(state, case, k) for k in step.reads}
        model_policy.validate_context(state, "policy", "cases", base, step)
        for key in ("draftForReview", "olderExcerpts", "reviewPlan", "recent", "approvedNotes", "toolResults"):
            with self.subTest(key=key), self.assertRaises(domain.Problem):
                model_policy.validate_context(state, "policy", "cases", {**base, key: "prior draft"}, step)
        changed = dict(case, id="another")
        self.assertFalse(verification.current(changed, case["work"][0]))
        case["work"][0]["text"] = "Edited between stages"
        with self.assertRaises(domain.Problem):
            runtime.authorize(state, case, peer, "Second opinion")

    def test_evidence_bound_checklist_and_signoff(self):
        self.connect_model()
        outputs = [("Missing owner reply [E1]\nCheck the register [E1]", 2),
                   ("No reply recorded [E1]", 2), ("Owner should confirm [E1]", 2)]
        with patch("hushcrew.integrations.providers.complete", side_effect=outputs):
            self.cid = self.create(auto=True)
        self.grade("work")
        self.grade("opinions")
        self.verify()
        self.grade("messages")
        report = self.state["verification"][self.cid]
        self.assertEqual(report["blockers"], [])
        self.assertEqual(report["passages"], {"E1": "Missing owner reply"})
        ids = [row["id"] for row in report["checks"]]
        self.assertEqual(len(ids), 4)
        for wrong in ([], ids[:-1], ids[::-1], ids + ids, ["copied"]):
            self.verify(checkedClaims=wrong)
        self.verify(expected=200, checkedClaims=ids)
        decision, = self.state["cases"][0]["signoffs"]
        self.assertEqual(decision["checkedClaims"], ids)
        self.assertEqual(decision["evidenceVersion"], 0)
        self.assertEqual(len(decision["reviewRecords"]), 3)
        self.assertEqual(decision["actor"], self.state["boundary"]["owner"])
        self.assertEqual(self.state["usage"]["runs"], 3)

    def test_missing_citations_or_amendment_cannot_be_verified(self):
        self.connect_model()
        with patch("hushcrew.integrations.providers.complete",
                   side_effect=[("Supported [E1]\nUncited claim", 1), ("Other [E1]", 1), ("Summary [E1]", 1)]):
            self.cid = self.create(auto=True)
        for kind in ("work", "opinions", "messages"):
            self.grade(kind)
        self.assertIn("citation", str(self.state["verification"][self.cid]["blockers"]))
        self.verify()
        self.post("amend", id=self.cid, owner="Lee", note="More evidence")
        self.verify()
        self.assertFalse(self.state["verification"][self.cid]["checks"])

    def test_owner_blocks_unsupported_citation_and_conflicting_sources(self):
        # Labels establish passage identity. The fictional owner supplies the judgment.
        self.connect_model()
        cases = [
            ("Register shows a pending request.", "Access was approved [E1]",
             "No decision recorded [E1]", "work", "error", "Cited passage contains no approval."),
            ("Register says approved. Owner ledger says denied.", "Register lists approval [E1]",
             "Owner ledger lists denial [E1]", "opinions", "escalate", "Conflicting source decisions."),
        ]
        for notes, brief, peer, disputed, verdict, reason in cases:
            with self.subTest(disputed=disputed):
                outputs = [(brief, 1), (peer, 1), ("Request owner confirmation [E1]", 1)]
                with patch("hushcrew.integrations.providers.complete", side_effect=outputs):
                    self.cid = self.post("create", group="Access review", title="Fictional register",
                                         priority="Normal", owner="Sam", notes=notes, source="Sample",
                                         auto=True)["case"]
                for kind in ("work", "opinions", "messages"):
                    if kind == disputed:
                        self.grade(kind, verdict, reason)
                    else:
                        self.grade(kind)
                report = self.state["verification"][self.cid]
                self.assertEqual(report["passages"], {"E1": notes})
                self.assertEqual([row["text"] for row in report["checks"]], [text for text, _ in outputs])
                stage = "brief" if disputed == "work" else "independent review"
                self.assertIn(f"Address the issue in the {stage} and rerun the review.", report["blockers"])
                self.verify(checkedClaims=[row["id"] for row in report["checks"]])
                self.post("lock")
                self.post("unlock", password="test passphrase")
                case = domain.pick(self.state["cases"], self.cid)
                self.assertEqual(case[disputed][-1]["grade"]["reason"], reason)
                self.assertEqual(self.state["verification"][self.cid]["blockers"], report["blockers"])
                self.assertFalse(case.get("signoffs"))
                self.assertNotEqual(case["state"], "Verified")

    def test_restart_after_owner_grade_resumes_only_chief_and_checks_pair(self):
        self.connect_model()
        self.cid = self.create(auto=False)
        with patch("hushcrew.integrations.providers.complete",
                   side_effect=[("Draft [E1]", 2), ("Assessment [E1]", 1), httpx.ReadTimeout("test")]):
            self.post("teamReview", id=self.cid, expect=400)
        self.grade("work")
        self.grade("opinions")
        self.verify()
        self.post("lock")
        self.post("unlock", password="test passphrase")
        state = vault.load(app.session["key"])
        case = state["cases"][0]
        peer = deepcopy(case["opinions"][0])
        case["opinions"][0]["text"] = "Different assessment"
        with self.assertRaises(domain.Problem):
            verification.comparison(state, case)
        case["opinions"][0] = peer
        case["notes"] += "changed"
        with self.assertRaises(domain.Problem):
            verification.comparison(state, case)
        with patch("hushcrew.integrations.providers.complete", return_value=("Both [E1]", 1)) as call:
            self.post("teamReview", id=self.cid)
            self.post("teamReview", id=self.cid, expect=400)
            self.assertEqual(call.await_count, 1)
        self.assertEqual([len(self.state["cases"][0][k]) for k in ("work", "opinions", "messages")], [1, 1, 1])

    def test_guided_requires_current_correct_grades_without_fabricated_citations(self):
        self.cid = self.create(auto=True)
        self.grade("work")
        self.grade("opinions", "error")
        self.grade("messages")
        self.verify()
        self.post("draft", id=self.cid)
        self.post("teamReview", id=self.cid)
        for kind in ("work", "opinions", "messages"):
            self.grade(kind)
        self.verify(expected=200)
        self.assertEqual(self.state["usage"]["runs"], 0)


class WatchGuard(unittest.TestCase):
    setUp = test_watch.Watch.setUp
    post = test_watch.Watch.post
    load = test_watch.Watch.load
    cycle = test_watch.Watch.cycle
    event = test_watch.Watch.event

    def test_retry_after_policy_change_stops_before_call_or_reservation(self):
        state = self.load()
        state.update(provider="api", model="fixture")
        alerts.connect(state, dict(feed="app", enabled=True))
        vault.save(state, self.key)
        self.event("retry")
        with patch("hushcrew.integrations.providers.complete", side_effect=[("Draft [E1]", 1), TimeoutError()]):
            self.cycle()
        state = self.load()
        case = state["cases"][0]
        case["watchJob"]["next"] = 0
        state["policies"]["chief"]["version"] += 1
        vault.save(state, self.key)
        with patch("hushcrew.integrations.providers.complete") as model:
            self.cycle()
            model.assert_not_called()
        state = self.load()
        job = state["cases"][0]["watchJob"]
        self.assertTrue(job["held"])
        self.assertEqual(job["attempts"], 1)
        self.assertEqual(domain.month(state)["runs"], 2)

    def test_budget_preflight_and_legacy_schedules_hold_before_work(self):
        state = self.load()
        state.update(provider="api", model="fixture", limit=2)
        alerts.connect(state, dict(feed="app", enabled=True))
        vault.save(state, self.key)
        self.event("budget")
        with patch("hushcrew.integrations.providers.complete") as model:
            self.cycle()
            state = self.load()
            case = state["cases"][0]
            self.assertTrue(case["watchJob"]["held"])
            self.assertEqual(case["watchJob"]["attempts"], 0)
            self.assertFalse(case["work"])
            self.assertEqual(domain.month(state)["runs"], 0)
            case["watchJob"].pop("reviewPolicy")
            case["watchJob"]["held"] = False
            self.assertFalse(asyncio.run(watch.dispatch(state, self.key, time.time())))
            self.assertTrue(self.load()["cases"][0]["watchJob"]["held"])
            model.assert_not_called()
