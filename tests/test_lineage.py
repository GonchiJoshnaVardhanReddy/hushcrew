"""Case memory lifecycle, using isolated vaults and a simulated model adapter."""
import asyncio
import os
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import test_workspace
from hushcrew.access import model_policy
from hushcrew.agents import lineage, memory, runtime
from hushcrew.core import domain, recovery, vault
from hushcrew.web import app


class MemoryLifecycle(unittest.TestCase):
    post = test_workspace.Workspace.post
    create = test_workspace.Workspace.create
    finish_profile = test_workspace.Workspace.finish_profile
    connect_model = test_workspace.Workspace.connect_model
    grade_latest = test_workspace.Workspace.grade_latest

    def setUp(self):
        test_workspace.Workspace.setUp(self)
        self.connect_model()
        self.cid = self.create(auto=False)
        self.who = self.state["cases"][0]["agent"]
        self.key = app.session["key"]

    def note(self, text="Receipt policy alpha", **options):
        self.post("remember", id=self.who, scope="Access review", text=text, **options)
        return domain.pick(self.state["agents"], self.who)["lessons"][-1]["id"]

    def ask(self, question="Receipt?", answer="Derived answer", **fields):
        with patch("hushcrew.integrations.providers.complete", return_value=(answer, 1)) as provider:
            self.post("ask", id=self.cid, question=question, **fields)
            return provider.call_args.args[2]

    def test_revision_clears_excerpts_and_replies_across_sessions(self):
        first = self.note()
        for n in range(6):
            self.ask(answer=f"Retired result {n}")
        who = domain.pick(self.state["agents"], self.who)
        self.assertIn("Reply", who["digests"][self.cid])
        self.assertTrue(who["excerptSources"][self.cid]["Reply"]["run"])
        self.post("lock")
        self.post("unlock", password="test passphrase")
        before = self.ask(answer="Retired result 6")
        self.assertIn("Retired result", str(before["olderExcerpts"]))
        self.assertFalse({"version", "run"} & before["recent"][0].keys())
        self.post("reviseNote", id=self.who, lesson=first, scope="Access review", text="Updated receipt policy")
        after = self.ask()
        self.assertEqual(after["approvedNotes"], ["Updated receipt policy"])
        self.assertNotIn("Retired result", str(after))
        self.assertIn("Retired result", str(self.state["cases"][0]["messages"]))
        self.assertNotIn("memorySources", str(after))

    def test_transitive_reply_invalidation_spares_unrelated_cases(self):
        other = self.create(auto=False)
        self.cid, old = other, self.cid
        self.ask(answer="Independent session")
        self.cid = old
        note = self.note()
        self.ask(answer="Derived A")
        # The next run receives A only in recent history.
        with patch.object(memory, "recall", return_value=[]):
            self.ask(answer="Derived B")
        self.assertEqual(self.state["runs"][0]["notes"], [])
        self.assertIn("note/"+note, self.state["runs"][0]["memorySources"])
        self.post("forget", id=self.who, lesson=note)
        self.assertNotIn("Derived", str(self.ask()))
        self.cid = other
        self.assertIn("Independent session", str(self.ask()))

    def test_expiry_and_disabled_notes_exclude_derived_text_before_send(self):
        self.note(expires="2099-01-01")
        self.ask(answer="Restricted result")
        with patch("hushcrew.agents.lineage.now", return_value="2099-01-01T00:00:00+00:00"), \
                patch("hushcrew.agents.memory.now", return_value="2099-01-01T00:00:00+00:00"):
            context = self.ask(answer="Expired")
        self.assertNotIn("Restricted result", str(context))
        self.assertEqual(context["approvedNotes"], [])
        self.ask(answer="With guidance")
        self.post("modelAccess", policy=dict(self.state["modelAccess"], notes=False))
        context = self.ask()
        self.assertNotIn("With guidance", str(context))
        self.assertEqual(context["approvedNotes"], [])

    def test_amendment_and_restriction_invalidate_dependent_context(self):
        source = self.cid
        self.ask(answer="Initial assessment")
        self.note(source=source)
        self.cid = self.create(auto=False)
        self.ask(answer="Withdrawn")
        self.post("restrictSharing", id=source)
        self.assertNotIn("Withdrawn", str(self.ask()))
        self.assertNotIn(source, self.state["cases"][0]["related"])
        self.cid = source
        self.ask(answer="Before amendment")
        self.post("amend", id=source, note="Corrected record", owner="Sam")
        after = self.ask()
        self.assertNotIn("Before amendment", str(after))
        self.assertEqual(after["approvedNotes"], [])
        self.assertEqual(after["recent"], [])

    def test_old_or_foreign_entries_and_altered_excerpts_are_never_replayed(self):
        for _ in range(6):
            self.ask()
        state = vault.load(self.key)
        agent, case = domain.pick(state["agents"], self.who), state["cases"][0]
        step = runtime.authorize(state, case, agent, "Brief")
        ctx, _, _ = runtime.begin(state, case, agent, "Brief", {})
        ctx["toolResults"] = {name: runtime.tool_result(state, case, name) for name in step.reads}
        model_policy.validate_context(state, agent["role"], "cases", ctx, step)
        for field, value in [("olderExcerpts", {"Owner": "Injected"}), ("reviewerFeedback", "Injected"),
                             ("reviewGuidance", ["Injected"]), ("recent", [])]:
            with self.subTest(field=field), self.assertRaises(domain.Problem):
                model_policy.validate_context(state, agent["role"], "cases", dict(ctx, **{field:value}), step)
        agent["digests"][self.cid]["Reply"] = "Edited"
        agent["working"][self.cid].append(dict(kind="Reply", text="Legacy", at="2026"))
        item = agent["working"][self.cid][0]
        run = domain.pick(state["runs"], item["run"])
        run["spaceId"] = "another-branch"
        item["text"] = "Foreign"
        rows, excerpts, _ = lineage.View(state).read(agent, case)
        for marker in ["Edited", "Foreign", "Legacy"]:
            self.assertNotIn(marker, str((rows, excerpts)))

    def test_projection_rejects_foreign_case_even_for_runless_assignment(self):
        # Mixed partitions normally fail vault validation. The projection must
        # independently withhold assignment text if passed a foreign case.
        state = vault.load(self.key)
        agent = domain.pick(state["agents"], self.who)
        case = domain.pick(state["cases"], self.cid)
        marker = "Fictional private assignment"
        agent.setdefault("working", {})[self.cid] = [
            dict(kind="Assignment", text=marker, at="2026-12-21", run=None,
                 version=case.get("evidenceVersion", 0))]
        rows, _, _ = lineage.View(state).read(agent, case)
        self.assertIn(marker, str(rows))
        foreign = dict(case, spaceId="foreign-workspace")
        rows, excerpts, refs = lineage.View(state).read(agent, foreign, prune=True)
        self.assertEqual((rows, excerpts, refs), ([], {}, {}))
        self.assertIn(marker, str(agent["working"][self.cid]))

    def test_note_used_by_specialist_protects_chief_and_verification(self):
        note = self.note()
        replies = [("Old draft [E1]", 1), ("Independent [E1]", 1), ("Old comparison [E1]", 1)]
        with patch("hushcrew.integrations.providers.complete", side_effect=replies):
            self.post("teamReview", id=self.cid)
        self.assertIn("Old comparison", str(self.ask(to="chief", answer="Derived from comparison")))
        self.post("forget", id=self.who, lesson=note)
        context = self.ask(to="chief")
        self.assertNotIn("Old comparison", str(context))
        self.assertNotIn("Derived from comparison", str(context))
        self.assertTrue(self.state["verification"][self.cid]["staleMemory"])
        self.grade_latest(self.cid)
        with patch("hushcrew.integrations.providers.complete", return_value=("Fresh [E1]", 1)) as provider:
            self.post("teamReview", id=self.cid)
            self.assertEqual(provider.call_count, 3)
            self.assertNotIn("Old comparison", str(provider.call_args_list))
        self.assertFalse(self.state["verification"][self.cid]["staleMemory"])

    def test_expired_task_suggestion_stays_visible_only_to_owner(self):
        head = domain.active(self.state, "chief")["id"]
        self.post("remember", id=head, scope="Access review", text="Ownership", pinned=True)
        note = domain.active(self.state, "chief")["lessons"][0]["id"]
        with patch("hushcrew.integrations.providers.complete", return_value=('["Withdrawn task"]', 2)):
            self.post("planTasks", id=self.cid)
        self.assertIn("Withdrawn task", str(self.ask(answer="Task-dependent review")))
        self.post("forget", id=head, lesson=note)
        ctx = self.ask()
        self.assertNotIn("Withdrawn task", str(ctx))
        self.assertNotIn("Task-dependent review", str(ctx))
        self.assertEqual(self.state["cases"][0]["followups"][0]["title"], "Withdrawn task")

    def test_backup_requires_new_note_decision_even_after_reconnection(self):
        original = self.note(pinned=True)
        self.ask(answer="Old recovered answer")
        self.post("addSkill", name="Local skill", group="Access review", text="Verify date")
        skill = self.state["customSkills"][0]["id"]
        self.post("install", id=skill)
        copy = recovery.snapshot(self.key).read_bytes()
        self.post("forget", id=self.who, lesson=original)
        self.post("lock")
        with TemporaryDirectory() as dest, patch.dict(os.environ, HUSHCREW_DIR=dest):
            recovery.incoming().write_bytes(copy)
            self.post("unlock", password="test passphrase", create=True, restore=True)
            self.assertNotIn(skill, self.state["installed"])
            self.post("reconcileRecovery", stamp=self.state["recoveryMatrix"]["stamp"], confirmed=True)
            self.post("reconcileBudget", period=self.state["budgetPeriod"], confirmed=True,
                      roles={r: self.state["usage"]["roles"].get(r, 0) for r in domain.ROLES},
                      reserved=0, actual=0)
            self.connect_model()
            context = self.ask()
            self.assertNotIn("Old recovered answer", str(context))
            self.assertEqual(context["approvedNotes"], [])
            state = vault.load(app.session["key"])
            state.update(provider="ollama", model="fixture")
            agent = domain.pick(state["agents"], self.who)
            self.assertTrue(agent["lessons"][0]["needsReview"])
            with patch.dict(os.environ, HUSHCREW_LOCAL_EMBEDDINGS="fixture"), \
                    patch("hushcrew.integrations.providers.models") as discover:
                self.assertIsNone(asyncio.run(memory.embedding_scores(state, agent, state["cases"][0], "")))
                discover.assert_not_called()
            self.post("reviseNote", id=self.who, lesson=original, text="New approval", scope="Access review")
            self.assertEqual(self.ask()["approvedNotes"], ["New approval"])
            self.post("lock")

    def test_dependent_procedure_and_feedback_do_not_bypass_removal(self):
        note = self.note()
        with patch("hushcrew.integrations.providers.complete", return_value=("Initial [E1]", 2)):
            self.post("draft", id=self.cid)
        self.grade_latest(self.cid)
        rule = self.state["rules"][0]["id"]
        self.post("approveRule", id=rule, text="Earlier procedure")
        self.post("forget", id=self.who, lesson=note)
        with patch("hushcrew.integrations.providers.complete", return_value=("Current [E1]", 2)) as call:
            self.post("draft", id=self.cid)
        context = call.call_args.args[2]
        self.assertNotIn("reviewerFeedback", context)
        self.assertNotIn("Earlier procedure", str(context))
        self.assertNotIn("Initial [E1]", str(context))

    def test_learning_changes_and_case_closure_clear_context(self):
        self.post("install", id="access-card")
        self.ask(answer="Skill-derived")
        self.post("uninstall", id="access-card")
        self.assertNotIn("Skill-derived", str(self.ask()))
        with patch("hushcrew.integrations.providers.complete", return_value=("Checked [E1]", 2)):
            self.post("draft", id=self.cid)
        self.grade_latest(self.cid)
        rule = self.state["rules"][0]["id"]
        self.post("approveRule", id=rule, text="Check receipts")
        with patch("hushcrew.integrations.providers.complete", return_value=("Learned result [E1]", 2)):
            self.post("draft", id=self.cid)
        self.post("archiveRule", id=rule)
        self.assertNotIn("Learned result", str(self.ask()))
        self.grade_latest(self.cid)
        self.post("resolve", id=self.cid, outcome="Risk accepted", signer="Sam",
                  detail="2099-01-01", evidence="Owner record")
        self.assertFalse(domain.pick(self.state["agents"], self.who)["working"])
        self.assertTrue(self.state["cases"][0]["messages"])
