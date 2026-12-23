"""G1 defensive budget regression tests. Model calls are mocked."""
import unittest
from unittest.mock import patch

import httpx
import test_workspace
from hushcrew.core import domain, vault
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
