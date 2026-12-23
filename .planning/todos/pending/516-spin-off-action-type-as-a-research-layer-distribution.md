---
status: pending
priority: P2
filed: 2026-10-08
source: plan 185-51 (todo 515 option 1; 185-47 admission sweep note on ELE, IESC, MSM, TIGO)
owner: one data-layer plan (schema, d2-v2 rule, research kernel), then release CTVA's hold
---

# Spin-offs as a recorded distribution, not a split; four write names without symbol rows

## What

### 1. A spin_off action type, treated like a dividend in the research layer

CTVA is held since 185-51 (`bar_hold_current`, reason `unclassified_rescale`, factor 39/7, over
2019-05-24..2026-09-30) and frozen at its raw 2026-09-30 bar. Its wrong split row
(`90c2dc47`) is voided. The event: Corteva distributed one Vylor (VYLR) share per CTVA share,
record date 2026-09-24, distribution before the open on 2026-10-01 (Corteva release,
2026-09-14). The share count did not change, so the raw closes are the right bar series and the
-83.8 % first-day return is a distribution, not a loss.

HON, checked 2026-12-22: not the CTVA shape. `corporate_action` row `f7cd5683` (1-for-2 reverse split, factor 0.5, `effective_date` 2026-06-26) is real (8-K 0000773840-26-000084, effective 2026-06-29) and must not be voided. The same morning Honeywell distributed one HONA share per two HON shares, which is not adjusted, so the stored 1d steps from 464.42 to 227.80 across 06-26 to 06-29 (-51%). The raw closes look smooth (232.21, 227.80) only because the two events cancel. Holder return on the split basis: (227.80 + HONA 220.19) / 464.42 - 1 = -3.5%. Yahoo books one net factor 1907:2000 on 06-29. Needed: the spin_off distribution for HONA; until then keep HON out of confirmation-span reads that cross 06-26 to 06-29 (no search-data test is touched). HON had no bar hold when noted.

The treatment (todo 515 option 1):
- `corporate_action` admits `action_type = 'spin_off'` (CHECK; append-only as now) with the
  distribution ratio (VYLR per CTVA share), the ex date and, when known, the distributed value
  (a when-issued or first-session price of the spun-off name). d2-v2 never applies it as a
  split.
- d2-v2 rule for a spin-off: dates before the ex date keep the observations fetched before the
  vendors restated them. Release alone is not enough: today IBKR's latest SMART answers for
  every pre-event date are its 39/7-adjusted ones (refetched 2026-10-08) and d2-v2 serves the
  latest fetch per date, so releasing the hold without this rule applies the rewrite of 1,848
  bars. Volume is never rescaled.
- Research layer: a return whose span crosses the ex date gets the distribution as a total-return
  event, the way `panel.total_return` handles dividends (todo 428). With no distributed value
  recorded, the crossing return is unknown, never zero (the dividend coverage rule).
- Then `ops_split_detect.py --release-hold 72cc2b5e-8af7-4ade-b3da-0a869dc53b41` and a daily dry run on CTVA (expected:
  changed 0 before 2026-10-01, new bars from 2026-10-01 on), apply, D7 canonical_recompute and
  freshness_1d pass on CTVA.

### 2. ELE, IESC, MSM, TIGO

