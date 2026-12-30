# Model access and MCP resources

**Hushcrew web source · Phases C and G**

Use this guide to decide which tasks may send data to a model, understand a paused review and reconnect a custom MCP server. Only a workspace owner can change these settings. Apply them separately to each private, branch or department vault.

## A local setup for a first trial

1. Back up the workspace and stop older web processes and workers. Run the same source revision everywhere. Older versions can ignore these controls.
2. On the connection screen, choose **Set model access before setup**. For an existing vault open **Settings → Model access → Edit access**.
3. Choose **Limit all to local models** and **Save access**. The shortcut changes each **Selected provider** choice to **Local Ollama only**. Tasks already set to **No model** stay there.
4. Choose **Guided mode** for templates, or connect **Local Ollama** and choose an installed model. Test with a fictional case. Open **Agent runs** to check the model, retrieval method and tools.
5. If you later connect a cloud provider, the local-only tasks remain restricted. The app will never start Ollama, download a model or switch providers on your behalf.

The default for each task is **Selected provider**, including for existing vaults. This can be a cloud connection. Both note options start enabled. Local vector ranking also needs a separate environment setting. Changing a policy preserves saved notes and the provider connection. Recovery exports retain the policy and restore in Guided mode with connections cleared.

## What the settings mean

| Task | Data the task may send when allowed | When the selected model is blocked |
| --- | --- | --- |
| Setup question | Answers in the brief and the chief’s preferences | A fixed local follow-up question |
| Chief chat | Question, profile, preferences, queue counts, staff, deadlines and up to six recent turns from the same chat connection | A local summary of the queue, team or budget |
| Case reviews and to-dos | Case, profile, preferences, review plan, earlier work, applicable tools, guidance and permitted notes | Local assignment still works. Generation waits for the owner. |
| Lesson suggestions | Workflow, step, owner feedback and the current proposal | Owner can still edit and decide manually. |

**Selected provider** permits the configured provider and any approved model override for that role. **Local Ollama only** permits the local Ollama adapter. **No model** blocks generation for that task. Guided mode uses no generation service. When setup is blocked for the current provider, chat and case prompts omit saved profile values. Evidence, preferences, owner names and manual text remain separate inputs. [Case protection](Access-Controls.md) can further restrict a review regardless of the selected provider. Restrict all four rows to prevent cloud prompts from all four tasks.

The chief’s chat retains up to 50 turns locally. The model can receive matching chat turns from the last six thread entries. Delegated case titles, Guided replies and older entries without a connection marker are excluded. A change of provider, model, API key, chief override, profile, setup or chat permission starts a new context. Prior turns can remain visible in the app.

**Long-term notes** controls retrieval of private agent notes for case prompts. Turning it off also skips vector ranking. Earlier drafts, case history, approved procedures, skill text and short-term context can already contain related information. Review these separately. This setting cannot recall content already sent.

**Local vector ranking** allows an optional local comparison using the installed model named in `HUSHCREW_LOCAL_EMBEDDINGS`. It requires an allowed case request, enabled notes and a selected Ollama connection. When local ranking is disabled or unavailable, recall can still compare terms locally if notes are allowed. No embeddings are stored by Hushcrew.

**Independent assessment exception.** The second reviewer receives only case metadata, numbered passages, a fixed assessment step and enabled record or date reads. Hushcrew excludes prior drafts, recalled notes, embeddings, earlier messages, profile and custom preferences. The server compares this request against the current source before charging. The chief receives both saved texts only after the independent assessment is complete.

## How a decision is enforced

```mermaid
flowchart TD
    A["Owner action or eligible job"] --> B{"Guided mode?"}
    B -->|Yes| C["Local workflow"]
    B -->|No| D{"Task permits provider?"}
    D -->|No| E{"Chat or setup?"}
    E -->|Yes| C
    E -->|No| F["Hold work"]
    D -->|Yes| G["Check role and allowed data"]
    G --> H{"Valid request and budget?"}
    H -->|No| F
    H -->|Yes| I["Reserve and request"]
    I --> J{"Valid text and current scope?"}
    J -->|No| F
    J -->|Yes| K["Save for review"]
```

The server selects the purpose internally. It checks case permissions before tools and memory retrieval. Before reserving a request, it compares setup answers to the current brief, lesson feedback to an eligible pending proposal and tool results to the authorized record or bundled handbook. The adapter receives only the selected connection’s credentials. The outbound context is limited to 256 KiB of UTF-8 JSON before duplicate evidence text is removed.

### Provider connections and interrupted requests

| Operation | Required checks |
| --- | --- |
| Sign-in and refresh | Each token, discovery or public key reply has a 128 KiB limit and a 15-second deadline. Refresh can retain or narrow the existing grant. An expired owner identity or changed connection stops the next request. |
| Model selection | Catalogs have a 15-second deadline, a 2 MiB limit and at most 4,096 entries. Duplicate selectable identifiers fail the lookup. Before sending a prompt, Ollama must still list the selected model locally. Remote entries and cloud names are excluded. |
| Cloud generation | A complete event stream must contain a successful final response. The final assistant text must match the streamed text. A conflicting response identifier, tool call, refusal, incomplete frame or later output after completion invalidates the draft. |
| Local generation | A finished Ollama reply must contain assistant text. A different reported model, remote model marker, tool call or truncated reply invalidates the draft. |
| Disconnect | The app clears the local connection even if the issuer cannot confirm revocation. Only the configured issuer origin may receive the token. If revocation is unconfirmed, check the provider’s account settings separately. |

