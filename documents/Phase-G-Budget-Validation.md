# Phase G: internal budget controls

## Local regression checks

Run from the repository root:

```sh
python -m unittest discover -s tests -p test_budget_guard.py
```

These three tests use disposable encrypted workspaces and mocked provider
responses, not API credentials or live provider requests.

| Test | Required outcome |
| --- | --- |
| Timeout followed by reopen | The attempt consumes its internal request and fixed-cent reservation even without a response. A retry at the cap is denied before a provider call. |
| Competing writer and stale state | An occupied writer lock blocks a new request. A stale revision cannot overwrite the persisted reservation. |
| Zero cap | A zero allowance for the role or workspace denies the request before calling the provider. |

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
- Still required: explicit recovery/reconciliation procedures, live-provider
  accounting with user authorization, and representative cost and quality
  measurements. Do not treat these three tests as completion of Phase G.
