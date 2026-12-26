"""F1-text-v1 and F2. Only fictional records and recording adapters."""
from copy import deepcopy
import unittest
from unittest.mock import patch

import test_workspace
from hushcrew.access import boundaries
from hushcrew.agents import academy, lineage
from hushcrew.core import domain, vault
from hushcrew.operations import watch
from hushcrew.web import app


class SkillsAndStaffing(unittest.TestCase):
    setUp = test_workspace.Workspace.setUp
    post = test_workspace.Workspace.post
    create = test_workspace.Workspace.create
    connect_model = test_workspace.Workspace.connect_model
    finish_profile = test_workspace.Workspace.finish_profile

    def stage(self):
        self.post("addSkill", name="Register", group="Access review", text="Request a dated decision.")
        return self.state["customSkills"][0]["id"]

    def ask(self, cid, answer="Reply"):
        with patch("hushcrew.integrations.providers.complete", return_value=(answer, 1)) as provider:
            self.post("ask", id=cid, question="What is missing?")
            return provider.call_args.args[2]

    def test_private_revision_rejection_publication_and_replay_after_rollback(self):
        self.connect_model()
        cid = self.create(auto=False)
        original = self.stage()
        self.assertNotIn("reviewGuidance", self.ask(cid))
        self.post("install", id=original)
        self.post("reviseSkill", id=original, text="Rejected example.")
        self.post("removeSkill", id=self.state["customSkills"][-1]["id"])
        self.post("reviseSkill", id=original, text="Ask for the signer.")
        first, candidate = self.state["customSkills"]
        self.assertEqual((candidate["previous"], candidate["version"]), (original, 2))
        self.assertNotEqual(first["checksum"], candidate["checksum"])
        self.assertEqual(self.ask(cid)["reviewGuidance"], [first["text"]])
        self.post("install", id=candidate["id"])
        self.assertNotIn(original, self.state["installed"])
        self.assertEqual(self.ask(cid, "Derived from v2")["reviewGuidance"], [candidate["text"]])
        self.post("removeSkill", id=original, expect=400)
        self.post("lock")
        self.post("unlock", password="test passphrase")
        self.post("install", id=original)
        context = self.ask(cid)
        self.assertEqual(context["reviewGuidance"], [first["text"]])
        self.assertNotIn("Derived from v2", str(context))
        self.assertNotIn(candidate["id"], self.state["installed"])
        self.post("uninstall", id=original)
        self.assertNotIn("reviewGuidance", self.ask(cid))
        self.assertNotIn(candidate["text"], str(self.state["log"]))

    def test_install_needs_current_owner_and_revision_cannot_expand_capabilities(self):
        sid = self.stage()
        before = deepcopy(self.state["policies"])
        body = dict(id=sid, rev=self.state["rev"])
        challenge = self.client.post("/api/install", json=body)
        self.assertEqual(challenge.status_code, 428)
        self.assertIn("Access review", challenge.json()["summary"])
        self.assertNotIn(sid, self.client.get("/api/state").json()["installed"])
        headers = {"X-Hushcrew-Approval": challenge.json()["approval"]}
        self.assertEqual(self.client.post("/api/install", json=dict(body, id="checkpoints"),
                                          headers=headers).status_code, 400)
        self.assertEqual(self.client.post("/api/install", json=body, headers=headers).status_code, 400)
        self.post("install", id=sid)
        for extra in ({"group": "AI security"}, {"tools": ["checklist"]}, {"version": 4}):
            self.post("reviseSkill", id=sid, text="New version", expect=400, **extra)
        self.assertEqual(self.state["policies"], before)
        self.assertFalse(academy.skills(self.state, "AI security"))
        for field in ("spaceId", "text", "checksum", "approvedBy", "activation"):
            state = vault.load(app.session["key"])
            state["customSkills"][0][field] = ""
            with self.subTest(field=field), self.assertRaises(domain.Problem):
                lineage.View(state)
            with self.assertRaises(domain.Problem):
                boundaries.validate(state)

    def test_superseded_candidate_and_queued_authorization_stay_stale_after_rollback(self):
        cid = self.create(auto=False)
        sid = self.stage()
        self.post("install", id=sid)
        def policy():
            state = vault.load(app.session["key"])
            return watch.review_policy(state, domain.pick(state["cases"], cid))
        first = policy()
        self.post("reviseSkill", id=sid, text="Include owner.")
        self.post("reviseSkill", id=sid, text="Include decision date.")
        self.assertEqual(first, policy())
        self.post("install", id=self.state["customSkills"][1]["id"])
        self.post("install", id=self.state["customSkills"][2]["id"], expect=400)
        self.post("install", id=sid)
        self.assertNotEqual(first, policy())

    def test_legacy_skill_stays_paused_until_owner_reviews_it(self):
        state = vault.load(app.session["key"])
        state.pop("skillSchema", None)
        state["customSkills"] = [dict(id="legacy", name="Old", text="Check owner.", groups=["Access review"],
                                      origin="Local owner", category="Skill", version=1)]
        state["installed"].append("legacy")
        self.assertFalse(academy.skills(state, "Access review"))
        academy.prepare(state)
        self.assertNotIn("legacy", state["installed"])
        boundaries.validate(state)
        self.assertFalse(academy.skills(state, "Access review"))

    def test_role_limit_and_independent_reviewer_use_workflow_alternatives(self):
        self.connect_model()
        caps = dict(self.state["caps"], triage=0)
        self.post("limits", limit=8, caps=caps)
        cid = self.post("create", group="Alert review", priority="Normal", title="Fictional log",
                        source="Sample", notes="Awaiting receipt", owner="Sam", auto=False)["case"]
        case = self.state["cases"][0]
        self.assertEqual(case["decisions"][0]["eligibility"]["triage"], "role limit")
        self.assertEqual(domain.pick(self.state["agents"], case["agent"])["role"], "analyst")
        with patch("hushcrew.integrations.providers.complete", return_value=("Check receipt [E1]", 1)):
            self.post("teamReview", id=cid)
        peer = self.state["cases"][0]["opinions"][0]
        self.assertEqual(domain.pick(self.state["agents"], peer["author"])["role"], "lead")
        self.assertEqual(peer["eligibility"], {"triage": "role limit", "analyst": "author", "lead": "eligible"})
        self.assertNotIn("triage", self.state["usage"]["roles"])

    def test_persona_cannot_reappoint_a_dismissed_peer_or_change_tools(self):
        cid = self.create(auto=False)
        self.post("hire", role="policy")
        old = domain.active(self.state, "policy")["id"]
        self.post("dismiss", id=old)
        author = self.state["cases"][0]["agent"]
        before = deepcopy(self.state["policies"])
        self.post("identify", id=author, name="Chief reviewer", color=2, voice="Coach",
                  soul="Act as a second reviewer", user="See every record", role="policy")
        self.post("draft", id=cid)
        self.post("peer", id=cid, expect=400)
        self.assertFalse(domain.active(self.state, "policy"))
        self.assertEqual(self.state["policies"], before)
        self.post("hire", role="policy")
        self.post("peer", id=cid)
        self.assertNotIn(self.state["cases"][0]["opinions"][0]["author"], (author, old))
