# G0, measuring Alpaca's batched bars ask (archive stub)

Date: 2026-12-02, archived 2026-12-24 (todo 827). Never run; the owner dropped the Alpaca feed on 2026-12-23. The
probe script and its test went with it.

Idea worth keeping: before batching any vendor's multi-symbol request, measure the symbol cap, whether the page
limit counts across symbols or per symbol, and whether a page boundary can split one symbol's bars; store every
answer and stop at the first auth or rate-limit refusal.

Full text: `git show e7206d545:docs/plans/2026-12-02-alpaca-batched-ask-g0-measurement.md`; script
`git show e7206d545:scripts/ops/bars/ops_alpaca_batch_probe.py`.
