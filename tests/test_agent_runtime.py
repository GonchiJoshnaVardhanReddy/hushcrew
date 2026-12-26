"""Agent checkpoints and numerical recall. No live models or external services."""
import json
import math
import os
import random
import unittest
from unittest.mock import patch

import httpx
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from hushcrew.core import domain
from hushcrew.agents import memory
from hushcrew.core import vault


class Checkpoints(unittest.TestCase):
    def test_old_and_new_implementations_can_read_each_others_writes(self):
        key = AESGCM.generate_key(bit_length=256)
        nonce = os.urandom(12)
        state = domain.initial()
        state["runs"] = [{"owner": "李 · లారా ⚓", "score": -2, "working": ["line\n2", None],
                          "large": 2**85, "live": False, "fraction": 1.2345678901234567}]
        previous = json.dumps(state, ensure_ascii=False).encode()
        old = nonce + AESGCM(key).encrypt(nonce, previous, vault.CONTEXT)
        self.assertEqual(vault.read(old, key), state)
        new = vault.seal(state, key)
        self.assertEqual(json.loads(AESGCM(key).decrypt(new[:12], new[12:], vault.CONTEXT)), state)
        self.assertEqual(vault.read(new, key), state)
        with self.assertRaises(domain.Problem):
            vault.read(new[:-1] + bytes([new[-1] ^ 1]), key)


class LocalRecall(unittest.IsolatedAsyncioTestCase):
    def test_scorer_diagnostics_match_the_selected_backend(self):
        with patch.object(memory, "_native_scores", None):
            self.assertEqual(memory.scorer_name(), "Python")
        if memory._native_scores is not None:
            self.assertEqual(memory.scorer_name(), "Rust (hushcrew-recall)")

    def test_equivalent_scores_and_rankings(self):
        rng = random.Random(514)
        for count, width in [(1, 1), (5, 64), (64, 768), (2, 8192)]:
            rows = [[rng.uniform(-1, 1) for _ in range(width)] for _ in range(count+1)]
            encoded = json.dumps(dict(embeddings=rows)).encode()
            expected = [math.fsum(x*y for x,y in zip(rows[0], row)) / (math.hypot(*rows[0]) * math.hypot(*row))
                        for row in rows[1:]]
            for score in filter(None, (memory._python_scores, memory._native_scores)):
                got = score(encoded, count)
                self.assertEqual(len(got), count)
                for left, right in zip(expected, got):
                    self.assertAlmostEqual(left, right, places=12)
                self.assertEqual(sorted(range(count), key=got.__getitem__),
                                 sorted(range(count), key=expected.__getitem__))

    def test_malformed_batches_never_yield_partial_scores(self):
        for score in filter(None, (memory._python_scores, memory._native_scores)):
            for body in (b'[]', b'{}', b'{"embeddings":[[1],[2],[0]]}',
                         b'{"embeddings":[[1],[true],[2]]}', b'{"embeddings":[[1],[1]]}',
                         b'{"embeddings":[[1],[1],["2"]]}', b'{"embeddings":[[1],[1],[2,3]]}',
                         b'{"embeddings":[[1],[1],[1e500]]}',
                         b'{"embeddings":[[1],[1],[2]],"embeddings":[[1],[1],[2]]}'):
                with self.subTest(body=body, backend=score), self.assertRaises(ValueError):
                    score(body, 2)

    async def test_bad_local_replies_keep_only_scoped_keyword_matches(self):
        agent = dict(role="access", lessons=[
            dict(id="ok", text="Consent required", scope="All workflows", pinned=False),
            dict(id="other", text="Consent required", scope="AI security", pinned=True)])
        case = dict(title="Consent", group="Access review", notes="Pending")
        state = domain.initial()
        state.update(provider="ollama")
        scope = state["boundary"]["workspace"]
        agent.update(active=True, spaceId=scope)
        case.update(id="fixture", spaceId=scope, protection="Standard")
        for note in agent["lessons"]:
            note.update(source="Owner note", spaceId=scope)
        responses = iter([b'{"embeddings":[[1],[0]]}', b"x"*65, b'{"embeddings":[[1],[1]]}'])

        def respond(request):
            self.assertEqual(json.loads(request.content)["input"][1:], ["Consent required"])
            return httpx.Response(200, content=next(responses))

        with patch.dict(os.environ, HUSHCREW_LOCAL_EMBEDDINGS="fixture"), \
                patch("hushcrew.integrations.providers.models", return_value=[dict(id="fixture")]), \
                patch("hushcrew.agents.memory.EMBEDDING_LIMIT", 64), \
                patch("hushcrew.integrations.providers.client", side_effect=lambda: httpx.AsyncClient(
                    transport=httpx.MockTransport(respond))):
            for expected in (None, None, {"ok": 1.0}):
                scores = await memory.embedding_scores(state, agent, case, "")
                self.assertEqual(scores, expected)
                self.assertEqual([n["id"] for n in memory.recall(agent, case, scores=scores)], ["ok"])
