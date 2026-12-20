"""Offline comparison of the complete Python and native paths on identical synthetic inputs."""
from datetime import datetime, timedelta, timezone
from statistics import median
from timeit import repeat
from unittest.mock import patch

from hushcrew.agents import intelligence, memory
from hushcrew.integrations import connectors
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


def main():
    if intelligence._lexicon is None or connectors._native_text is None or watch._native_rank is None:
        raise SystemExit("Install ./rust/recall in this environment first.")
    case = dict(id="current", group="Access review", title="Missing supplier approval",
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
    state = dict(cases=[dict(case, id=str(i), title=f"Staff review for project {i}")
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