Provider reads require the expected media type and uncompressed UTF-8. The app rejects redirects and checks declared and received lengths. Each generation response has a 2 MiB ceiling, including comments and trailing data. Text limits are 300 characters for setup, 450 for a lesson and 6,000 for other replies. A proposed task list must contain one to three printable titles. Invalid lists and unknown passage numbers fail the run. Passing these checks cannot establish that a claim is true. Review source passages before acting.

A paid API response needs a positive token total. If input and output counts are supplied, they must agree with that total and the output may not exceed the requested 1,400 tokens. Plan and local providers can omit counts. A zero in that situation means no tokens were reported. A failed request can still consume the [internal allowance](Phase-G-Budget-Validation.md). A missing or invalid API response leaves its reservation **Unconfirmed** across restart, with the charge unknown. Check the provider’s usage record before reconciling or retrying. The app does not automatically change providers.

## Resume work safely

Changing case permission or either memory setting pauses alert sources and automatic review, cancels future scheduled reviews, holds unfinished jobs and marks queued records for fresh approval. Changing only chat, setup or lesson permissions leaves case automation alone.

1. Check the selected provider and the limits for every role. Reconnect approved alert sources in **Integrations**.
2. Review pending work. Use **Settings → Workspace access → Approve matching queued records** for entries matching the original source and model.
3. Resume held cases individually after checking evidence and any completed draft. Recreate needed schedules. Re-enable automatic or continuous review deliberately.
4. A job blocked by model access spends no model request or retry on the refusal. A failed request that already went out can consume both. Check **Agent runs** before retrying.

These controls govern model prompts and local ranking. Provider sign-in and catalog discovery, MCP browsing, PagerDuty, Slack, backups, exported files and employee evidence sharing have separate controls. A local endpoint relies on the local server and OS configuration. These settings alone cannot guarantee offline operation.

## Custom MCP upgrade

Remove and reconnect older custom servers in **MCP servers**. Verify the address, server name, version and bearer token with the operator. Reconnect after a server identity or protocol version change. The bundled handbook needs no migration.

Hushcrew checks the configured address, server-reported name, software version and protocol version. A custom read must match the resource URI, name and media type seen during discovery. A changed listing requires a refresh. Hushcrew rejects unexpected response URIs, binary data, redirects and compressed replies. HTTP response bodies share a 2 MiB budget per browse session. Discovery shows up to 500 text or JSON resources over at most ten pages. A preview displays up to 12,000 characters. Attaching it requires a single-use, ten-minute ticket bound to the workspace, session, retrieved text and server identity.

### Reading a streamed reply

The owner starts a browse or selects a resource. The server may send the reply as JSON or as server-sent events. A single event can span many HTTP reads, even in the middle of a Unicode character. Hushcrew waits for the event boundary and sends complete events to the SDK as they arrive. It discards an unfinished tail when that stream closes. A new response always starts with an empty buffer.

Hushcrew counts the original response bytes, including comments and line endings. A declared length above the remaining budget ends the session before the body is read. The same limit applies when no length is declared. Invalid UTF-8 or a raw null byte in a complete event also stops the session. A rejected session cannot reconnect or return a preview. The bundled handbook runs locally and skips HTTP entirely.

If a read fails, check the server version, endpoint and access first. Ask the operator to verify the reply's media type, UTF-8 encoding, blank event terminator and size. Large catalogs may need smaller pages or shorter resource descriptions. Refresh the listing before selecting the resource again.

Protocol references include the [MCP transport specification](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) and the [HTML event stream format](https://html.spec.whatwg.org/multipage/server-sent-events.html#parsing-an-event-stream). The 2 MiB limit and strict rejection of malformed event text are Hushcrew policies.

Server metadata is self-reported. A resource can change its contents while keeping its name and URI. Read the preview before using it in a case. Once attached, the text becomes case evidence and can go to the provider permitted for that case. External tools remain display-only.

## What testing covers

The [model policy](../hushcrew/access/model_policy.py), [provider adapters](../hushcrew/integrations/providers.py), [MCP client](../hushcrew/integrations/connectors.py) and [worker](../watch.py) share the local owner and workspace checks. See [provider and MCP tests](../tests/test_connections.py), [workspace tests](../tests/test_workspace.py), [worker tests](../tests/test_watch.py) and the [browser flow](../tests/check_browser.py).

Run the [provider contracts](../tests/test_provider_contracts.py) from the repository root with `python -m unittest discover -s tests -p test_provider_contracts.py`. These tests use a disposable web workspace and intercept HTTP before a socket opens. They inspect the receiving end of all four generation paths, rejected requests, interrupted streams, authorization changes and reservation persistence.

[Control tests](../tests/test_controls.py) cover protection after note deletion and export filtering. Worker tests cover uncertain delivery. Real sign-in and refresh, provider schema compatibility, actual billing, citation quality and independent assessment remain open.
