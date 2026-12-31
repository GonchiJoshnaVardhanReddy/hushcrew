"""H1/H2 operator rehearsal. Disposable branches, no provider or delivery calls."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import owner_client
from hushcrew.access import approvals
from hushcrew.agents import verification
from hushcrew.core import recovery, vault
from hushcrew.operations import watch
from hushcrew.web import app


FIXTURE = "recovery-pair-v1"


def rehearse_pair():
    """Replay both permission histories. Retain only fixed labels and counts."""
    if not __debug__:
        raise ValueError("Run with Python assertions enabled.")
    reports = []
    with ExitStack() as stack:
        root = stack.enter_context(TemporaryDirectory())
        stack.enter_context(patch.dict(os.environ, HUSHCREW_DIR=root, HUSHCREW_DEPARTMENT="soc"))
        os.environ.pop("HUSHCREW_GATEWAY", None)
        app.session.clear()
        app.attempts.clear()
        stack.callback(app.session.clear)
        stack.callback(app.attempts.clear)
        provider = stack.enter_context(patch("hushcrew.integrations.providers.complete", side_effect=AssertionError))
        delivery = stack.enter_context(patch("hushcrew.integrations.notifications.deliver", side_effect=AssertionError))
        client = stack.enter_context(TestClient(app.app, base_url=app.BASE,
                                    headers={"Origin": app.BASE, "X-Hushcrew": "1"}))
        password = "fictional recovery rehearsal"

        def post(action, expected=200, **values):
            rev = client.get("/api/state").json().get("rev")
            reply = owner_client.submit(client, action, dict(rev=rev, **values))
            if reply.status_code != expected:
                raise AssertionError(f"{action} returned {reply.status_code} instead of {expected}")
            return reply.json()

        def inspect(code, expected):
            result = client.post("/api/inspectReview", json={"code": code})
            assert result.status_code == expected

        for branch, marker, foreign in (("east", "Sample Amber", "Sample Violet"),
                                        ("west", "Sample Violet", "Sample Amber")):
            os.environ["HUSHCREW_BRANCH"] = branch
            post("unlock", create=True, password=password)
            post("provider", provider="guided")
            post("profile", name="Fixture owner", job="Review", company="Example", business="Sample", focus="Intake")
            case = dict(group="Access review", priority="Normal", owner="Fixture owner", source="Fixture register")
            pending = post("create", **case, title=marker, notes="Date unknown.", auto=False)["case"]
            post("draft", id=pending)
            complete = post("create", **case, title="Dated decision", notes="Approval dated 2026-01-15.",
                            auto=True)["state"]["cases"][0]
            for kind in ("work", "opinions", "messages"):
                post("review", id=complete["id"], kind=kind, item=complete[kind][0]["id"],
                     verdict="correct", reason="Compared to fixture.")
            post("resolve", id=complete["id"], outcome="Verified", signer="Fixture owner",
                 detail="Dated decision", evidence="Fixture register 1")
            post("alertSource", feed="app", enabled=True)
            key = app.session["key"]
            state = vault.load(key)
            event = ("app", "same-event", "sample", marker, "Owner review", "Normal")
            watch.add_queue(state, [event, event])
            vault.save(state, key)
            grant = post("issueReview", case=pending, hours=1, name="Fixture reader")
            inspect(grant["code"], 200)
            before = grant["state"]
            copy = Path(post("backup")["path"]).read_bytes()
            # Restricting sharing would also invalidate the code. Prove revocation alone first.
            grant_id = before["reviewAccess"][0]["id"]
            post("revokeReview", id=grant_id)
            inspect(grant["code"], 400)
            revoked = vault.load(key)
            assert not revoked["private"]["reviews"]
            assert [row["detail"] for row in revoked["log"]
                    if row["action"] == "Read-only case access revoked"] == [grant_id]
            audit = ["review revoked"]
            post("restrictSharing", id=pending)
            post("modelAccess", policy=dict(before["modelAccess"], cases="off"))
            post("lock")
            inspect(grant["code"], 400)
            restarted = post("unlock", create=False, password=password)["state"]
            assert restarted["operations"]["queued"] == 1 and not restarted["operations"]["enabled"]
            assert not restarted["reviewAccess"] and foreign not in json.dumps(restarted)
            post("lock")

            with TemporaryDirectory() as dest, patch.dict(os.environ, HUSHCREW_DIR=dest):
                recovery.incoming().parent.mkdir(parents=True, exist_ok=True)
                recovery.incoming().write_bytes(copy)
                restored = post("unlock", create=True, restore=True, password=password)["state"]
                assert restored["cases"] == before["cases"] and restored["recoveryHold"]
                assert not restored["reviewAccess"] and not restored["operations"]["enabled"]
                assert restored["recoveryMatrix"]["queued"] == 1 and foreign not in json.dumps(restored)
                inspect(grant["code"], 400)
                for action, values in [("exportCase", dict(id=pending, version=0)),
                                       ("issueReview", dict(case=pending, hours=1, name="Fixture reader")),
                                       ("provider", dict(provider="ollama", model="fixture")),
                                       ("alertSource", dict(feed="app", enabled=True)),
                                       ("authorizeQueue", {}), ("teamReview", dict(id=pending))]:
                    post(action, 400, **values)
                old = restored["recoveryMatrix"]["stamp"]
                post("restrictSharing", id=pending)
                post("modelAccess", policy=dict(before["modelAccess"], cases="off"))
                denied = post("reconcileRecovery", 400, stamp=old, confirmed=True)
                assert denied["error"] == approvals.INVALID
                held = vault.load(app.session["key"])
                assert held["recoveryHold"] and not held.get("recoveryDecision")
                assert not any(row["action"] == "Restored access reviewed" for row in held["log"])
                audit.append("stale matrix denied")
                post("lock")
                latest = post("unlock", create=False, password=password)["state"]
                assert latest["recoveryHold"]
                stamp = latest["recoveryMatrix"]["stamp"]
                assert stamp != old
                post("reconcileRecovery", 400, stamp=stamp, confirmed=False)
                checked = post("reconcileRecovery", stamp=stamp, confirmed=True)["state"]
                post("reconcileRecovery", 400, stamp=stamp, confirmed=True)
                post("issueReview", 400, case=pending, hours=1, name="Fixture reader")
                post("exportCase", 400, id=pending, version=0)
                post("exportCase", id=complete["id"], version=0)
                assert checked["recoveryDecision"]["actor"] == checked["boundary"]["owner"]
                assert checked["budgetReview"] and checked["usage"]["runs"] == 0
                assert not checked["operations"]["enabled"] and checked["operations"]["queued"] == 1
                finished, waiting = checked["cases"]
                assert waiting["sharing"] == "Owner" and not waiting.get("signoffs") and len(waiting["work"]) == 1
                assert all(verification.current(finished, r) for r in verification.stages(finished))
                decision, = finished["signoffs"]
                assert decision["sourceKey"] == verification.source_key(finished)
                assert decision["reviewRecords"] == [r["id"] for r in verification.stages(finished)]
                assert decision["actor"] == checked["boundary"]["owner"] and finished["state"] == "Verified"
                saved = vault.load(app.session["key"])
                queue = watch.config(saved)["queue"]
                assert not list(watch.approved_entries(saved, queue)) and queue[0]["pendingConsent"]
                assert not watch.enabled(saved) and not watch.running(saved)
                approved = saved["recoveryDecision"]
                assert approved["actor"] == saved["boundary"]["owner"]
                assert all(approved[k] == latest["recoveryMatrix"][k] for k in ("cases", "queued", "stamp"))
                assert [row["detail"] for row in saved["log"] if row["action"] == "Restored access reviewed"] == [
                    f"{len(saved['cases'])} cases · {len(queue)} queued · {stamp}"]
                audit.append("owner confirmed")
                post("lock")
                reports.append(dict(branch=branch, cases=len(saved["cases"]), signed=len(finished["signoffs"]),
                                    unresolved=sum(c["state"] != "Verified" for c in saved["cases"]),
                                    held=len(queue), grants=len(checked["reviewAccess"]),
                                    permissions=[[c["protection"], c.get("sharing","Delegatable")] for c in saved["cases"]],
                                    audit=audit,
                                    checkpointChecks=len(verification.stages(finished)),
                                    modelCalls=provider.await_count, deliveries=delivery.await_count))
        provider.assert_not_called()
        delivery.assert_not_called()
    return dict(fixture=FIXTURE, branches=reports, independentReview="pending", pilotApproved=False)


class RecoveryAcceptance(unittest.TestCase):
    def test_revocation_restore_and_repeated_redacted_replay(self):
        first = rehearse_pair()
        self.assertEqual(first, rehearse_pair())
        self.assertEqual(len(first["branches"]), 2)
        self.assertFalse(first["pilotApproved"])
        for value in ("Sample Amber", "Sample Violet", "Fixture owner", "fixture register", "passphrase"):
            self.assertNotIn(value.lower(), json.dumps(first).lower())
