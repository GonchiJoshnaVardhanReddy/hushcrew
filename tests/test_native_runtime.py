"""Contract checks for offline matching and bounded MCP resource handling."""
from datetime import datetime, timedelta, timezone
import random
import unittest
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock, patch

from hushcrew.access import boundaries
from hushcrew.agents import intelligence, memory
from hushcrew.core.domain import Problem
from hushcrew.integrations import connectors
from hushcrew.operations import watch


def baseline(query, rows):
    left = intelligence.vector(query)
    return [(len(left & right), intelligence.similarity(left, right))
            for right in map(intelligence.vector, rows)]


class DeadlineTests(unittest.TestCase):
    @staticmethod
    def reference(rows):
        times = [datetime.fromisoformat(stamp).timestamp() for stamp, _ in rows]
        order = sorted((times[i] + minutes * 60, i) for i, (_, minutes) in enumerate(rows))
        return order, min(times, default=None)

    def test_utc_dates_match_datetime_including_century_boundaries(self):
        rng = random.Random(573)
        times = [datetime(year, month, 1, tzinfo=timezone.utc) - timedelta(seconds=1)
                 for year in (4, 400, 1600, 1900, 1969, 1970, 2000, 2024, 2100, 2400, 9999)
                 for month in range(1, 13)]
        times.extend([datetime.min.replace(tzinfo=timezone.utc),
                      datetime.max.replace(tzinfo=timezone.utc, microsecond=0)])
        while len(times) < 4096:
            times.append(datetime.fromordinal(rng.randrange(1, datetime.max.toordinal()))
                         .replace(tzinfo=timezone.utc) + timedelta(seconds=rng.randrange(86400)))
        rows = [(t.isoformat(), rng.choice(tuple(watch.SLA.values()))) for t in times]
        for size in (0, 1, 8, 500, 4096):
            batch = rows[:size]
            expected = self.reference(batch)
            if watch._native_rank is not None:
                self.assertEqual(watch._native_rank(batch), expected)
            with patch.object(watch, "_native_rank", None):
                self.assertEqual(watch.rank_deadlines(batch), expected)

    def test_ties_and_legacy_formats_use_whole_batch(self):
        rows = [("2024-02-29T23:15:00+00:00", 60), ("2024-03-01T00:00:00+00:00", 15)] * 8
        self.assertEqual([i for _, i in watch.rank_deadlines(rows)[0]], list(range(16)))
        rows[2] = ("2024-03-01T05:30:00.125+05:30", 15)
        rows[7] = ("2024-02-29T23:15:00Z", 60)
        if watch._native_rank is not None:
            with self.assertRaises(ValueError):
                watch._native_rank(rows)
        self.assertEqual(watch.rank_deadlines(rows), self.reference(rows))
        rows[-1] = ("2100-02-29T00:00:00+00:00", 15)
        with self.assertRaises(ValueError):
            watch.rank_deadlines(rows)

    def test_batch_limits_and_metadata_only(self):
        rows = [("2026-01-01T00:00:00+00:00", 60)] * 4097
        if watch._native_rank is not None:
            with self.assertRaises(ValueError):
                watch._native_rank(rows)
        with patch.object(watch, "_native_rank") as native:
            self.assertEqual(watch.rank_deadlines(rows), self.reference(rows))
            native.assert_not_called()
        case = dict(feed="app", id="private", number=42, created=rows[0][0], priority="High",
                    state="Assigned", notes="Do not send the evidence")
        cases = [dict(case, acknowledged=True), dict(case, feed="sample"), dict(case, state="Verified"), case]
        order, oldest = self.reference(rows[:1])
        with patch.object(watch, "_native_rank", return_value=(order, oldest)) as native:
            self.assertEqual(watch.attention({"cases": cases}, oldest + 3600),
                             [dict(id="private", number=42, priority="High", deadline=oldest + 3600, overdue=True)])
            native.assert_called_once_with(rows[:1])


