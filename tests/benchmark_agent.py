"""Offline comparison. Run python tests/benchmark_agent.py from the source root."""
import asyncio
import json
import random
import statistics
import timeit
from unittest.mock import patch

from pydantic_core import to_json

import rehearse
from hushcrew.agents import memory
from hushcrew.core import vault


def measure(label, function):
    duration = statistics.median(timeit.repeat(function, number=10, repeat=5))
    print(f"{label:<26} {100 * duration:.3f} ms per call")


def main():
    # Reuse the exact local rehearsal. No plaintext fixture is written to disk.
    seal = vault.seal
    samples = []

    def record(state, key):
        if len(state["cases"]) == 60 and not samples and all(c["opinions"] for c in state["cases"]):
            samples.append(json.loads(json.dumps(state)))
        return seal(state, key)

    with patch("hushcrew.core.vault.seal", new=record):
        asyncio.run(rehearse.exercise())
    state = samples[0]
    assert json.loads(to_json(state)) == state
    print("Checkpoint bytes", len(to_json(state)))
    measure("Previous JSON encoder", lambda: json.dumps(state, ensure_ascii=False).encode())
    measure("Rust / pydantic-core", lambda: to_json(state))

    rng = random.Random(514)
    batch = [[rng.uniform(-1, 1) for _ in range(768)] for _ in range(65)]
    body = json.dumps({"embeddings": batch}).encode()
    print("Cosine scoring, 64 notes, 768 dimensions, including JSON decoding")
    measure("Portable Python", lambda: memory._python_scores(body, 64))
    if memory._native_scores:
        measure("Rust / hushcrew-recall", lambda: memory._native_scores(body, 64))
    else:
        print("Native comparison unavailable. Install ./native/recall to include it.")


if __name__ == "__main__":
    main()
