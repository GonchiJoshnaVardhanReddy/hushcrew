# Hushcrew native processing

[Keyword scoring](src/lexical.rs) · [Embedding scores](src/lib.rs) · [Review deadlines](src/schedule.rs) · [MCP event reader](src/stream.rs) · [MCP previews](src/resource.rs) · [Tests](../../tests/test_native_runtime.py) · [Agent guide](../../documents/Agent-Engine.md)

The Rust library runs inside the local application. It processes data supplied by Python. It has no server, credentials, file access or tool permissions. The only persistent in-process lookup table contains the shared vocabulary and stop words.

| Work | Rust receives | Python retains |
| --- | --- | --- |
| Match notes and related cases | One query and up to 64 eligible note texts or titles per batch | Access checks, note expiry, scope, pinning, rank order, conflict checks and final selection |
| Index eligible notes | Blocks of up to 64 texts, then the query, per-row term counts and matching word positions | Encrypted storage, cache validation, Unicode handling and all authorization decisions |
| Score local embeddings | The numeric reply from Ollama and the number of eligible notes | Model selection, outbound requests and the similarity threshold |
| Order review deadlines | Receipt times and target minutes for up to 4,096 rows | Source and owner checks, choice of targets, held jobs, retry delays, scheduling permission and execution |
| Assemble an MCP event | Raw event stream bytes for one HTTP response | Connection, credentials, shared byte budget, JSON-RPC decoding and authorization |
| Prepare an MCP text preview | Validated parts from a selected text resource | Server identity, URI, media type, consent and connection limits |

### When each path runs

