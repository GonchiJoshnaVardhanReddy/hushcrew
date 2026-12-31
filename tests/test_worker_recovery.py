"""B2, C4, D2 and H1. Disposable owner sessions, fake sources and interrupted writes."""
import asyncio
import os
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

import httpx

import owner_client
import test_controls
import test_watch
from hushcrew.access import approvals, gateway
from hushcrew.agents import runtime, verification
from hushcrew.core import domain, recovery, vault
from hushcrew.integrations import alerts
from hushcrew.operations import watch
from hushcrew.web import app


def record(source, number):
    return (source, f"token-{number}", f"event-{number}", "Fictional title", "Fixture detail", "Normal")


class WorkerRecovery(unittest.TestCase):
    setUp = test_watch.Watch.setUp
    post = test_watch.Watch.post
    load = test_watch.Watch.load
    cycle = test_watch.Watch.cycle
    event = test_watch.Watch.event

    def test_reconnect_and_confirmation_release_only_matching_records(self):
        s = self.load()
        sources = ("app", "grafana", "alertmanager")
        for kind in sources[1:]:
            alerts.connect(s, dict(feed=kind, enabled=True))
        watch.add_queue(s, [record(kind, i) for i, kind in enumerate(sources)])
        vault.save(s, self.key)
        for kind in sources[:2]:
            self.post("alertSource", feed=kind, enabled=False)
        self.post("authorizeQueue", expected=400)
        state = self.post("alertSource", feed="app", enabled=True)["state"]
        op = state["operations"]
        self.assertEqual((op["awaitingConsent"], op["matchingQueued"], op["matchingSources"]),
                         (2, 1, {"Custom app": 1}))
        self.assertEqual(watch.queue_metrics(self.load(), time.time())["suspended"], 2)
        data = {"rev": state["rev"]}
        challenge = self.client.post("/api/authorizeQueue", json=data)
        self.assertEqual(challenge.status_code, 428)
        self.assertIn("1 of 2 pending", challenge.text)
        self.assertIn("Custom app", challenge.text)
        for field in ("Fictional title", "Fixture detail", "token-", "event-"):
            self.assertNotIn(field, challenge.text)
        headers = {"X-Hushcrew-Approval": challenge.json()["approval"]}
        self.assertEqual(self.client.post("/api/authorizeQueue", json=data, headers=headers).status_code, 200)
        self.assertEqual(self.client.post("/api/authorizeQueue", json=data, headers=headers).status_code, 400)
        for _ in range(3):
            self.cycle()
        s = self.load()
        self.assertEqual({c["feed"] for c in s["cases"]}, {"app", "alertmanager"})
        self.assertEqual([r["row"][0] for r in watch.config(s)["queue"]], ["grafana"])
        self.assertEqual(watch.describe(s)["matchingQueued"], 0)

    def test_older_or_changed_budget_and_role_policy_need_new_consent(self):
        s = self.load()
        watch.add_queue(s, [record("app", 1)])
        row, = watch.config(s)["queue"]
        for change in (lambda: row.pop("queuePolicy"), lambda: s.update(limit=20),
                       lambda: s["policies"]["chief"].update(version=99)):
            change()
            self.assertEqual(watch.consent_summary(s)["matchingQueued"], 1)
            self.assertFalse(list(watch.approved_entries(s, [row])))
            with patch.object(gateway, "owner", return_value=False), self.assertRaises(domain.Problem):
                watch.authorize_queue(s)
            watch.authorize_queue(s)
            self.assertEqual(list(watch.approved_entries(s, [row])), [row])
        row.pop("protection")
        self.assertFalse(list(watch.approved_entries(s, [row])))

    def test_confirmation_rejects_same_count_substitution_and_replay(self):
        s = self.load()
        watch.add_queue(s, [record("app", 1)])
        row, = watch.config(s)["queue"]
        row["pendingConsent"] = True
        session = {}
        data = {"rev": s["rev"]}
        token = approvals.check(session, s, "authorizeQueue", data, None)["approval"]
        for detail in ("Different record", "Fixture detail"):
            row["row"][4] = detail
            with self.assertRaises(domain.Problem):
                approvals.check(session, s, "authorizeQueue", data, token)
        self.assertTrue(row["pendingConsent"])

    def setup_model(self):
        s = self.load()
        s.update(provider="api", model="fixture", allocation=dict(enabled=True, perCall=4, cents=200, jobLimit=3))
        alerts.connect(s, dict(feed="app", enabled=True))
        vault.save(s, self.key)
        self.enterContext(patch("hushcrew.agents.memory.embedding_scores", return_value=None))

    def test_utc_rollover_holds_both_a_retry_and_a_waiting_record(self):
        self.setup_model()
        self.event("first", "High")
        self.event("second", "Low")
        with patch("hushcrew.integrations.providers.complete", side_effect=TimeoutError()) as model:
            with patch.object(watch, "now", return_value="2031-03-31T23:59:59+00:00"):
                self.cycle()
            s = self.load()
            s["cases"][0]["watchJob"]["next"] = 0
            vault.save(s, self.key)
            with patch.object(watch, "now", return_value="2031-04-01T00:00:00+00:00"):
                self.cycle()
            with patch.object(watch, "now", return_value="2031-03-31T23:59:59+00:00"):
                self.cycle()
            self.assertEqual(model.await_count, 1)
        s = self.load()
        self.assertIn("authorization changed", s["cases"][0]["watchJob"]["holdReason"])
        self.assertTrue(watch.config(s)["queue"][0]["pendingConsent"])

    def test_stop_holds_incomplete_case_and_waiting_alert_across_restart(self):
        self.event("first", "High")
        self.event("waiting", "Low")
        with patch.object(app, "case_action", side_effect=TimeoutError()):
            self.cycle()
        state = self.post("background", enabled=False)["state"]
        case, = state["cases"]
        self.assertTrue(case["watchJob"]["held"])
        self.assertIn("resume the team review", state["verification"][case["id"]]["blockers"][0])
        self.assertEqual(state["operations"]["matchingQueued"], 1)
        self.assertNotIn("principal", watch.config(self.load()))
        self.assertFalse(self.cycle())
        with patch.object(watch, "spawn"):
            self.post("background", enabled=True)
        self.generation = watch.config(self.load())["generation"]
        self.cycle()
        self.assertEqual(len(self.load()["cases"]), 1)
        self.post("authorizeQueue")
        self.cycle()
        self.assertEqual(len(self.load()["cases"]), 2)
        self.assertEqual(watch.held_cases(self.load()), [case["id"]])
        self.post("teamReview", id=case["id"])
        self.assertFalse(watch.held_cases(self.load()))
        self.assertFalse(any(c.get("signoffs") for c in self.load()["cases"]))

    def test_assignment_and_partial_review_recover_once_after_two_interruptions(self):
        path = self.event("one")
        with patch.object(watch, "run_job", side_effect=asyncio.CancelledError()), \
                self.assertRaises(asyncio.CancelledError):
            self.cycle()
        path.unlink()
        self.assertFalse(self.load()["cases"])
        self.assertEqual(len(watch.config(self.load())["queue"]), 1)
        perform = runtime.perform

        async def interrupt_chief(s, key, c, agent, kind, *args, **kwargs):
            if kind == "Chief handoff":
                raise asyncio.CancelledError()
            return await perform(s, key, c, agent, kind, *args, **kwargs)

        with patch.object(runtime, "perform", side_effect=interrupt_chief), \
                self.assertRaises(asyncio.CancelledError):
            self.cycle()
        s = self.load()
        case, = s["cases"]
        self.assertFalse(watch.config(s)["queue"])
        groups = ("decisions", "work", "opinions", "messages", "followups")
        self.assertEqual([len(case[k]) for k in groups], [1, 1, 1, 0, 2])
        ids = [r["id"] for r in verification.stages(case)[:2]]
        case["watchJob"]["next"] = 0
        vault.save(s, self.key)
        self.cycle()
        self.cycle()
        recovered, = self.load()["cases"]
        self.assertEqual([r["id"] for r in verification.stages(recovered)[:2]], ids)
        self.assertEqual([len(recovered[k]) for k in groups], [1, 1, 1, 1, 2])
        self.assertEqual(recovered["automation"], "Ready for human review")
        self.assertFalse(recovered.get("signoffs"))

    def test_interrupted_request_is_durable_even_before_the_retry_is_due(self):
        self.setup_model()
        self.event("interrupted")
        with patch("hushcrew.integrations.providers.complete", side_effect=asyncio.CancelledError()) as model:
            with self.assertRaises(asyncio.CancelledError):
                self.cycle()
            s = self.load()
            self.assertTrue(s.get("reviewReservation"))
            self.assertTrue(any(run["status"] == "Running" for run in s["runs"]))
            s["cases"][0]["watchJob"]["next"] = time.time() + 3600
            vault.save(s, self.key)
            self.cycle()
            s = self.load()
            self.assertNotIn("reviewReservation", s)
            self.assertEqual(sum(run["status"] == "Interrupted" for run in s["runs"]), 1)
            s["cases"][0]["watchJob"]["next"] = 0
            vault.save(s, self.key)
            self.cycle()
            self.assertEqual(model.await_count, 1)
        s = self.load()
        case, = s["cases"]
        self.assertTrue(case["watchJob"]["held"])
        self.assertEqual(case["watchJob"]["reservedCalls"], 1)
        usage = domain.month(s)
        self.assertEqual((usage["runs"], usage["allocatedCents"], usage["unknownCharges"]), (1, 4, 1))
        self.assertFalse(case["work"])

    def test_idle_dispatch_persists_duplicate_cleanup(self):
        s = self.load()
        watch.add_queue(s, [record("app", 1)])
        row, = watch.config(s)["queue"]
        vault.save(s, self.key)
        self.cycle()
        s = self.load()
        watch.config(s)["queue"].append(row)
        vault.save(s, self.key)
        self.assertFalse(asyncio.run(watch.dispatch(s, self.key, time.time())))
        self.assertFalse(watch.config(self.load())["queue"])
        self.assertEqual(len(self.load()["cases"]), 1)

    def test_restore_needs_idle_workspace_and_current_record_set(self):
        s = self.load()
        watch.add_queue(s, [record("app", 1)])
        watch.config(s)["queue"][0]["principal"] = {"login": "old-owner"}
        s["reviewReservation"] = {"id": "old-reservation"}
        vault.save(s, self.key)
        data = recovery.snapshot(self.key).read_bytes()
        copy = recovery.decode(data, self.key)
        self.assertNotIn("old-owner", str(copy))
        self.assertNotIn("old-reservation", str(copy))
        self.assertIn("old-owner", str(self.load()))
        with TemporaryDirectory() as dest, patch.dict(os.environ, HUSHCREW_DIR=dest):
            recovery.incoming().write_bytes(data)
            for name in ("supervisor", "worker", "writer"):
                with watch.mutex(name), self.assertRaises(watch.Busy):
                    recovery.restore(self.password)
                self.assertFalse(vault.exists())
            key = recovery.restore(self.password)
            s = vault.load(key)
            original = recovery.matrix(s)
            decision = dict(rev=s["rev"], stamp=original["stamp"], confirmed=True)
            with self.assertRaises(domain.Problem):
                alerts.connect(s, dict(feed="app", enabled=True))
            with self.assertRaises(domain.Problem):
                recovery.reconcile(s, dict(decision, rev=s["rev"] + 1))
            with patch.object(gateway, "owner", return_value=False), self.assertRaises(domain.Problem):
                recovery.reconcile(s, decision)
            row, = watch.config(s)["queue"]
            row["row"][4] = "Updated fixture"
            self.assertNotEqual(recovery.matrix(s)["stamp"], original["stamp"])
            with self.assertRaises(domain.Problem):
                recovery.reconcile(s, decision)
            self.assertTrue(s["recoveryHold"])
            self.assertNotIn("Updated fixture", str(recovery.matrix(s)))
            s = vault.load(key)
            recovery.reconcile(s, decision)
            self.assertFalse(watch.enabled(s))
            self.assertTrue(watch.config(s)["queue"][0]["pendingConsent"])

    def test_stop_between_mock_pages_discards_the_collection(self):
        s = self.load()
        watch.config(s)["pager"] = dict(service="TEST", token="example", region="US", binding=alerts.binding(s))
        vault.save(s, self.key)
        requests = []

        def receive(request):
            requests.append(request.url.params["offset"])
            watch.control(self.load(), self.key, {"enabled": False})
            return httpx.Response(200, json={"more": True, "incidents": [
                dict(id="one", title="Fictional title", created_at=domain.now(), status="triggered",
                     urgency="high", service={"id": "TEST"})]})

        client = httpx.AsyncClient
        with patch.object(watch.httpx, "AsyncClient",
                          side_effect=lambda **opts: client(**dict(opts, transport=httpx.MockTransport(receive)))):
            self.assertFalse(self.cycle())
        self.assertEqual(requests, ["0"])
        self.assertFalse(self.load()["cases"])
        self.assertFalse(watch.config(self.load()).get("queue"))


