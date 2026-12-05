# Path to the first counted test

Status: operative, condensed 2026-11-25 and refreshed 2026-12-05 (the 2026-11-03 task lists, the 584
item list and the IBKR-era amendments are history: `git log -p -- docs/plans/2026-11-03-path-to-first-counted-test.md`,
last full text at `ec7d5c950`). The lead keeps it current. The steps after the counted answer are in
`docs/plans/2026-12-05-path-to-first-frozen-book.md`.

**Goal:** hypothesis tests on real data that the research runner counts, on a corpus that passes the data gate, under the written universe and vintage the owner approved. Since the owner's order of 2026-12-03 the first target is the IC of every stored feature at every timeframe (1d, 1h, 15m, 5m).

## What stands

- Canonical bars: Massive from 2003-09-10 to the archive end 2026-11-16, then Alpaca SIP; no IBKR (todo 600 owner ruling, ledger E22). Targets come from `panel.forward_returns` (open to open).
- Universe: the stage 2 membership (todo 609, `docs/plans/2026-11-13-stage2-universe-preregistration.md`, frozen with dated amendments), 12,857 securities over 1,042,561 membership rows, rule and 2,950 member floor as recorded there.
- Price-derived 1d families run through S0 to S8 today, with no stored feature column. The E21 lift of 2026-11-22 covers that class; feature-vector families are lifted by the 2026-11-28a ruling; a family on a new data source needs its own clean-data ruling.
- Global constraints: one pin move, one rerun (every stored-value change lands before the pin moves); nothing launches on a red gate; every code landing runs /simplify, /review and the suite exit code; costs never enter a test statistic (E15 to E18); fit validity decides K, never returns.

## The live chain

1. Data gate: scope 1d passes (todo 609 s0 to s8). Scope all passes after the 5m tier load of 3,810 names with its proofs and the gate rerun (`chain-post-ic`).
2. The batch-723 landing (todo 723, the B2 step of `logs/lead/landing-runbook-batch-723.md`) and its migrations, then the scope-all pin and pilot.
3. The scope-all run: the stage through `feature_complete` (the intraday stage starts by 2026-12-08 12:00Z, owner deadline), then the IC measure over every timeframe.
4. Counted: the StepM battery at block 126 (todo 698), the intraday records (1h 820, 15m 1,224, 5m 1,230, each declared before its record) and one `select_books --battery` read over all 4,898 vintage_1 attempts, in `docs/plans/2026-12-04-post-alltf-ic-sequence.md`.

## Counted so far

vintage_1 holds 1,624 counted attempts, all from the 1d sweep recorded 2026-12-04 (ledger 2026-12-03i, disclosure 2026-12-04a); the count restarted at zero on 2026-12-03 (ledger 2026-12-03b). No selection read exists: the battery and the final read are pending. Nothing is promoted.

## Review focus kept

1. A pin move with an item still open stores the old value silently: check every row reads landed and `git log` matches before the pin is taken.
2. The universe must not drift between the rerun and the test: the family spec cites the frozen universe by hash.
3. Looks counted against the wrong vintage inflate or forgive the multiple-testing burden: the vintage ruling is recorded in the methodology-change ledger before a family runs.
4. A worker editing a file another worker owns loses hunks: assignments name file sets and the lead re-verifies `git status` on every landing report.
5. A sweep declares its `n_looks` from the registry before it records (ledger 2026-12-03i): the 2026-12-03 refusal cost 3 h 19 min.
