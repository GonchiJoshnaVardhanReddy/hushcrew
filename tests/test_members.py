"""Disposable local web workspaces. No model, webhook or external account required."""
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import app
import domain
import recovery
import vault
import watch


class Employees(unittest.TestCase):
    owner_password = "workspace sample owner"
    login = dict(handle="sam.one", password="example long test passphrase")

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HUSHCREW_DIR=str(self.root),
                                     HUSHCREW_BRANCH="east", HUSHCREW_DEPARTMENT="soc"))
        app.session.clear()
        app.attempts.clear()
        self.addCleanup(app.session.clear)
        self.owner, self.employee = self.client(), self.client()
        self.admin("unlock", password=self.owner_password, create=True)
        self.key = app.session["key"]
        self.admin("provider", provider="guided")
        self.admin("profile", name="Admin", job="SOC", company="PrivateCo", business="X", focus="Intake")
        self.case = self.create("Review this")
        self.other = self.create("Excluded title")

    def client(self):
        return self.enterContext(TestClient(app.app, base_url=app.BASE,
                                            headers={"Origin": app.BASE, "X-Hushcrew": "1"}))

    def request(self, client, action, status, data):
        response = client.post("/api/" + action, json=data)
        self.assertEqual(response.status_code, status, (action, response.text[:160]))
        return response.json()

    def admin(self, action, status=200, **data):
        return self.request(self.owner, action, status, dict(rev=vault.load(self.key)["rev"]
                            if action != "unlock" else None) | data)

    def post(self, action, status=200, **data):
        return self.request(self.employee, action, status, data)

    def create(self, title):
        return self.admin("create", title=title, group="Access review", priority="High", owner="PrivateCo",
                          notes=title + " private evidence", source="Records", auto=False)["case"]

    def invite(self, role="reviewer", target=None):
        result = self.admin("inviteMember", handle=self.login["handle"], role=role, target=target or self.case)
        row = result["state"]["teamAccess"]["accounts"][0]
        self.grant = row["grant"]
        self.account = dict(id=row["id"], grant=self.grant)
        self.code = result["invite"]
        return result["state"]

    def enroll(self, role="reviewer", target=None):
        self.invite(role, target)
        return self.post("memberEnroll", invite=self.code, **self.login)["state"]

    def review(self, status=200, **extra):
        return self.post("memberReview", status, **(dict(grant=self.grant, decision="Reviewed",
                                                        note="Reviewed by team") | extra))

    def test_member_only_gets_one_projection_and_no_owner_api(self):
        view = self.enroll()
        self.assertEqual(set(view), {"member"})
        self.assertEqual(view, self.employee.get("/api/state").json())
        self.assertEqual(view, self.post("memberSync")["state"])
        self.assertEqual(view["member"]["task"]["title"], "Review this")
        for private in ("Excluded", "PrivateCo", "agent", "revision", "usage", "memory", self.other):
            self.assertNotIn(private, str(view))
        self.assertEqual(self.employee.get("/api/live").status_code, 401)
        for action in ("lock", "revokeMember", "assignMember", "inviteMember", "teamDesk", "approveRule",
                       "backup", "syncWatch", "configure", "review", "remember", "pollAlerts", "scheduleReview",
                       "modelOverride", "notifications", "connect", "authorizeQueue", "draft", "teamReview"):
            self.post(action, 401, id=self.other)
        self.post("memberRule", 403, grant=self.grant, decision="Approve")
        self.post("memberDisconnect", 403, grant=self.grant)
        for extra in (dict(id=self.other), dict(actor="owner"), dict(role="owner"), dict(grant="x")):
            self.review(400, **extra)
        with patch("app.infer", side_effect=AssertionError("model access")), \
                patch("app.commands", side_effect=AssertionError("owner dispatch")):
            result = self.review()
        self.assertTrue(result["state"]["member"]["completed"])
        self.assertIsNone(result["state"]["member"]["task"])
        self.review(400)
        state = self.owner.get("/api/state").json()
        receipts = state["teamAccess"]["history"]
        self.assertEqual(len(receipts), 1)
        self.assertEqual((receipts[0]["member"], receipts[0]["target"]), (self.account["id"], self.case))
        self.assertNotIn("Reviewed by team", str(state["agents"]) + str(state["cases"]))
        self.assertNotIn("verifier", str(state))
        self.assertNotIn(self.login["password"], str(vault.load(self.key)))

    def test_invitation_is_single_use_and_throttled(self):
        owner = self.invite()
        self.assertNotIn(self.code, str(owner) + str(vault.load(self.key)))
        self.assertNotIn(self.code.encode(), (vault.workspace_dir() / "workspace.sqlite").read_bytes())
        self.admin("inviteMember", 400, handle="sam.ONE", role="reviewer", target=self.case)
        self.admin("inviteMember", 400, handle="joe", role="owner", target=self.case)
        self.post("memberEnroll", 400, handle="sam.one", password="short", invite=self.code)
        self.post("memberEnroll", 400, invite="no", **self.login)
        self.post("memberEnroll", invite=self.code, **self.login)
        self.post("memberLogout")
        self.post("memberEnroll", 400, invite=self.code, **self.login)
        for _ in range(5):
            self.post("memberLogin", 400, handle="sam.one", password="incorrect details")
        self.post("memberLogin", 429, **self.login)
        self.assertFalse(self.owner.get("/api/state").json().get("locked"))

    def test_expired_invite_and_wrong_location(self):
        self.invite()
        with patch("members.time.time", return_value=time.time()+1801):
            self.post("memberEnroll", 400, invite=self.code, **self.login)
        self.post("memberEnroll", invite=self.code, **self.login)
        with patch.dict(os.environ, HUSHCREW_BRANCH="west"):
            self.assertTrue(self.employee.get("/api/state").json()["locked"])
            self.post("memberLogin", 401, **self.login)
        self.review(401)

    def test_revoke_cuts_off_reads_writes_and_reused_name(self):
        self.enroll()
        original = self.account
        self.admin("revokeMember", rev=-1, **original)
        self.review(401)
        self.assertTrue(self.employee.get("/api/state").json()["locked"])
        self.post("memberLogin", 400, **self.login)
        self.enroll()
        self.assertNotEqual(self.account["id"], original["id"])
        self.admin("revokeMember", 400, **original)
        self.review(400, grant=original["grant"])
        self.review()

    def test_evidence_change_and_reassignment(self):
        self.enroll()
        self.admin("amend", id=self.case, note="Changed private text", owner="New owner")
        result = self.post("memberSync")
        self.assertIsNone(result["state"]["member"]["task"])
        self.assertNotIn("Changed private", str(result))
        self.review(400)
        self.admin("assignMember", role="reviewer", target=self.other, **self.account)
        self.post("memberSync", 401)
        self.review(401)
        new = self.post("memberLogin", **self.login)["state"]["member"]
        self.assertEqual(new["task"]["title"], "Excluded title")
        self.admin("revokeMember", 400, **self.account)
        self.review(400)
        self.review(grant=new["grant"])

    def test_session_timeout_handoff_owner_lock_and_relogin(self):
        self.invite()
        self.admin("teamDesk")
        self.assertTrue(self.owner.get("/api/state").json()["locked"])
        self.admin("backup", 401)
        self.post("memberEnroll", **self.login, invite=self.code)
        ticket = next(iter(app.session["employees"].values()))
        lease = (ticket["idle"], app.session["until"])
        self.post("memberSync")
        self.assertEqual(lease, (ticket["idle"], app.session["until"]))
        ticket["idle"] = time.monotonic()-1
        self.review(401)
        self.post("memberLogin", **self.login)
        other = self.client()
        self.request(other, "memberLogin", 200, self.login)
        self.review(401)
        self.admin("unlock", password=self.owner_password)
        self.request(other, "memberSync", 401, {})
        self.post("memberLogin", **self.login)
        self.admin("lock")
        self.review(401)
        self.post("memberLogin", 401, **self.login)

    def test_absolute_deadline_and_owner_session_expiry(self):
        self.enroll()
        ticket = next(iter(app.session["employees"].values()))
        ticket["end"] = time.monotonic()-1
        self.post("memberSync", 401)
        self.post("memberLogin", 400, role="owner", **self.login)
        self.post("memberLogin", **self.login)
        app.session["until"] = time.monotonic()-1
        self.post("memberSync", 401)
        self.assertFalse(app.session)
        self.assertTrue(self.owner.get("/api/state").json()["locked"])

    def test_cancel_before_enrollment_and_repeat_login(self):
        self.invite()
        old_code = self.code
        self.admin("revokeMember", **self.account)
        self.invite()
        self.post("memberEnroll", 400, invite=old_code, **self.login)
        self.post("memberEnroll", invite=self.code, **self.login)
        self.post("memberLogout")
        self.assertTrue(self.employee.get("/api/state").json()["locked"])
        self.post("memberLogin", **self.login)
        self.admin("revokeMember", **self.account)
        self.assertFalse(app.session["employees"])
        self.post("memberSync", 401)

    def test_only_exact_procedure_can_be_approved_once(self):
        self.admin("draft", id=self.case)
        item = domain.pick(vault.load(self.key)["cases"], self.case)["work"][0]
        self.admin("review", id=self.case, item=item["id"], kind="work", verdict="correct", reason="Hidden reason")
        rule = vault.load(self.key)["rules"][0]
        task = self.enroll("learning", rule["id"])["member"]["task"]
        self.assertNotIn("Hidden reason", str(task))
        self.post("memberRule", 400, grant=self.grant, decision="Approve", text="arbitrary")
        s = vault.load(self.key)
        s["rules"][0]["proposal"] = "Updated suggestion"
        vault.save(s, self.key)
        self.post("memberRule", 400, grant=self.grant, decision="Approve")
        self.admin("assignMember", role="learning", target=rule["id"], **self.account)
        grant = self.post("memberLogin", **self.login)["state"]["member"]["grant"]
        self.post("memberRule", grant=grant, decision="Approve")
        self.post("memberRule", 400, grant=grant, decision="Reject")
        current = vault.load(self.key)["rules"][0]
        self.assertEqual((current["state"], current["text"], current["approvedBy"]),
                         ("Active", "Updated suggestion", "sam.one"))

    def test_delivery_disconnect_is_bound_to_connection(self):
        url = "https://hooks.slack.com/services/Example/Example/Example"
        self.admin("notifications", enabled=True, url=url)
        state = self.enroll("delivery", "slack")
        self.assertNotIn(url, str(state))
        self.post("memberDisconnect", 400, grant=self.grant, url=url)
        self.admin("notifications", enabled=True, url=url)
        self.post("memberDisconnect", 400, grant=self.grant)
        self.admin("assignMember", role="delivery", target="slack", **self.account)
        grant = self.post("memberLogin", **self.login)["state"]["member"]["grant"]
        self.post("memberDisconnect", grant=grant)
        self.assertNotIn("notifications", vault.load(self.key)["private"])

    def test_export_drops_accounts_keeps_decisions_and_fails_closed_on_bad_scope(self):
        self.enroll()
        with watch.mutex("writer"):
            self.review(400)
        self.review()
        original = vault.load(self.key)
        original["private"]["members"][0]["spaceId"] = "wrong"
        with self.assertRaises(domain.Problem):
            vault.save(original, self.key)
        export = recovery.snapshot(self.key).read_bytes()
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, HUSHCREW_DIR=folder):
            vault.workspace_dir().mkdir(parents=True)
            recovery.incoming().write_bytes(export)
            private = vault.load(recovery.restore(self.owner_password))["private"]
            self.assertNotIn("members", private)
            self.assertEqual(private["memberHistory"][0]["member"], self.account["id"])
            self.assertTrue(self.employee.get("/api/state").json()["locked"])
            self.admin("unlock", password=self.owner_password)
            self.post("memberLogin", 400, **self.login)