class SignedWorker(unittest.TestCase):
    setUp = test_controls.Identity.setUp
    create = test_controls.Identity.create
    headers = test_controls.Identity.headers
    sync = test_controls.Identity.sync

    def post(self, action, expected=200, **data):
        version = self.cfg["subjects"]["o"]["version"]
        data["rev"] = vault.load(app.session["key"])["rev"]
        response = owner_client.submit(self.client, action, data, self.headers(version=version))
        self.assertEqual(response.status_code, expected, response.text[:120])
        return response.json()

    def start_worker(self, model=False):
        self.create()
        if model:
            with patch("hushcrew.integrations.providers.models", return_value=[dict(id="fixture")]):
                self.post("provider", provider="api", model="fixture", apiKey="fictional-key")
        else:
            self.post("provider", provider="guided")
        self.post("profile", name="Example", job="Review", company="Example", business="Test", focus="Audit")
        self.post("alertSource", feed="app", enabled=True)
        with patch.object(watch, "spawn"):
            self.post("background", enabled=True)
        key = app.session["key"]
        s = vault.load(key)
        token = gateway.identity.set(app.session["principal"])
        try:
            watch.add_queue(s, [record("app", 1)])
        finally:
            gateway.identity.reset(token)
        vault.save(s, key)
        return key, watch.config(s)["generation"]

    def test_mid_call_revocation_discards_reply_and_stops_remaining_work(self):
        key, generation = self.start_worker(model=True)

        def revoke(*_):
            self.cfg["subjects"]["o"]["version"] += 1
            self.sync()
            return "Fixture reply received after revocation", 1

        with patch("hushcrew.agents.memory.embedding_scores", return_value=None), \
                patch("hushcrew.integrations.providers.complete", side_effect=revoke) as model:
            self.assertFalse(asyncio.run(watch.cycle(key, generation, drain=True)))
            self.assertFalse(asyncio.run(watch.cycle(key, generation)))
            self.assertEqual(model.await_count, 1)
        s = vault.load(key)
        case, = s["cases"]
        self.assertTrue(case["watchJob"]["held"])
        self.assertFalse(case["work"] or case["opinions"] or case["messages"])
        self.assertNotIn("Fixture reply received", str(s))
        self.assertEqual(domain.month(s)["runs"], 1)
        self.assertFalse(watch.running(s))

    def test_rotated_grant_needs_signed_owner_source_and_queue_reapproval(self):
        key, old = self.start_worker()
        with patch.dict(os.environ), patch.object(sys, "argv", ["watch.py", "--enable"]), \
                patch.object(watch, "getpass", return_value="disposable test passphrase"):
            os.environ.pop("CREDENTIALS_DIRECTORY", None)
            with self.assertRaises(domain.Problem):
                asyncio.run(watch.main())
        self.assertEqual(watch.config(vault.load(key))["generation"], old)
        self.cfg["subjects"]["o"]["version"] += 1
        self.sync()
        self.assertFalse(asyncio.run(watch.cycle(key, old)))
        reply = self.post("unlock", create=False, password="disposable test passphrase")
        self.assertFalse(reply["state"]["alertSources"][0]["enabled"])
        self.assertEqual(reply["state"]["operations"]["matchingQueued"], 0)
        self.post("authorizeQueue", expected=400)
        self.post("alertSource", feed="app", enabled=True)
        with patch.object(watch, "spawn"):
            self.post("background", enabled=True)
        generation = watch.config(vault.load(key))["generation"]
        self.assertTrue(asyncio.run(watch.cycle(key, generation)))
        self.assertFalse(vault.load(key)["cases"])
        self.post("authorizeQueue")
        self.assertTrue(asyncio.run(watch.cycle(key, generation)))
        case, = vault.load(key)["cases"]
        self.assertEqual(case["watchJob"]["principal"]["version"], 2)
        self.assertFalse(case.get("signoffs"))
