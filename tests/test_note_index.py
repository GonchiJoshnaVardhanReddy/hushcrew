"""Saved-note lookup, model boundaries and owner corrections on synthetic data."""
import asyncio
import json
import os
import random
import unittest
from unittest.mock import patch

from pydantic_core import to_json

import test_workspace
from hushcrew.access import model_policy
from hushcrew.agents import intelligence, memory, note_index, runtime
from hushcrew.core import domain, recovery, vault
from hushcrew.web import app


def rows(size):
    return [dict(id=str(n), text=f"Request approval for vendor account_{n}", scope="All workflows",
                 source="Owner note", pinned=n % 31 == 0) for n in range(size)]


class IndexTests(unittest.TestCase):
    def test_index_matches_scan_with_mixed_languages_aliases_and_multiple_blocks(self):
        rng = random.Random(5)
        state = domain.initial()
        words = [*intelligence.ALIASES, *sorted(intelligence.STOP), "XX", "x_y", "123", "TEST", "foo-bar"]
        notes = rows(513)
        for row in notes:
            row["text"] = " ".join(rng.choices(words, k=rng.randrange(0, 25)))
        notes[64]["text"] = "Straße École manager తెలుగు"
        for n in [0, 1, 7, 8, 63, 64, 65, 129, 512, 513]:
            subset = notes[:n]
            for query in ["the and", "2fa vendor AUTHORISED consent", "STRASSE తెలుగు", "x" * 32769]:
                expected = list(intelligence.lexical_scores(query, [r["text"] for r in subset]))
                for native in [intelligence._lexicon, None]:
                    with patch.object(intelligence, "_lexicon", native):
                        self.assertEqual(list(note_index.match(state, "a", query, subset)), expected)
                # Reopen a serialized index. All batch masks including bit 63 must round-trip.
                state = json.loads(to_json(state))
            if n < 8 or n > 512:
                self.assertNotIn(note_index.KEY, state["private"])

    def test_cache_content_order_and_workspace_are_checked(self):
        state, notes = domain.initial(), rows(65)

        def lookup():
            got = list(note_index.match(state, "a", "account_64", notes))
            self.assertEqual(got, list(intelligence.lexical_scores("account_64", [n["text"] for n in notes])))
            return state["private"][note_index.KEY]["a"]

        first = lookup()
        with patch.object(note_index, "_build", side_effect=AssertionError("unnecessary rebuild")):
            self.assertIs(lookup(), first)
        notes.reverse()
        self.assertIsNot(lookup(), first)
        notes[0]["text"] = "withdrawn"
        entry = lookup()
        entry["blocks"][0][1]["account_64"] = -1
        self.assertIsNot(lookup(), entry)
        previous = lookup()
        state["boundary"] = domain.initial()["boundary"]
        self.assertIsNot(lookup(), previous)
        with patch.object(note_index, "MAX_BYTES", 1):
            note_index.discard(state)
            self.assertEqual(len(list(note_index.match(state, "a", "account_2", notes))), len(notes))
            self.assertNotIn(note_index.KEY, state["private"])

    def test_native_bounds_and_masks(self):
        if not note_index.native_available():
            self.assertEqual(note_index._build(["the", "vendor"]), [[[0, 1], {"supplier": 2}]])
            return
        lexicon = intelligence._lexicon
        widths, terms = lexicon.index(["vendor supplier"] * 64)
        self.assertEqual(terms, {"supplier": (1 << 64) - 1})
        self.assertEqual(lexicon.indexed_scores("vendor", widths, terms), [(1, 1.0)] * 64)
        for bad in [["x"] * 65, ["é"], ["z"*2049]]:
            with self.assertRaises(ValueError):
                lexicon.index(bad)
        for query, counts, postings in [("x"*32769, [], {}), ("é", [], {}), ("x", [1]*65, {}),
                                        ("abc", [1], {"abc": 2}), ("abc", [0], {"abc": 1}),
                                        ("abc", [1], {"abc": -1}), ("abc", [1], {"abc": 1 << 64})]:
            with self.assertRaises((OverflowError, ValueError)):
                lexicon.indexed_scores(query, counts, postings)

    def test_scope_expiry_pins_and_embeddings_use_only_current_permitted_positions(self):
        state = domain.initial()
        agent = state["agents"][0]
        notes = agent["lessons"] = rows(130)
        for note in notes:
            note["spaceId"] = agent["spaceId"]
        case = dict(id="target", spaceId=agent["spaceId"], title="Consent", group="Access review", notes="")
        notes[0].update(pinned=True, expires="2027-06-01", text="uniquepolicy")
        notes[1].update(scope="AI security", pinned=True, text="foreignpolicy")
        notes[2].update(scope="Access review", text="semantic")
        scores = {"0": 1., "1": 1., "2": .9}
        for today in ("2027-05-31", "2027-06-01"):
            with patch.object(memory, "now", return_value=today):
                got = memory.recall(agent, case, scores=scores, state=state)
                self.assertEqual(got, memory.recall(agent, case, scores=scores))
                encoded = to_json(state["private"])
                self.assertNotIn(b"foreignpolicy", encoded)
                self.assertEqual(b"uniquepolicy" in encoded, today == "2027-05-31")
                note_index.prune(state, "2027-06-01")
                self.assertEqual(note_index.KEY in state["private"], today == "2027-06-01")
        notes[-1]["spaceId"] = "wrong"
        with self.assertRaises(domain.Problem):
            memory.recall(agent, case, state=state)