class MatchTests(unittest.TestCase):
    def test_portable_and_native_match_the_original_scorer(self):
        rng = random.Random(515)
        words = [*intelligence.ALIASES, *sorted(intelligence.STOP),
                 "1", "aa", "123", "_A_B_", "ABC", "foo-bar", "v!2", "same", "X3z", "2fa"]
        for count in (0, 1, 4, 63, 64, 65, 132):
            rows = [" \t".join(rng.choices(words, k=rng.randint(0, 40))) for _ in range(count)]
            for query in ("", "and the", "Consent approvals VENDOR 2Fa", " ".join(words)):
                expected = baseline(query, rows)
                self.assertEqual(list(intelligence.lexical_scores(query, rows)), expected)
                with patch.object(intelligence, "_lexicon", None):
                    self.assertEqual(list(intelligence.lexical_scores(query, rows)), expected)

    def test_unicode_and_oversized_inputs_preserve_python_boundaries(self):
        with patch.object(intelligence, "_lexicon") as native:
            for query, rows in [("Straße कर्मचारी", ["STRASSE", "తెలుగు", "approval"]),
                                ("access", ["employee", "école e\u0301cole"]),
                                ("abc", ["x" * 2049]), ("a" * 32769, ["word"])]:
                self.assertEqual(list(intelligence.lexical_scores(query, rows)), baseline(query, rows))
            native.scores.assert_not_called()

    def test_access_and_scope_precede_scoring(self):
        def note(key, **kwargs):
            return dict(id=key, text=key, scope="All workflows", pinned=False, **kwargs)
        agent = dict(role="access", lessons=[
            note("expired", expires="2001-02-03"),
            dict(note("other"), scope="AI security", pinned=True),
            note("authorization"), note("signature"), note("unrelated")])
        case = dict(group="Access review", title="Consent", notes="No signoff")
        native = Mock()
        native.scores.side_effect = baseline
        with patch.object(intelligence, "_lexicon", native):
            chosen = memory.recall(agent, case, scores={"unrelated": .72, "expired": 1.0})
        native.scores.assert_called_once()
        self.assertEqual(native.scores.call_args.args[1], ["authorization", "signature", "unrelated"])
        self.assertEqual([n["id"] for n in chosen], ["signature", "authorization", "unrelated"])

    def test_titles_are_filtered_before_matching_and_results_are_capped(self):
        boundary = boundaries.identity()
        case = dict(id="new", spaceId=boundary["workspace"], group="Access review", title="Vendor approval",
                    source="Register", protection="Standard")
        state = {"boundary": boundary, "cases": [dict(case, id="x", title="hidden", protection="Sealed"),
                           dict(case, id="foreign", title="Other vault", spaceId="different"),
                           {k: v for k, v in dict(case, id="unknown").items() if k != "spaceId"},
                           dict(case, id="y", title="private", sharing="Owner"),
                           dict(case, id="z", source="another"),
                           *[dict(case, id=str(i), title="Supplier consent") for i in range(4)]]}
        native = Mock()
        native.scores.side_effect = baseline
        with patch.object(intelligence, "_lexicon", native):
            with self.assertRaises(Problem):
                intelligence.related(state, dict(case, spaceId="different"))
            with self.assertRaises(Problem):
                intelligence.related({"cases": state["cases"]}, case)
            self.assertEqual(intelligence.related(state, case), ["0", "1", "2"])
            self.assertEqual(intelligence.related(state, dict(case, protection="Local")), [])
        native.scores.assert_called_once_with(case["title"], ["Supplier consent"] * 4)
        state["cases"] = [dict(case, id=str(i), title="No match") for i in range(500)] + [dict(case, id="late")]
        self.assertEqual(intelligence.related(state, case), [])

    def test_native_module_limits_when_installed(self):
        if intelligence._lexicon is None:
            self.assertIsNone(connectors._native_text)
            return
        for query, rows in [("a", ["b"] * 65), ("a" * 32769, ["b"]),
                            ("abc", ["b" * 2049]), ("abc", ["école"])]:
            with self.assertRaises(ValueError):
                intelligence._lexicon.scores(query, rows)


class ResourceTests(unittest.IsolatedAsyncioTestCase):
    def test_text_boundaries_include_newlines_and_unicode(self):
        rng = random.Random(733)
        batches = [[], [""], ["", "", ""], ["a" * 12000], ["a" * 12000, ""],
                   ["a" * 11999, ""], ["🦀" * 11998, "界abc"], ["", "x" * 14000],
                   ["x" * 8192] * 128, ["\r\n", "é\u0301"], [""] * 12002]
        for _ in range(30):
            batches.append([rng.choice(["a", "🦀", "é", "界", " "]) * rng.randint(0, 1000)
                            for _ in range(rng.randint(1, 80))])
        for parts in batches:
            joined = "\n".join(parts)
            expected = (joined[:12000], len(joined) > 12000)
            self.assertEqual(connectors.resource_preview(parts), expected)
            self.assertEqual(connectors._portable_text(parts), expected)
            if connectors._native_text:
                self.assertEqual(connectors._native_text(parts), expected)

    def test_native_dispatch_is_limited_to_large_ascii_multipart_responses(self):
        with patch.object(connectors, "_native_text", side_effect=connectors._portable_text) as native:
            for parts in (["x" * 90000], ["one", "two"], ["a" * 35000, "界" * 35000],
                          ["a" * 65534, ""]):
                connectors.resource_preview(parts)
            native.assert_not_called()
            connectors.resource_preview(["x" * 65535, ""])
            native.assert_called_once()

    def test_nul_rejected_even_beyond_preview(self):
        for parts in [["ok\x00"], ["a" * 12000, "tail\x00"], ["x" * 12001 + "\x00", ""], ["y" * 65536, "bad\x00"]]:
            with self.assertRaises(Problem):
                connectors.resource_preview(parts)
            with self.assertRaises(ValueError):
                connectors._portable_text(parts)
            if connectors._native_text:
                with self.assertRaises(ValueError):
                    connectors._native_text(parts)

    async def test_catalog_checks_all_parts_before_preview(self):
        uri = "demo://record/one"
        resource = Obj(uri=uri, name="Policy", mimeType="text/plain")
        session = AsyncMock()
        session.initialize.return_value = Obj(capabilities=Obj(resources=True, tools=False))
        session.list_resources.return_value = Obj(resources=[resource], nextCursor=None)
        first = Obj(uri=uri, text="a" * 12000, mimeType="text/plain")
        last = Obj(uri=uri, text="extra", mimeType="image/png")
        session.read_resource.return_value = Obj(contents=[first, last])
        with patch.object(connectors, "ClientSession") as make:
            make.return_value.__aenter__.return_value = session
            with patch.object(connectors, "resource_preview") as preview:
                with self.assertRaises(Problem):
                    await connectors.catalog([None, None], uri, {"id": "builtin"}, "")
                preview.assert_not_called()
            last.mimeType = "text/plain"
            data = await connectors.catalog([None, None], uri, {"id": "builtin"}, "")
            self.assertEqual(data, {"name": "Policy", "text": first.text, "truncated": True})
