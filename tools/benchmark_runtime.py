"""Offline comparison of the complete Python and native paths on identical synthetic inputs."""
import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from statistics import median
from timeit import repeat
from unittest.mock import patch

import httpx
from httpx_sse import EventSource

from hushcrew.access import boundaries
from hushcrew.agents import intelligence, memory, note_index
from hushcrew.integrations import connectors, mcp_stream
from hushcrew.operations import watch


def compare(label, call, module, symbol, iterations):
    def measure():
        return median(repeat(call, number=iterations, repeat=7)) * 1e6 / iterations

    expected = call()
    with patch.object(module, symbol, None):
        if call() != expected:
            raise AssertionError(f"{label} results differ")
        portable = measure()
    native = measure()
    print(f"{label:30} {portable:9.2f} us Python  {native:9.2f} us native  {portable/native:5.2f}x")


class Chunks(httpx.AsyncByteStream):
    def __init__(self, parts):
        self.parts = parts

    async def __aiter__(self):
        for chunk in self.parts:
            yield chunk


async def receive(parts, framed):
    session = SimpleNamespace(remaining=mcp_stream.SESSION_BYTES, rejected=asyncio.Event())
    stream = mcp_stream.LimitedStream(Chunks(parts), session, events=framed)
    response = httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=stream)
    return [(event.id, event.data) async for event in EventSource(response).aiter_sse()]


def benchmark_events():
    # Same HTTPX decoder in every run. The unframed baseline only processes valid fixtures.
    with asyncio.Runner() as runner:
        for width, chunk, iterations in ((380, 1024, 100), (262144, 4096, 10), (262144, 128, 4)):
            wire = (b'id: 1\r\ndata: {"jsonrpc":"2.0","id":1,"result":{"contents":[{"uri":"demo://a",'
                    b'"text":"' + b'x' * width + b'"}]}}\r\n\r\n')
            parts = [wire[i:i+chunk] for i in range(0, len(wire), chunk)]

            def measure(framed):
                def read():
                    return runner.run(receive(parts, framed))
                if read() != expected:
                    raise AssertionError("MCP event changed")
                return median(repeat(read, number=iterations, repeat=7)) * 1e6 / iterations

            expected = runner.run(receive(parts, False))
            if len(expected) != 1 or expected[0][0] != "1":
                raise AssertionError("Missing MCP event")
            raw = measure(False)
            with patch.object(mcp_stream, "_native_events", None):
                portable = measure(True)
            native = measure(True)
            print(f"SSE {width} B / {chunk} B chunks: {raw:.2f} us unframed  {portable:.2f} us Python  "
                  f"{native:.2f} us native  {portable/native:.2f}x vs Python")


def benchmark_index():
    """Time one lookup including validation, before conflict checks or model calls."""
    state = {"boundary": {"workspace": "synthetic"}, "private": {}}
    query = "Missing supplier approval Access review Check whether the supervisor signed the retention exception."
    for size in (8, 64, 256):
        notes = [dict(id=str(n), text=f"Request vendor authorization and manager signoff for account {n}. "
                     "Keep evidence of the expected expiration date and responsible owner.") for n in range(size)]

        def scan():
            return list(intelligence.lexical_scores(query, [n["text"] for n in notes]))

        def search():
            return list(note_index.match(state, "access", query, notes))

        def build():
            note_index.discard(state)
            return search()

        if not scan() == build() == search() or note_index.KEY not in state["private"]:
            raise AssertionError("Indexed lookup changed the result or skipped the cache")
        timings = [median(repeat(fn, number=40, repeat=7)) * 1e6 / 40 for fn in (scan, build, search)]
        full, cold, warm = timings
        print(f"Index {size} notes: {full:.2f} us scan  {cold:.2f} us build + search  "
              f"{warm:.2f} us reuse  {full/warm:.2f}x vs scan")


def main():
    if (not note_index.native_available() or connectors._native_text is None or
            watch._native_rank is None or mcp_stream._native_events is None):
        raise SystemExit("Install ./rust/recall in this environment first.")
    benchmark_events()
    benchmark_index()
    boundary = boundaries.identity()
    case = dict(id="current", spaceId=boundary["workspace"], group="Access review", title="Missing supplier approval",
                notes="Check whether the supervisor signed the retention exception.", source="Forms",
                protection="Standard")
    agent = dict(role="access", lessons=[])
    for size in (1, 8, 64):
        agent["lessons"] = [
            dict(text=f"Request vendor authorization and manager signoff for account {n}. "
                      "Keep evidence of the expected expiration date and responsible owner.",
                 id=str(n), scope="All workflows", pinned=n % 10 == 0)
            for n in range(size)
        ]
        compare(f"Recall {size} note(s)", lambda: memory.recall(agent, case),
                intelligence, "_lexicon", 150)
    state = dict(boundary=boundary, cases=[dict(case, id=str(i), title=f"Staff review for project {i}")
                        for i in range(500)])
    compare("Compare 500 case titles", lambda: intelligence.related(state, case),
            intelligence, "_lexicon", 30)
    epoch = datetime(2026, 2, 27, tzinfo=timezone.utc)
    for size in (1, 64, 500):
        entries = [dict(received=(epoch + timedelta(seconds=i*1639 % 130000)).isoformat(),
                        row=[tuple(watch.SLA)[i % 4]]) for i in range(size)]
        compare(f"Rank {size} review deadlines", lambda: watch.rank_deadlines(watch.queue_times(entries)),
                watch, "_native_rank", 100)
    for size, width in ((32, 4096), (128, 8192)):
        parts = [str(n).ljust(width, "a") for n in range(size)]
        compare(f"MCP {size} x {width} chars", lambda: connectors.resource_preview(parts),
                connectors, "_native_text", 100)


if __name__ == "__main__":
    main()
