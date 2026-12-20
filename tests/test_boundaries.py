"""Local workspace isolation, upgrade, case grants and recovery. No external services."""
import asyncio
from contextlib import closing
import json
import owner_client
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from hushcrew.integrations import alerts
from hushcrew.web import app
from hushcrew.access import boundaries
from hushcrew.core import domain
from hushcrew.agents import memory
from hushcrew.core import recovery
from hushcrew.agents import runtime
from hushcrew.core import workspace as start
from hushcrew.core import vault
from hushcrew.operations import watch


class Boundaries(unittest.TestCase):
    password = "sample only for testing"

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HUSHCREW_DIR=str(self.root)))
        os.environ.pop("HUSHCREW_BRANCH", None)
        os.environ.pop("HUSHCREW_DEPARTMENT", None)
        app.session.clear()
        app.attempts.clear()
        self.addCleanup(app.session.clear)
        self.owner = self.client()
        self.reader = self.client()

    def client(self):
        return self.enterContext(TestClient(app.app, base_url=app.BASE,
                                            headers={"Origin": app.BASE, "X-Hushcrew": "1"}))

    def post(self, action, status=200, **data):
        response = owner_client.submit(self.owner, action, {"rev": getattr(self, "rev", 0), **data})
        self.assertEqual(response.status_code, status, response.text[:170])
        result = response.json()
        if "state" in result:
            self.rev = result["state"].get("rev", 0)
        return result

    def setup_space(self):
        self.post("unlock", password=self.password, create=True)
        self.post("provider", provider="guided")
        self.post("profile", name="Owner", job="SOC", company="Sample", business="Research", focus="Intake")
        return app.session["key"]

    def create_case(self, title="Case for reviewer"):
        return self.post("create", title=title, group="Access review", priority="High", owner="Private owner",
                         source="Register", notes="Evidence <em>text</em>", auto=False)["case"]

    def inspect(self, code, status=200):
        response = self.reader.post("/api/inspectReview", json={"code": code})
        self.assertEqual(response.status_code, status)
        return response.json()

    def test_branch_and_department_separate_before_retrieval(self):
        os.environ.update(HUSHCREW_BRANCH="east", HUSHCREW_DEPARTMENT="soc")
        key = self.setup_space()
        case = self.create_case("East confidential")
        self.post("teamReview", id=case)
        original = vault.load(key)
        self.post("remember", id=original["cases"][0]["agent"], scope="All workflows",
                  source=case, text="East private instruction")
        self.post("alertSource", feed="app", enabled=True)
        code = self.post("issueReview", case=case, name="Auditor", hours=2)["code"]
        path = alerts.folder("app")
        (path / "east.json").write_text(json.dumps(alerts.SAMPLES["app"]))
        watch.heartbeat("Running", queued=13)
        copy = recovery.snapshot(key).read_bytes()
        original = vault.load(key)
        for branch, dept in (("west", "soc"), ("east", "finance")):
            with self.subTest(branch=branch, department=dept), patch.dict(
                    os.environ, HUSHCREW_BRANCH=branch, HUSHCREW_DEPARTMENT=dept):
                self.assertTrue(self.owner.get("/api/state").json()["locked"])
                self.assertNotEqual(path, alerts.folder("app"))
                self.assertEqual(watch.health(), {"status": "Offline"})
                start.workspace_dir().mkdir(parents=True, exist_ok=True)
                recovery.incoming().write_bytes(copy)
                with self.assertRaises(domain.Problem):
                    recovery.restore(self.password)
                self.assertFalse(vault.exists())
                recovery.incoming().unlink()
                other_key = self.setup_space()
                state = self.owner.get("/api/state").json()
                self.assertEqual((state["cases"], state["runs"], state["reviewAccess"]), ([], [], []))
                self.assertEqual(state["measurements"]["completed"], 0)
                self.assertNotIn("East", str(state))
                self.assertEqual(self.inspect(code, 400)["error"], boundaries.NO_REVIEW)
                self.post("draft", status=400, id=case)
                self.post("backup", status=400, branch="east")
                self.post("hire", status=400, role="access", actor="owner")
                other = vault.load(other_key)
                foreign = dict(original, rev=other["rev"])
                with self.assertRaises(domain.Problem):
                    vault.save(foreign, other_key)
                with self.assertRaises(domain.Problem):
                    vault.load(key)
                self.create_case("East confidential")
                current = vault.load(other_key)
                self.assertFalse(current["cases"][0]["related"])
                self.assertFalse(any(x["lessons"] for x in current["agents"]))
        self.assertEqual(self.inspect(code)["review"]["evidence"]["title"], "East confidential")

    def test_read_only_projection_and_revocation(self):
        key = self.setup_space()
        case = self.create_case()
        self.create_case("Unshared case")
        self.post("teamReview", id=case)
        result = self.post("issueReview", case=case, hours=1, name="Reviewer")
        code = result["code"]
        grant = result["state"]["reviewAccess"][0]
        self.assertNotIn(code, str(result["state"]))
        self.assertNotIn(code, str(vault.load(key)))
        self.assertNotIn(b"Evidence <em>", (self.root / "workspace.sqlite").read_bytes())
        with patch("hushcrew.core.vault.load", side_effect=AssertionError("reader must not load the full vault")):
            review = self.inspect(code)["review"]
        self.assertEqual(set(review), {"name", "expires", "evidence"})
        self.assertEqual(set(review["evidence"]), {"title", "group", "priority", "source", "notes"})
        self.assertNotIn("Unshared", str(review))
        self.assertTrue(self.reader.get("/api/state").json()["locked"])
        for action in ("hire", "issueReview", "backup", "draft", "approveRule", "authorizeQueue"):
            self.assertEqual(self.reader.post("/api/" + action, json={"code": code}).status_code, 401)
        self.assertEqual(self.reader.get("/api/live").status_code, 401)
        self.post("revokeReview", id=grant["id"])
        self.inspect(code, 400)
        self.assertEqual(vault.load(key)["private"]["reviews"], [])

    def test_expiry_amendment_and_restore_reject_previous_access(self):
        key = self.setup_space()
        case = self.create_case()
        self.post("issueReview", status=400, case=case, hours=25, name="Reviewer")
        code = self.post("issueReview", case=case, hours=1, name="Reviewer")["code"]
        backup = recovery.snapshot(key).read_bytes()
        self.assertNotIn("reviews", recovery.decode(backup, key)["private"])
        self.post("lock")
        self.inspect(code)
        with patch("hushcrew.access.boundaries.time.time", return_value=time.time() + 3601):
            self.inspect(code, 400)
        self.post("unlock", password=self.password)
        self.post("amend", id=case, owner="Owner", note="Replacement evidence")
        self.inspect(code, 400)
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, HUSHCREW_DIR=root):
            recovery.incoming().write_bytes(backup)
            new_key = recovery.restore(self.password)
            self.assertEqual(vault.load(new_key)["cases"][0]["id"], case)
            self.inspect(code, 400)

    def test_reject_out_of_scope_before_model_job_or_tool(self):
        key = self.setup_space()
        case_id = self.create_case()
        self.post("task", id=case_id, owner="Owner", title="Check record", due="2028-01-01")
        state = vault.load(key)
        case = state["cases"][0]
        self.assertEqual(case["followups"][0]["sourceCase"], case_id)
        with self.assertRaises(domain.Problem):
            vault.save(dict(state, cases=[dict(case, spaceId="wrong")]), key)
        with self.assertRaises(domain.Problem):
            vault.save(dict(state, boundary=dict(state["boundary"], owner=domain.uid())), key)
        del case["spaceId"]
        with self.assertRaises(domain.Problem):
            domain.public(state)
        with patch("hushcrew.agents.memory.embedding_scores") as embeddings, self.assertRaises(domain.Problem):
            asyncio.run(runtime.perform(state, key, case, state["agents"][0], "Brief", app.infer))
        embeddings.assert_not_called()
        self.assertFalse(asyncio.run(watch.cycle(key, None)))
        self.assertEqual(vault.load(key)["rev"], state["rev"])

    def test_only_known_steps_and_scoped_fields_before_retrieval(self):
        key = self.setup_space()
        self.create_case()
        state = vault.load(key)
        state.update(provider="api", model="synthetic")
        case = state["cases"][0]
        agent = domain.pick(state["agents"], case["agent"])
        with patch("hushcrew.agents.memory.embedding_scores") as embeddings, patch("hushcrew.agents.runtime.execute") as execute, \
                patch("hushcrew.web.app.infer") as infer:
            for stage, actor, fields in [("other", agent, {}), ("Brief", state["agents"][0], {}),
                                         ("Brief", agent, {"tools": "history"}),
                                         ("Case question", agent, {"question": "test", "role": "chief"})]:
                with self.subTest(stage=stage), self.assertRaises(domain.Problem):
                    asyncio.run(runtime.perform(state, key, case, actor, stage, infer, extra=fields))
            embeddings.assert_not_called()
            execute.assert_not_called()
            infer.assert_not_called()

    def test_outbound_contract_rejects_extra_fields_and_wrong_actor(self):
        key = self.setup_space()
        self.create_case()
        s = vault.load(key)
        s.update(provider="api", model="test")
        ctx = dict(workflow="Test", task="Draft", review="Check", draft="Text")
        with patch("hushcrew.integrations.providers.complete") as provider:
            for purpose, payload in (("learning", dict(ctx, recipient="external")),
                                     ("learning", dict(ctx, draft={"command":"change"})),
                                     ("setup", ctx), ("chat", ctx), ("cases", ctx), ("other", ctx)):
                with self.subTest(purpose=purpose), self.assertRaises(domain.Problem):
                    asyncio.run(app.infer(s, key, "chief", "test", payload, purpose=purpose))
            with self.assertRaises(domain.Problem):
                asyncio.run(app.infer(s, key, "access", "test",
                                      dict(s["profile"],preferences={}), purpose="setup"))
            self.assertEqual(domain.month(s)["runs"], 0)
            provider.assert_not_called()

    def test_policy_change_mid_read_stops_before_provider(self):
        key = self.setup_space()
        self.create_case()
        state = vault.load(key)
        state.update(provider="api", model="synthetic")
        case = state["cases"][0]
        agent = domain.pick(state["agents"], case["agent"])

        async def change_policy(*args):
            state["policies"][agent["role"]]["version"] += 1
            return "untrusted request"

        with patch("hushcrew.agents.memory.embedding_scores",return_value=None), patch("hushcrew.web.app.infer") as infer, \
                patch("hushcrew.agents.runtime.execute", side_effect=change_policy) as execute, self.assertRaises(domain.Problem):
            asyncio.run(runtime.perform(state, key, case, agent, "Brief", infer))
        execute.assert_called_once()
        infer.assert_not_called()
        self.assertEqual(vault.load(key)["runs"][0]["status"], "Failed")

    def legacy(self):
        key = self.setup_space()
        case = self.create_case()
        self.post("draft", id=case)
        self.post("task", id=case, owner="Owner", title="Collect record", due="2028-01-01")
        self.post("alertSource", feed="app", enabled=True)
        state = vault.load(key)
        memory.memory_change(state, "remember", dict(id=state["cases"][0]["agent"], text="Local note",
                                                    source=case, scope="All workflows"))
        watch.config(state)["generation"] = "old"
        state["private"]["notifications"] = {"url": "old endpoint"}
        state.pop("boundary")
        for kind in ("cases", "agents", "runs"):
            for record in state[kind]:
                record.pop("spaceId")
        state["cases"][0]["followups"][0].pop("sourceCase")
        note = state["agents"][-1]["lessons"][0]
        note.pop("spaceId")
        note.pop("sourceCase")
        state["agents"][-1]["lessons"].append(dict(note, id=domain.uid(), source="SEC-999"))
        self.post("lock")
        blob = vault.seal(state, key)
        with closing(vault.database()) as db:
            db.execute("UPDATE vault SET payload=? WHERE id=1", (blob,))
        return key, case, blob

    def test_legacy_upgrade_verified_copy_and_quarantine(self):
        key, case, _ = self.legacy()
        self.assertTrue(self.owner.get("/api/state").json()["upgrade"])
        self.post("unlock", status=400, password=self.password)
        state = self.post("unlock", password=self.password, upgrade=True)["state"]
        self.assertEqual(state["boundary"]["branch"], "private")
        self.assertEqual(state["quarantined"], 1)
        self.assertEqual(state["cases"][0]["followups"][0]["sourceCase"], case)
        self.assertEqual([n["sourceCase"] for n in state["agents"][-1]["lessons"]], [case])
        self.assertFalse(watch.running(vault.load(key)))
        self.assertFalse(watch.enabled(vault.load(key)))
        self.assertFalse(watch.authorized(key, "old"))
        self.assertNotIn("notifications", vault.load(key)["private"])
        path, = (self.root / "recovery").glob("manual-*.hcrew")
        recovered = recovery.decode(path.read_bytes(), key)
        self.assertEqual(recovered["boundary"], state["boundary"])
        self.assertEqual(recovered["cases"], state["cases"])
        self.assertEqual(len(recovered["private"]["quarantined"]), 1)
        self.assertFalse(vault.legacy())

    def test_upgrade_failure_and_worker_lock_leave_old_bytes_intact(self):
        key, _, blob = self.legacy()
        with watch.mutex("worker"), self.assertRaises(watch.Busy):
            vault.unlock(self.password, False, allow_upgrade=True)
        with patch("hushcrew.core.recovery.snapshot", side_effect=OSError("full")), self.assertRaises(OSError):
            vault.unlock(self.password, False, allow_upgrade=True)
        with closing(vault.database()) as db:
            self.assertEqual(db.execute("SELECT payload FROM vault").fetchone()[0], blob)
        with self.assertRaises(domain.Problem):
            vault.load(key)
        self.assertFalse(app.session)

    def test_invalid_location_fails_closed(self):
        for branch, department in (("east", ""), ("../west", "soc"), ("private", "owner"), ("West", "soc")):
            with patch.dict(os.environ, HUSHCREW_BRANCH=branch, HUSHCREW_DEPARTMENT=department):
                with self.assertRaises(ValueError):
                    vault.database()
        self.assertFalse((self.root / "workspace.sqlite").exists())
