# G0: measuring Alpaca's batched bars ask (archive stub)

Date: 2026-12-02, archived 2026-12-26 (todos 650 and 826). Never run. Closed 2026-12-23 when the owner dropped the Alpaca feed,
and the probe script was deleted on 2026-12-25. The owner turned the Alpaca nightly back on the same day, so the
questions apply again if anyone batches its requests.

Questions to measure before batching `/v2/stocks/bars`:

- The largest symbol list one request takes, and whether an oversized list is refused or silently drops names.
- Whether the 10,000-bar page limit counts across all symbols or per symbol.
- Whether a page boundary can split one symbol's bars. If it can, write per-symbol ledger rows only at the batch's last page.
- Latency of a full page and a short one, against the nightly's deadline.
- Whether a symbol with no bars is absent from the answer or present and empty; record `no_data` per symbol, never infer it.
- Control: the batched answer for a symbol equals its single-symbol answer, bar for bar. A mismatch stops the design.

Batch size rules: at 1d, 0.8 times the smaller of the measured cap and the names that fit one page; at 5m, 0.8 times the names that
fit one page at 330 bars a name (about 24), or the cap rule if the limit is per symbol.

Probe rules: names in hash order, never by returns; stop at the first 401, 403 or 429; cap 120 requests; store every answer with
its hash.

Full text: `git show 2482870a4:docs/plans/2026-12-02-alpaca-batched-ask-g0-measurement.md`. Script: `git show
94fa39489^:scripts/ops/bars/ops_alpaca_batch_probe.py`. Parent design:
`docs/plans/archive/2026-11-29-batched-capture-and-forward-identity-design.md`.