- **Keyword matching** uses Rust for ASCII queries up to 32,768 characters and batches of strings up to 2,048 characters each. Python handles longer strings and Unicode batches so token boundaries and case folding stay consistent. Guided mode can match related case titles. The review engine only retrieves saved notes for permitted model runs.
- **Indexed searches** use `Lexicon.index` to build one 64-bit position mask per term in each ASCII block. `indexed_scores` reads only the query terms from the supplied dictionary. The Rust object holds no notes between calls. Python handles Unicode tokenization and can read and write the same format without the extension. See [cache limits and invalidation](../../documents/Agent-Engine.md#what-the-index-stores).
- **Local embedding scoring** requires the configured Ollama model and case permissions. Batches have one query and up to 64 notes with up to 8,192 numbers each. An invalid batch provides no partial scores. Keywords remain available if embedding scores are missing.
- **Review scheduling** uses Rust for the whole-second UTC timestamps written by Hushcrew. It returns deadlines with their original positions and the earliest receipt time. Ties preserve input order. Python uses the existing datetime parser for a batch with a legacy offset, fractional seconds or more than 4,096 rows. Invalid dates stop processing. The waiting queue still has a separate 500-record cap. No identifier, alert text or credentials enter the scheduling function.
- **MCP events** use a fresh reader for each external HTTP event stream. The reader normalizes CR, LF and CRLF, strips one leading UTF-8 byte order mark and emits complete event blocks. An unfinished tail is discarded on close. HTTPX counts the original bytes across all responses before framing. A rejected response stops the browse session. The ordinary JSON path and local handbook keep their existing decoders. See the [stream tests](../../tests/test_mcp_stream.py).
- **MCP text previews** use Rust for multipart ASCII text at or above 65,536 characters including separators. Python handles smaller inputs, single strings and Unicode. The preview keeps up to 12,000 characters with a newline between parts. Both paths reject a null character anywhere, including beyond the retained preview. The MCP SDK decodes the response first. The preview limit does not replace the separate HTTP session byte limit.

## Check your installation

The web installer verifies the native binding on Windows x64, macOS on Apple Silicon and Linux x64 with glibc 2.34 or later. Other architectures use Python for these operations. Installing the extension leaves the existing model choice and privacy rules in place.

From a source checkout, run the following in the Python environment that starts Hushcrew.

```sh
python start.py --runtime-info
```

The output identifies the embedding scorer, the matching, scheduling, stream and preview paths, and whether a local embedding model is configured. It reports available capabilities without opening your workspace. A specific request can still use Python depending on the input.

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
python -m unittest discover -s tests -p test_note_index.py
python -m unittest discover -s tests -p test_mcp_stream.py
python -m unittest discover -s tests -p test_connections.py
```

Restart the web server and any background worker after changing the environment. The web installer manages its own Python environment separately.

## Measurements

Run `python -m tools.benchmark_runtime` from the project root with the extension installed. The benchmark compares the current Python fallback with the native path on the same synthetic data, verifies identical outputs, then reports the median of seven batches. The non-streaming batches run 150 note searches, 30 case comparisons, 100 deadline rankings or 100 preview operations.

The keyword index benchmark checks identical results for a direct scan, building and searching a new index, and reusing it. Each batch runs 40 lookups on 8, 64 or 256 synthetic notes. The reuse time includes cache validation. Building the index costs extra work, and results depend on text length and vocabulary overlap. Vault I/O, authorization, conflict screening and model time are outside these measurements.

The stream benchmark reads identical synthetic messages through HTTPX and the SSE decoder. It compares direct delivery of valid input, Python framing and Rust framing. It times one small reply and a 256 KiB text field split into 4 KiB or 128-byte chunks. Each batch repeats those cases 100, 10 and 4 times respectively. There is no network or model call. Framing adds validation work and can take longer on replies with few fragments. The 0.4.1 reader checks only newly arrived line breaks for separators. In [the release build](https://github.com/GonchiJoshnaVardhanReddy/hushcrew/actions/runs/50668773154), the following times include the HTTPX and SSE decoder stages. Values are microseconds per 256 KiB message, split into 128-byte chunks.

| Runner | Direct delivery | Python framing | Rust framing |
| --- | ---: | ---: | ---: |
| Windows x64 | 3,090.62 | 2,100.00 | 1,193.25 |
| Linux x64 | 6,760.44 | 4,028.33 | 1,889.16 |
| Apple Silicon | 3,118.47 | 2,319.84 | 879.47 |

Chunk size matters. With 4 KiB chunks on Linux, direct delivery took 472.15 µs, Python framing took 967.16 µs and Rust framing took 950.29 µs. Direct delivery in this benchmark omits the new event checks. The application always validates streamed events.

The following historical measurements used CPython 3.12 and the [0.3.0 Linux x64 wheel](https://github.com/GonchiJoshnaVardhanReddy/hushcrew/actions/runs/50639966299). Values are microseconds per call. The deadline fixture includes extracting timestamps and priority targets for a mixed queue. It excludes consent checks and review execution. The case fixture scans all 500 titles. The MCP numbers include Python dispatch and text checks. They exclude transport and JSON decoding.

| Workload | Python | Native path |
| --- | ---: | ---: |
| Recall over 8 notes | 55.85 | 26.54 |
| Recall over 64 notes | 367.40 | 160.77 |
| Compare 500 case titles | 1,196.38 | 458.82 |
| Rank 64 deadlines | 42.04 | 10.06 |
| Rank 500 deadlines | 390.65 | 104.53 |
| Preview 32 parts of 4,096 characters | 7.30 | 5.73 |
| Preview 128 parts of 8,192 characters | 27.21 | 27.51 |

These figures describe individual local operations. Model response times, queue delays and network requests are outside the benchmark. Preview timings in particular vary with the processor, input shape and system load.

## Release provenance

The [Rust workflow](../../.github/workflows/rust.yml) builds the Python wheels from a locked Cargo workspace. [Build 50671705499](https://github.com/GonchiJoshnaVardhanReddy/hushcrew/actions/runs/50671705499) produced the three [bundled wheels](../../downloads/web/wheels). The [manifest](../../distribution/recall.json) records the source commit, workflow and SHA-256 of each wheel. The web builder checks these hashes before packaging.

When changing Rust, run the workflow, review the native and Python tests, verify the artifact digests and update the wheels and manifest together. Rebuild with `python distribution/build_web.py` and update the pinned installer links and verification hashes before publishing.