185-47's admission sweep would write rows for 76 names; 72 hold a 1d symbol row, these four hold
none. They are class A on the recent median (1.0) but their whole-history agree share is 0.08,
0.04, 0.44 and 0.05 (ELE's whole-history median ratio is 10): the former class B pattern.
Checked still true 2026-10-08 (no `bar_source_policy` 1d row for any of them; all four active
and compute_1d). Decide each with the 185-37 continuity method (row or not), as 185-49 did for
the 38 head rows.

### 3. d2-v2 reads effective_date one session late

`corporate_action.effective_date` is the last day on the old scale (migration 400, the three
writers, D7's seam checks). `daily_rule._is_current` skips every observation with
`bar_date >= effective_date`, so the effective date itself is treated as new-scale: an
observation of that date fetched before the recording is served without
`pre_split_unrefetched`. Harmless while the escalation re-fetch answers that date (the latest
fetch wins); wrong when it does not. Fix with `>` and a test; no stored bar moves today (CTVA
held, ETHA's one current row has a new-scale answer for 2026-10-05).

## Gate

Before CTVA's hold is released and before the 186-26 rebuild reads CTVA (it reads a frozen series
today, which freshness_1d names).

2026-11-09 vehicle note (lead indicagent-d8): the 186-26 rebuild is superseded by the 186-30/31 corpus rerun at the new pin (rows discarded, migration 569). Gate: before the rerun reads CTVA - same pre-rerun window as the kernel promotions.

## Status 2026-11-24 (todo consolidation pass)

Verified 2026-11-24: item 3 fixed in fe47d2f0a; item 2 obsolete (ELE, IESC, MSM and TIGO each hold 225 Massive-served 1d bars in 2026); CTVA hold `72cc2b5e` is current and CTVA has no canonical 1d bars and no membership.

## Run command and expected cost for the post-step-7 re-verify (prepared 2026-11-25, not run)

Plan: `docs/plans/archive/2026-11-15-516-post-step7-reverify-plan.md` (queries Q1 to Q6, the decision rule and the census). All statements are SELECTs (no insert, update, delete, drop or alter appears in the plan's SQL; checked 2026-11-25). Launch when the heavy slot frees after the pilot, from the repo root:

```bash
mkdir -p logs/massive_step7/post_step7_readiness_20261115
awk '/^```sql/{f=1;next}/^```/{f=0} f' docs/plans/archive/2026-11-15-516-post-step7-reverify-plan.md > /tmp/516_reverify.sql
PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -v archive_end="'2026-11-16'" -a -f /tmp/516_reverify.sql 2>&1 | tee logs/massive_step7/post_step7_readiness_20261115/516_result.txt
```

Cost. Q1 to Q4 and Q6 are point reads on one symbol or a handful of rows, and Q5 reads four symbols: seconds in total. The census (last statement, no expected value) is the only expensive one: its plan is a window over `market_data_ohlcv` with a merge append across the compressed chunks (planner estimate 361.8M rows scanned, total cost 39.1M units, not measured), so it can take many minutes and competes with a heavy job for I/O. Run it last and alone: put it in its own file with `SET statement_timeout = '30min'`, or join it to `universe_membership` names as the plan allows, and do not start it while a pilot, stage_1d or counted run is live. Then record the result lines and the follow-up todos as the plan's Outputs section says, and strike the stale parts of this todo.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

CTVA is held with no 1d bars or membership. Add a `spin_off` action type and a research-layer distribution event (unknown, never zero) before release; measure the general spin-off class across members. Items 2 and 3 are done (fe47d2f0a); the CHECK constraint still admits only split, reverse_split and void.

## Proposed, not ruled: mask other distributions until a table holds them (2026-11-17, todos 622, 628, 629)

A spin-off or a distribution of another share class (examples: ATRO 2026-06-15, ABT 2013-01-02, DELL 2021-11-02, HPQ 2015-11-02, POST 2022-03-11, XPO 2021-08-02) lowers the held line with no split and no cash dividend, so total return across it is unknown, never zero. Not built (nothing under `src/intelligence/research/` reads the list):

- Mask: the break session, and every multi-session target or feature window containing it, is missing for that name. No ratio is fitted to the price step.
- One source for the mask, which does not exist yet. `config/corporate_actions/sweep_dispositions.csv` mixes distributions with real moves, reversals, coverage holes and reused tickers (a blank `class` means `real_move`, and spin-offs are blank), so masking from it would delete real returns; `spin_off_exclusions.csv` lists distributions it lacks (AIG, ASH~0D0Y81M1, WY, XRX). Before any reader is built: an explicit `distribution` class, or one merged list from both files. Names and sessions masked are disclosed per run.
- The data fix is a `distribution_event` table (record date, ex date, ratio, distributed security) with value from that security's first close, behind the identity map. When the masked windows return with a total return, it is a methodology ledger entry, because counted tests move. Any kernel edit carries `tools/gate.py`. Settle first whether it is that table or the `spin_off` action type of item 1; the two record the same facts.

- [ ] Lead ruling 2026-12-23: the distribution mask comes from the spin_off action type on `corporate_action`, not a second `distribution_event` table; `sweep_dispositions.csv` is not a source (it mixes real moves, reversals and coverage holes with distributions).
