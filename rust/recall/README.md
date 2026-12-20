# Hushcrew native processing

[Keyword scoring](src/lexical.rs) · [Embedding scores](src/lib.rs) · [MCP previews](src/resource.rs) · [Tests](../../tests/test_native_runtime.py) · [Agent guide](../../documents/Agent-Engine.md)

The Rust library runs inside the local application. It processes data supplied by Python. It has no server, credentials, file access or tool permissions. The only persistent in-process lookup table contains the shared vocabulary and stop words.

| Work | Rust receives | Python retains |
| --- | --- | --- |
| Match notes and related cases | One query and up to 64 eligible note texts or titles per batch | Access checks, note expiry, scope, pinning, rank order, conflict checks and final selection |
| Score local embeddings | The numeric reply from Ollama and the number of eligible notes | Model selection, outbound requests and the similarity threshold |
| Prepare an MCP text preview | Validated parts from a selected text resource | Server identity, URI, media type, consent and connection limits |

### When each path runs

- **Keyword matching** uses Rust for ASCII queries up to 32,768 characters and batches of strings up to 2,048 characters each. Python handles longer strings and Unicode batches so token boundaries and case folding stay consistent. Guided mode can match related case titles. The review engine only retrieves saved notes for permitted model runs.
- **Local embedding scoring** requires the configured Ollama model and case permissions. Batches have one query and up to 64 notes with up to 8,192 numbers each. An invalid batch provides no partial scores. Keywords remain available if embedding scores are missing.
- **MCP text previews** use Rust for multipart ASCII text at or above 65,536 characters including separators. Python handles smaller inputs, single strings and Unicode. The preview keeps up to 12,000 characters with a newline between parts. Both paths reject a null character anywhere, including beyond the retained preview. The MCP SDK decodes the response first. The preview limit does not replace the separate HTTP session byte limit.

## Check your installation

The web installer verifies the native binding on Windows x64, macOS on Apple Silicon and Linux x64 with glibc 2.34 or later. Other architectures use the equivalent Python scorer. Installing the extension leaves the existing model choice and privacy rules in place.

From a source checkout, run the following in the Python environment that starts Hushcrew.

```sh
python start.py --runtime-info
```

The output identifies the embedding scorer, the matching and preview paths, and whether a local embedding model is configured. It reports available capabilities without opening your workspace. A specific request can still use Python depending on the input.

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
python -m unittest discover -s tests -p test_native_runtime.py
```

Restart the web server and any background worker after changing the environment. The web installer manages its own Python environment separately.

## Measurements

Run `python -m tools.benchmark_runtime` from the project root with the extension installed. The benchmark compares the current Python fallback with the native path on the same synthetic data, verifies identical outputs, then reports the median of seven batches. Each batch runs 150 note searches, 30 case comparisons or 100 preview operations.

One Linux x64 run with CPython 3.12 and release wheels from the build below gave the following microseconds per call. The case fixture scans all 500 titles. The MCP numbers include Python dispatch and text checks. They exclude transport and JSON decoding.

| Workload | Python | Native path |
| --- | ---: | ---: |
| Recall over 8 notes | 54.02 | 23.93 |
| Recall over 64 notes | 358.91 | 142.92 |
| Compare 500 case titles | 973.59 | 392.28 |
| Preview 32 parts of 4,096 characters | 6.33 | 6.09 |
| Preview 128 parts of 8,192 characters | 27.62 | 25.59 |

These figures describe individual local operations. Model response times, queue delays and network requests are outside the benchmark. Preview timings in particular vary with the processor, input shape and system load.

## Release provenance

The [Rust workflow](../../.github/workflows/rust.yml) builds the Python wheels from a locked Cargo workspace. [Build 50623778458](https://github.com/GonchiJoshnaVardhanReddy/hushcrew/actions/runs/50623778458) produced the three [bundled wheels](../../downloads/web/wheels). The [manifest](../../distribution/recall.json) records the source commit, workflow and SHA-256 of each wheel. The web builder checks these hashes before packaging.

When changing Rust, run the workflow, review the native and Python tests, verify the artifact digests and update the wheels and manifest together. Rebuild with `python distribution/build_web.py` and update the pinned installer links and verification hashes before publishing.
