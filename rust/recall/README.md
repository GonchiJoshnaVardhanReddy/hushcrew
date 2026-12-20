# Rust memory scorer

[Read the Rust code](src/lib.rs) · [Python caller](../../hushcrew/agents/memory.py) · [Tests](../../tests/test_agent_runtime.py) · [Agent guide](../../documents/Agent-Engine.md)

Hushcrew uses Rust to validate vectors and measure how closely a question matches the agent’s approved notes. Python selects eligible notes before requesting embeddings from local Ollama. Rust sees the numeric response and the expected number of notes. Python applies the scores alongside pinned status, scope and keyword matches.

The extension reads no files, opens no network connections and grants no permissions. It accepts one query and at most 64 notes, each with up to 8,192 numbers. Invalid batches produce no partial result. If local embeddings are unavailable, the agent can still use keyword matches.

## Check your installation

The web installer verifies the native binding on Windows x64, macOS on Apple Silicon and Linux x64 with glibc 2.34 or later. Other architectures use the equivalent Python scorer. Installing the extension leaves the existing model choice and privacy rules in place.

From a source checkout, run the following in the Python environment that starts Hushcrew.

```sh
python start.py --runtime-info
```

The first line identifies the available scorer. The second reports whether a local embedding model was configured. Actual use also requires Ollama, an available embedding model, approval for local embeddings and a case that allows it.

## Build and test from source

Use a stable Rust toolchain, Cargo, a platform linker and Python 3.12. Run these commands from the repository root.

```sh
python -m pip install -r requirements.txt
cargo fmt --all --check
cargo test --workspace --locked
cargo clippy --workspace --locked --all-targets -- -D warnings
python -m pip install ./rust/recall
python start.py --runtime-info
python -m unittest discover -s tests -p test_agent_runtime.py
```

Restart the web server and any background worker after changing the environment. The web installer manages its own Python environment separately.

## Release provenance

The [Rust workflow](../../.github/workflows/rust.yml) builds the Python wheels from a locked Cargo workspace. [Build 50611358496](https://github.com/GonchiJoshnaVardhanReddy/hushcrew/actions/runs/50611358496) produced the three [bundled wheels](../../downloads/web/wheels). The [manifest](../../distribution/recall.json) records the source commit, workflow and SHA-256 of each wheel. The web builder checks these hashes before packaging.

When changing Rust, run the workflow, review the native and Python tests, verify the artifact digests and update the wheels and manifest together. Rebuild with `python distribution/build_web.py` and update the pinned installer links and verification hashes before publishing.
