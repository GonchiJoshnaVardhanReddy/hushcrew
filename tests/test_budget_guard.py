"""G1 defensive budget regression tests. Model calls are mocked."""
from concurrent.futures import ThreadPoolExecutor
import os
from threading import Barrier
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx
import test_workspace
import test_watch
from hushcrew.core import domain, recovery, vault
from hushcrew.integrations import alerts
from hushcrew.operations import watch
from hushcrew.web import app


class BudgetGuard(unittest.TestCase):
    setUp = test_workspace.Workspace.setUp
    post = test_workspace.Workspace.post
    create = test_workspace.Workspace.create
    connect_model = test_workspace.Workspace.connect_model
    finish_profile = test_workspace.Workspace.finish_profile

    def test_timeout_reservation_survives_restart_and_blocks_retry(self):
        self.connect_model()
        cid = self.create(auto=False)
        self.post("limits", limit=10, caps=self.state["caps"],
                  allocation=dict(enabled=True, cents=5, perCall=5))
        with patch("hushcrew.integrations.providers.complete",
                   side_effect=httpx.ReadTimeout("synthetic")) as provider:
            self.post("draft", id=cid, expect=400)
            provider.assert_called_once()
        self.post("lock")
        self.post("unlock", password="test passphrase", create=False)
        usage = self.state["usage"]
        self.assertEqual(usage["runs"], 1)
        self.assertEqual(usage["allocatedCents"], 5)
        self.assertEqual(usage["tokens"], 0)  # Reported tokens, NOT actual cost.
        self.assertEqual((usage["unknownCharges"], usage["unestimated"]), (1, 1))
        self.assertIsNone(usage.get("actualCents"))
        receipt = next(e["receipt"] for e in self.state["log"] if "receipt" in e)
        self.assertEqual((receipt["status"], receipt["tokens"]), ("Unconfirmed", None))
        self.assertFalse(self.state["cases"][0]["work"])
        with patch("hushcrew.integrations.providers.complete") as provider:
            self.post("draft", id=cid, expect=400)
            provider.assert_not_called()
        self.assertEqual(self.state["usage"], usage)

    def test_writer_lock_and_stale_snapshot_cannot_overwrite_reservation(self):
        self.connect_model()
        cid = self.create(auto=False)
        self.post("limits", limit=1, caps=self.state["caps"],
                  allocation=dict(enabled=True, cents=5, perCall=5))
        key = app.session["key"]
        stale = vault.load(key)
        with watch.mutex("writer"):
            with patch("hushcrew.integrations.providers.complete") as provider:
                self.post("draft", id=cid, expect=400)
                provider.assert_not_called()
        with patch("hushcrew.integrations.providers.complete",
                   return_value=("Review [E1]", 1)) as provider:
            self.post("draft", id=cid)
            provider.assert_called_once()
            self.post("draft", id=cid, expect=400)
            self.assertEqual(provider.call_count, 1)
        with self.assertRaises(domain.Problem):
            vault.save(stale, key)
        usage = domain.month(vault.load(key))
        self.assertEqual((usage["runs"], usage["allocatedCents"]), (1, 5))

    def test_zero_role_or_workspace_cap_blocks_before_provider_call(self):
        self.connect_model()
        cid = self.create(auto=False)
        role = domain.pick(self.state["agents"], self.state["cases"][0]["agent"])["role"]
        caps = dict(self.state["caps"])
        with patch("hushcrew.integrations.providers.complete") as provider:
            self.post("limits", limit=10, caps={**caps, role: 0})
            self.post("draft", id=cid, expect=400)
            self.post("limits", limit=0, caps=caps)
            self.post("draft", id=cid, expect=400)
            provider.assert_not_called()
        self.assertEqual(self.state["usage"]["runs"], 0)

    def test_manual_and_automatic_jobs_require_the_complete_remaining_allowance(self):
        self.connect_model()
        cid = self.create(auto=False)
        caps = self.state["caps"]
        with patch("hushcrew.integrations.providers.complete") as provider, \
                patch("hushcrew.agents.runtime.execute") as read:
            for limit, maximum, cents in [(2, 3, 15), (3, 2, 15), (3, 3, 14)]:
                self.post("limits", limit=limit, caps=caps,
                          allocation=dict(enabled=True, perCall=5, cents=cents, jobLimit=maximum))
                self.post("teamReview", id=cid, expect=400)
                self.assertFalse(domain.pick(self.state["cases"], cid)["work"])
            self.create(auto=True)
            self.assertEqual(self.state["cases"][0]["automation"], "Paused")
            provider.assert_not_called()
            read.assert_not_called()
        self.assertEqual(self.state["usage"]["runs"], 0)

    def test_concurrent_owner_requests_cannot_share_the_last_reservation(self):
        self.connect_model()
        cases = [self.create(auto=False) for _ in range(2)]
        self.post("limits", limit=1, caps=self.state["caps"], allocation=dict(enabled=True, cents=5, perCall=5))
        gate = Barrier(2)
        def submit(cid):
            gate.wait(timeout=10)
            return self.client.post("/api/draft", json=dict(rev=self.state["rev"], id=cid)).status_code
        with patch("hushcrew.integrations.providers.complete", return_value=("Review [E1]", 1)) as provider, \
                ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(submit, cases)), [200, 400])
            provider.assert_awaited_once()
        saved = vault.load(app.session["key"])
        self.assertEqual(sum(len(c["work"]) for c in saved["cases"]), 1)
        self.assertEqual(domain.month(saved)["allocatedCents"], 5)

    def test_whole_job_is_reserved_and_retry_only_books_the_remaining_step(self):
        self.connect_model()
        cid = self.create(auto=False)
        self.post("limits", limit=4, caps=self.state["caps"],
                  allocation=dict(enabled=True, cents=20, perCall=5, estimate=2, jobLimit=3))
        observations = []
        async def complete(adapter, instructions, payload):
            saved = vault.load(app.session["key"])
            job = saved["reviewReservation"]
            observations.append((job["maximumCents"], job["remaining"], domain.month(saved)["allocatedCents"]))
            if len(observations) == 3:
                raise httpx.ReadTimeout("fictional")
            return "Review [E1]", 3
        with patch("hushcrew.integrations.providers.complete", side_effect=complete):
            self.post("teamReview", id=cid, expect=400)
            self.post("teamReview", id=cid)
        self.assertEqual(observations, [(15, ["policy", "chief"], 5), (15, ["chief"], 10),
                                        (15, [], 15), (5, [], 20)])
        usage = self.state["usage"]
        self.assertEqual((usage["estimatedCents"], usage["allocatedCents"], usage["unknownCharges"]),
                         (8, 20, 4))
        self.assertNotIn("reviewReservation", self.state)
        rows = [e["receipt"] for e in self.state["log"] if "receipt" in e]
        self.assertEqual([r["step"] for r in rows], ["Chief handoff", "Chief handoff", "Second opinion", "Brief"])
        self.assertEqual(len({r["job"] for r in rows}), 2)
        self.assertNotIn("Missing owner reply", str(rows))

    def test_restore_requires_current_owner_reconciliation_and_never_refunds_attempts(self):
        self.connect_model()
        cid = self.create(auto=False)
        self.post("limits", limit=4, caps=self.state["caps"],
                  allocation=dict(enabled=True, cents=10, perCall=5))
        with patch("hushcrew.integrations.providers.complete", side_effect=TimeoutError()):
            self.post("draft", id=cid, expect=400)
        copy = recovery.snapshot(app.session["key"]).read_bytes()
        self.post("lock")
        with TemporaryDirectory() as folder, patch.dict(os.environ, HUSHCREW_DIR=folder):
            recovery.incoming().write_bytes(copy)
            self.post("unlock", password="test passphrase", create=True, restore=True)
            self.assertTrue(self.state["budgetReview"])
            self.post("reconcileRecovery", stamp=self.state["recoveryMatrix"]["stamp"], confirmed=True)
            with patch("hushcrew.integrations.providers.models") as catalog:
                for provider in ("api", "plan"):
                    self.post("provider", provider=provider, model="fixture", expect=400)
                catalog.assert_not_called()
            roles = dict.fromkeys(domain.ROLES, 0)
            checked = dict(period=self.state["budgetPeriod"], confirmed=True, actual=6, reserved=10,
                           roles=dict(roles, access=2))
            for change in (dict(period="2001-01"), dict(confirmed=False), dict(roles=roles),
                           dict(actual=True), dict(reserved=4)):
                self.post("reconcileBudget", **{**checked, **change}, expect=400)
            self.assertTrue(self.state["budgetReview"])
            body = dict(checked, rev=self.state["rev"])
            self.assertEqual(self.client.post("/api/reconcileBudget", json=body).status_code, 428)
            self.post("reconcileBudget", **checked)
            self.assertNotIn("budgetReview", self.state)
            self.connect_model()
            with patch("hushcrew.integrations.providers.complete") as model:
                self.post("draft", id=cid, expect=400)
                model.assert_not_called()
            usage = self.state["usage"]
            self.assertEqual((usage["runs"], usage["actualCents"], usage["allocatedCents"]), (2, 6, 10))
            self.assertEqual(usage["unknownCharges"], 0)
            self.post("lock")

    def test_local_embedding_failure_is_separate_and_never_switches_provider(self):
        with patch("hushcrew.integrations.providers.models", return_value=[{"id":"local"}]):
            self.post("provider", provider="ollama", model="local")
            cid = self.create(auto=False)
            self.post("remember", id=self.state["cases"][0]["agent"], scope="Access review",
                      text="Ask for a dated approval.")
            def respond(request):
                self.assertEqual(request.url.host, "127.0.0.1")
                return httpx.Response(503)
            with patch.dict(os.environ, HUSHCREW_LOCAL_EMBEDDINGS="local"), \
                    patch("hushcrew.integrations.providers.client", side_effect=lambda: httpx.AsyncClient(
                        transport=httpx.MockTransport(respond))), \
                    patch("hushcrew.integrations.providers.complete", return_value=("Review [E1]", 5)) as provider:
                self.post("draft", id=cid)
        self.assertEqual(provider.call_args.args[0]["provider"], "ollama")
        usage = self.state["usage"]
        self.assertEqual((usage["runs"], usage["embeddingAttempts"], usage.get("embeddingResults", 0)), (1, 1, 0))
        self.assertFalse(usage.get("unknownCharges"))


class WorkerBudget(unittest.TestCase):
    setUp = test_watch.Watch.setUp
    post = test_watch.Watch.post
    load = test_watch.Watch.load
    cycle = test_watch.Watch.cycle
    event = test_watch.Watch.event

    def test_worker_retries_share_one_job_cap(self):
        state = self.load()
        state.update(provider="api", model="fixture", allocation=dict(enabled=True, perCall=5, cents=100, jobLimit=3))
        alerts.connect(state, dict(feed="app", enabled=True))
        vault.save(state, self.key)
        self.event("rehearsal")
        with patch("hushcrew.integrations.providers.complete", side_effect=[("Brief [E1]", 5), TimeoutError()]) as model:
            self.cycle()
            state = self.load()
            job = state["cases"][0]["watchJob"]
            self.assertEqual(job["reservedCalls"], 2)
            job["next"] = 0
            vault.save(state, self.key)
            self.cycle()
            self.assertEqual(model.call_count, 2)
        state = self.load()
        self.assertTrue(state["cases"][0]["watchJob"]["held"])
        self.assertEqual(domain.month(state)["allocatedCents"], 10)
