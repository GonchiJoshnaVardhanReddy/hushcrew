# Phase G: internal budget controls

## Local regression checks

Run from the repository root:

```sh
python -m unittest discover -s tests -p test_budget_guard.py
```

The checks use disposable encrypted workspaces, recording adapters and fictional usage figures.

| Test | Required outcome |
| --- | --- |
| Timeout followed by reopen | The attempt consumes its internal request and fixed-cent reservation even without a response. A retry at the cap is denied before a provider call. |
| Competing writer and stale state | An occupied writer lock blocks a new request. A stale revision cannot overwrite the persisted reservation. |
| Zero cap | A zero allowance for the role or workspace denies the request before calling the provider. |
| Concurrent owners | Two simultaneous drafts competing for the last allowance cause exactly one provider call. |
| Team review and retry | Reserve all remaining roles and cents under the writer lock. After a failed handoff, reuse the two saved stages. Worker retries count toward one job ceiling. |
| Restore | Require fresh owner reconciliation before cloud selection or model discovery. Reject stale months, lower totals and missing confirmation. |
| Local embeddings | Count a local batch separately. If ranking fails, keep the selected local model and fall back to keyword matching. |

## Reading the budget

**Edit limits** sets an optional estimate per API request and a separate internal reservation. A blank estimate means unknown. The default team job cap is nine requests across at most three worker attempts. Each attempt can use at most three generations. A manual review after a hold starts a new attempt under the current limits.

Each generation leaves a receipt in the encrypted activity log with the role, step, provider type, reservation, optional estimate and token report. A missing response stays unconfirmed. Local embedding batches use a separate counter. Older records lack per-attempt receipts. **Reconcile usage** records owner-checked charges for the UTC month and preserves spent capacity. Later API attempts remain outstanding until the next check. Keep human review time in the evaluation record.

## Limitations and release conditions

- Reserved cents are a configurable internal allowance, not actual or estimated
  invoice charges. Zero reported tokens after an interrupted request does not
  mean zero provider charges; cost remains unknown.
- The writer-lock collision exercise is a local synthetic contention check, not
  a deployed concurrency stress test.
- An older backup cannot know about charges incurred after it was created.
  Before reconnecting a paid model, reconcile its current billing period and
  internal allowance against trusted records; do not rely on restored totals
  as an invoice ceiling.
- Live-provider accounting, independently labeled quality comparisons and representative cost measurements still require authorization and suitable records. No automatic provider switching or invoice synchronization is enabled.
