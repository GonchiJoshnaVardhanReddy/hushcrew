"""Disposable local web workspaces. No model, webhook or external account required."""
from contextlib import contextmanager
import owner_client
import os
import sqlite3
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from hushcrew.web import app
from hushcrew.core import domain
from hushcrew.core import recovery
from hushcrew.access import staff_directory
from hushcrew.core import vault
from hushcrew.operations import watch


class EmployeeSetup:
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
        response = owner_client.submit(client, action, data)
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


class Employees(EmployeeSetup, unittest.TestCase):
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
                       "modelOverride", "modelAccess", "notifications", "connect", "authorizeQueue", "draft", "teamReview"):
            self.post(action, 401, id=self.other)
        self.post("memberRule", 403, grant=self.grant, decision="Approve")
        self.post("memberDisconnect", 403, grant=self.grant)
        for extra in (dict(id=self.other), dict(actor="owner"), dict(role="owner"), dict(grant="x")):
            self.review(400, **extra)
        with patch("hushcrew.web.app.infer", side_effect=AssertionError("model access")), \
                patch("hushcrew.web.app.commands", side_effect=AssertionError("owner dispatch")):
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
        with patch("hushcrew.access.members.time.time", return_value=time.time()+1801):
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


class Directory(EmployeeSetup, unittest.TestCase):
    @contextmanager
    def private(self):
        with patch.dict(os.environ):
            os.environ.pop("HUSHCREW_BRANCH")
            os.environ.pop("HUSHCREW_DEPARTMENT")
            yield

    def setUp(self):
        super().setUp()
        with self.private():
            self.manager = vault.unlock("directory test passphrase", True)

    def manage(self, action, **data):
        with self.private():
            s = vault.load(self.manager)
            staff_directory.administer(s, action, data, vault.header(s, self.manager))
            vault.save(s, self.manager)
            return staff_directory.owner_view(s)[0]["id"]

    def link(self):
        reply = self.admin("requestLink", **self.account)
        self.assertNotIn(reply["linkRequest"], str(reply["state"]))
        account = reply["state"]["teamAccess"]["accounts"][0]
        self.assertEqual(account["directory"], "Pending")
        self.account.update(grant=account["grant"])
        self.grant = account["grant"]
        return reply["linkRequest"]

    def test_approved_link_then_revoke_on_an_open_session(self):
        self.enroll()
        ticket = self.link()
        self.post("memberSync", 401)
        self.post("memberLogin", 400, **self.login)
        self.admin("approveLink", 400, name="not admin", linkRequest=ticket)
        person = self.manage("approveLink", name="Employee 1", linkRequest=ticket)
        self.assertNotIn("Employee 1", str(self.owner.get("/api/state").json()))
        state = self.post("memberLogin", **self.login)["state"]
        self.assertEqual(state["member"]["task"]["title"], "Review this")
        self.assertNotIn("directory", str(state))
        with self.private():
            snapshot = vault.load(self.manager)
            self.assertNotIn("Review this", str(snapshot))
            self.assertNotIn("directory", recovery.offline(snapshot)["private"])
        self.manage("revokePerson", id=person)
        self.review(401)
        self.post("memberLogin", 400, **self.login)
        self.assertTrue(self.employee.get("/api/state").json()["locked"])
        self.admin("assignMember", 400, role="reviewer", target=self.other, **self.account)
        self.admin("requestLink", 400, **self.account)
        with self.assertRaises(domain.Problem):
            self.manage("approveLink", linkRequest=ticket, name="Another")
        self.admin("revokeMember", **self.account)

    def test_pending_account_expiry_tamper_and_cancellation(self):
        self.invite()
        ticket = self.link()
        self.post("memberEnroll", 400, **self.login, invite=self.code)
        for bad in [ticket.replace("|sam.one|", "|other.name|"), ticket.replace("|east|", "|../west|")]:
            with self.assertRaises(domain.Problem):
                self.manage("approveLink", name="Employee 1", linkRequest=bad)
        with patch("hushcrew.access.staff_directory.time.time",return_value=time.time()+1850), self.assertRaises(domain.Problem):
            self.manage("approveLink", name="Employee 1", linkRequest=ticket)
        self.admin("revokeMember", **self.account)
        with self.assertRaises(domain.Problem):
            self.manage("approveLink", name="Employee 1", linkRequest=ticket)

    def test_revoked_invite_cannot_activate_or_be_relinked(self):
        self.invite()
        ticket = self.link()
        person = self.manage("approveLink", name="Employee 2", linkRequest=ticket)
        self.manage("revokePerson", id=person)
        self.post("memberEnroll", 400, invite=self.code, **self.login)
        self.assertIn("invitation", vault.load(self.key)["private"]["members"][0])
        with self.assertRaises(domain.Problem):
            self.manage("approveLink", linkRequest=ticket, name="New person")

    def test_missing_or_changed_directory_holds_access(self):
        self.invite()
        ticket = self.link()
        self.manage("approveLink", name="Employee 3", linkRequest=ticket)
        self.post("memberEnroll", invite=self.code, **self.login)
        db = self.root / "workspace.sqlite"
        copy = self.root / "held.sqlite"
        db.rename(copy)
        self.review(400)
        self.assertFalse(db.exists())
        self.assertEqual(self.owner.get("/api/state").json()["teamAccess"]["accounts"][0]["directory"],
                         "Unavailable")
        with self.private():
            vault.unlock("different private owner", True)
        self.assertTrue(self.employee.get("/api/state").json()["locked"])
        self.post("memberLogin", 400, **self.login)
        self.assertEqual(vault.load(self.key)["private"].get("memberHistory", []), [])

    def test_directory_revocation_serializes_with_branch_decision(self):
        self.invite()
        self.manage("approveLink", name="Staff", linkRequest=self.link())
        row = vault.load(self.key)["private"]["members"][0]
        with staff_directory.access(row) as status:
            self.assertEqual(status, "Linked")
            writer = sqlite3.connect(self.root / "workspace.sqlite", timeout=0)
            try:
                writer.execute("BEGIN IMMEDIATE")
                writer.execute("UPDATE staff_links SET enabled=0")
                with self.assertRaises(sqlite3.OperationalError):
                    writer.commit()
            finally:
                writer.close()
        self.assertEqual(staff_directory.status(row), "Linked")

    def test_disable_sharing_blocks_existing_and_future_grants(self):
        self.enroll()
        code = self.admin("issueReview", case=self.case, name="One-time", hours=1)["code"]
        state = self.admin("restrictSharing", id=self.case)["state"]
        self.assertFalse(state["reviewAccess"])
        self.post("inspectReview", 400, code=code)
        self.assertIsNone(self.post("memberSync")["state"]["member"]["task"])
        self.review(400)
        self.admin("issueReview", 400, case=self.case, name="No", hours=1)
        self.admin("inviteMember", 400, handle="another", role="reviewer", target=self.case)
        self.admin("issueReview", case=self.other, name="Other", hours=1)
        self.admin("draft", id=self.case)
        task = domain.pick(vault.load(self.key)["cases"], self.case)["work"][0]
        self.admin("review", id=self.case, kind="work", item=task["id"], verdict="correct", reason="Review")
        rule = vault.load(self.key)["rules"][0]
        self.admin("inviteMember", 400, handle="teacher", role="learning", target=rule["id"])
