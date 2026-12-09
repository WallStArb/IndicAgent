---
objective: O3
status: pending
priority: P2
filed: 2026-12-04
source: harness retro 2026-12-04, shape C (logs/lead/retro-2026-12-04.md); lead indicagent-e2 ruling 2026-12-04
claimable: true
claimable_after: the intraday stage starts (key freeze and "no new gate tooling" hold until then)
---

# Derive a sweep's n_looks with a tool, and check the ledger against it before measuring

## What

A sweep record declares its n_looks in the ledger and refuses before any write when the
declaration differs from its batch (E21 rule 6). The refusal comes only after the measurement. On
2026-12-03 the 1d record refused on declared 1,888 != batch 1,624 after 3 h 19 min (19:19Z to
22:38Z), and the timeline moved about 4 h (3208dd09b, ledger 2026-12-03i). The declaration was a
bound over the stored width: 2 x 236 admitted columns x 4 horizons. The intraday plan quoted the
same kind of bound (305 columns, 4,880 looks), and a registry derivation replaced it before any
record ran (68, `logs/lead/ledger-draft-intraday-nlooks.md`: 1h 820, 15m 1,224, 5m 1,230).

The derivation is a rule: a column is measurable at a timeframe when it is a stored feature
column with a `feature`-domain concept row, admitted by the recorder's `_inadmissible`, not
declared `not_applicable` at the timeframe, and not timestamp-only. n_looks = 2 x measurable x
horizons. At 1d it gives exactly the batch the record measured (2 x 203 x 4 = 1,624).

## Scope

1. `tools/sweep_nlooks.py <tf> [--ref <sha>]` prints n_looks and the excluded columns by reason,
   from the registry at the given commit. It reuses the recorder's admission code, not a copy.
2. A test: at 1d on the current registry the tool returns 1,624 and the 33 columns ledger
   2026-12-04a names.
3. The sweep chain refuses before its smoke unless the ledger's `<tf> n_looks = N` equals the
   tool's output at the pinned head. The recorder keeps its own refusal as the backstop for
   data-dependent unmeasured cells.

## Status

Scope items 1 and 2 landed (tool, `--horizons`, empty-plan refusal; reviewed by an opus subagent, FIX items applied). The registry is the code the checkout imports, so the item 3 precheck runs the tool from the worktree at the pinned head and passes the recorder's `--horizons`; item 3 is still owed and the claim stays.

Item 3 built (indicagent-17, 2026-12-06, `origin/wip/732-precheck`; lands after chain DONE, the launcher edit is outside the chain window): `scripts/ops/ic_sweep_launch.sh` refuses `dry-run` and `record` before any bar is read unless (a) the sweep worktree's `rebuild_code_key` equals the run's recorded `corpus_run.code_key` (the stored batches were written under the code that reads them; lead rule of the todo 44 group 1 review: rebuild before any sweep) and (b) when the job carries `--declared-n-looks`, it equals `tools/sweep_nlooks.py --tf 1d --json` at the sweep worktree's head with the same `--horizons` (skipped for a `--features` subset, where the recorder's own backstop stays). Pure judges `sweep_key_judge`, `sweep_nlooks_judge`, `job_arg_value` and launch-path tests in `tests/unit/test_ic_sweep_launch.py`.

Landing note from the review: `origin/wip/b2-prestage-held` and `origin/wip/landing-b2` rework `ic_sweep_launch.sh` to take `--tf <tf>` (TF); the precheck already reads `${TF:-1d}`, so whichever branch lands second keeps that variable name or an intraday record would be compared with the 1d derivation. The key check refuses any sweep worktree whose `rebuild_code_key` differs from the run's, so after the re-pin a sweep runs at or after the run's code with no closure edits between (an older worktree also needs `tools/sweep_nlooks.py`).

## Done when

- The tool and its test are on main, and the chain precheck is in the next armed sweep chain.
- An independent review converges (the precheck gates a run start).

## Prediction (checked at the first sweep after it lands)

Records refused on declared != batch: 1 so far, then 0.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-12-04, P2, claimable after the intraday stage starts (lead indicagent-e2 ruling, harness retro 2026-12-04 shape C): `tools/sweep_nlooks.py` derives a sweep's n_looks from the registry (measurable columns x horizons x 2; reproduces the 1d batch of 1,624), and the sweep chain refuses before its smoke unless the ledger declaration equals it, instead of the recorder refusing after hours of measurement (the 03i refusal cost 3 h 19 min). The first harness item after the intraday stage starts.