class SavedNotes(unittest.TestCase):
    setUp = test_workspace.Workspace.setUp
    post = test_workspace.Workspace.post
    create = test_workspace.Workspace.create
    finish_profile = test_workspace.Workspace.finish_profile
    connect_model = test_workspace.Workspace.connect_model

    def prepare(self):
        self.cid = self.create(auto=False)
        self.who = self.state["cases"][0]["agent"]
        for i in range(9):
            self.post("remember", id=self.who, text=f"Funding policy_{i}", scope="All workflows")
        self.key = app.session["key"]

    def ask(self, cid=None):
        with patch("hushcrew.integrations.providers.complete", return_value=("Example reply", 2)) as model:
            self.post("ask", id=cid or self.cid, to="agent", question="Find policy_6")
            if model.called:
                adapter, _, context = model.call_args.args
                self.assertNotIn(note_index.KEY, str((adapter, context)))
                return context["approvedNotes"]

    def test_vault_restart_reuses_only_private_index_and_owner_can_revise_or_remove(self):
        self.prepare()
        self.ask()
        self.assertNotIn(note_index.KEY, vault.load(self.key)["private"])
        self.connect_model()
        self.assertEqual(self.ask(), ["Funding policy_6"])
        self.assertNotIn(note_index.KEY, str(self.state))
        private = vault.load(self.key)["private"]
        self.assertIn(self.who, private[note_index.KEY])
        self.assertNotIn("Find policy_6", str(private[note_index.KEY]))
        self.assertNotIn(b"policy_6", (self.folder/"workspace.sqlite").read_bytes())
        restored = recovery.decode(recovery.snapshot(self.key).read_bytes(), self.key)
        self.assertNotIn(note_index.KEY, restored["private"])
        self.post("lock")
        self.post("unlock", password="test passphrase")
        with patch.object(note_index, "_build", side_effect=AssertionError("cold cache")):
            self.assertEqual(self.ask(), ["Funding policy_6"])
        old = self.state["runs"][0]["notes"][0]
        correction = dict(id=self.who, scope="All workflows", lesson=old)
        self.post("reviseNote", **correction, text="Funding policy_7", expect=400)
        self.post("reviseNote", **correction, text="Updated policy_6", expires="2000-01-01", expect=400)
        self.post("reviseNote", **correction, text="Updated policy_6", pinned=True)
        self.assertNotIn(note_index.KEY, vault.load(self.key)["private"])
        self.assertEqual(self.ask(), ["Updated policy_6"])
        new = domain.pick(self.state["agents"], self.who)["lessons"][-1]
        self.assertEqual(new["replaces"], old)
        self.assertNotEqual(new["id"], old)
        self.post("reviseNote", **correction, text="Stale edit", expect=400)
        self.post("forget", id=self.who, lesson=new["id"])
        self.assertNotIn(note_index.KEY, vault.load(self.key)["private"])
        self.assertEqual(self.ask(), [])
        self.post("modelAccess", policy=dict(self.state["modelAccess"], notes=False))
        with patch.object(note_index, "match", side_effect=AssertionError("notes off")):
            self.assertEqual(self.ask(), [])
        self.assertNotIn(note_index.KEY, vault.load(self.key)["private"])
        self.post("modelAccess", policy=dict(self.state["modelAccess"], notes=True))
        self.ask()
        self.post("replace", id=self.who, reason="Rotation")
        self.assertNotIn(note_index.KEY, vault.load(self.key)["private"])
        self.assertEqual(self.ask(), [])

    def test_amended_evidence_requires_reapproval_and_new_access_check(self):
        self.prepare()
        self.ask()
        self.post("remember", id=self.who, scope="Access review", source=self.cid,
                  text="Restricted guidance", pinned=True)
        note = domain.pick(self.state["agents"], self.who)["lessons"][-1]
        other = self.create(auto=False)
        self.post("assign", id=other, role=domain.pick(self.state["agents"], self.who)["role"])
        self.connect_model()
        self.assertIn("Restricted guidance", self.ask(other))
        self.post("amend", id=self.cid, note="New evidence", owner="Sam")
        self.assertNotIn(note_index.KEY, vault.load(self.key)["private"])
        self.assertNotIn("Restricted guidance", self.ask(other))
        self.assertNotIn("Restricted guidance", self.ask())
        revision = dict(id=self.who, scope="Access review", lesson=note["id"], text="Checked guidance")
        self.post("reviseNote", **revision, source=other, expect=400)
        self.post("reviseNote", **revision)
        replacement = domain.pick(self.state["agents"], self.who)["lessons"][-1]
        self.assertEqual((replacement["sourceCase"], replacement["sourceVersion"]), (self.cid, 1))
        self.assertIn("Checked guidance", self.ask(other))
        self.post("restrictSharing", id=self.cid)
        self.assertNotIn(note_index.KEY, vault.load(self.key)["private"])
        self.assertNotIn("Checked guidance", self.ask(other))
        self.assertIn("Checked guidance", self.ask())

    def test_send_checks_eligibility_again_after_tools_or_model_discovery(self):
        self.prepare()
        state = vault.load(self.key)
        state.update(provider="ollama", model="example")
        agent, case = domain.pick(state["agents"], self.who), state["cases"][0]
        step = runtime.authorize(state, case, agent, "Brief")
        context, _, _ = runtime.begin(state, case, agent, "Brief", {})
        context["toolResults"] = {name: runtime.tool_result(state, case, name) for name in step.reads}
        context["approvedNotes"] = ["Funding policy_6"]
        model_policy.validate_context(state, agent["role"], "cases", context, step)
        memory.memory_change(state, "forget", dict(id=self.who, lesson=agent["lessons"][6]["id"]))
        with self.assertRaises(domain.Problem):
            model_policy.validate_context(state, agent["role"], "cases", context, step)

        async def expire(*args):
            for item in agent["lessons"]:
                item["expires"] = "2001-01-01"
            return [dict(id="fixture")]

        with patch.dict(os.environ, HUSHCREW_LOCAL_EMBEDDINGS="fixture"), \
                patch("hushcrew.integrations.providers.models", side_effect=expire), \
                patch("hushcrew.integrations.providers.client") as client:
            self.assertIsNone(asyncio.run(memory.embedding_scores(state, agent, case, "")))
            client.assert_not_called()
