---
status: pending
priority: P1
filed: 2026-11-21
source: indicagent-66 gate lane, 2026-11-21 (4,615 members since 2026-09 are inactive instruments)
owner: lead
---

# Massive daily files as the forward feed, with splits

## What

Stage 2 members are mostly inactive instruments, so the old Alpaca nightly covered about 1,500 of them. Since
2026-12-23 Massive daily files are the forward feed (owner; Alpaca pulls stopped). Design, rulings, parts and open
items: [the feed plan](../../../docs/plans/2026-12-23-massive-forward-feed-plan.md). A forward book and the next daily
book both read these bars, and a sealed forward span cannot start without them.

State 2026-12-24: part A (code, dry runs) is on main; no unit is installed. Massive 1d raw is complete from 11-16 to
12-23; 5m raw stops at 12-03 with about 1,950 names. Canonical 1d has about 1,500 names a day since 11-16.
`services/capture_universe.py` exists only on `wip/650-capture-universe` and part C needs it: do not delete the branch.

## Open

- [ ] Before 2027-01-09: 5m daily files after 12-03 on disk ([836](836-dated-massive-pulls-before-the-plan-ends.md) and
      [843](843-whole-market-capture-and-one-freshness-monitor.md) own the pulls).
- [x] Part B: 1d raw catch-up for November and December (raw is complete from 11-16 to 12-23).
- [ ] Before part C: identity flags ruled with an allow list, SYY first (below); a refresh and stale refusal for the
      reference capture; 13 active names with no open span (ACA ACVA BZH CCO CRH FTAI KVUE LXP MSGS PSKY QRVO ROKU WBD);
      unresolved names recorded per night and the month-end guard refusing on them (today a loaded day file counts as
      the answer for every name).
- [ ] Before part C: the split detector (below).
- [ ] Part C: splits, source policy, derivation on the capture set, 5m catch-up, install the units. It changes canonical
      data: see the landing window rule in `PRIORITIES.md`. No month-end after L is built before the catch-up is in
      canonical.
- [ ] (761) One CLI to reselect a single name after an operator split row (`--reselect-name SYMBOL --timeframes ...` on
      `write_and_reselect`), exit on `ops_selection_gate --compare --symbols`, refused while a corpus run or
      `ic_measure` is live; test, independent review.
- [ ] (762) After the policy change, verify SITM canonical 5m is continuous, close the exception by ledger line and
      rederive 1h and 15m.
- [ ] (785) Inactive tier names have no 1d bars after 11-13: confirm the catch-up covers them and rebuild or confirm the
      1d-reading features.
- [ ] `ops_massive_nightly` passes the 5m tier file (a bare 5m apply is refused).
- [ ] With part C (todo 686 hotspot): split `bar_derivation._run_symbol` into read, classify and write and share the
      skeleton of `_execute_daily` and `_execute_grid`; no function past 100 lines; same D7 and selection-gate results.
      Retro check 2026-12-27.

## Splits (merged from todo 649)

The auditor `services/split_feed_auditor.py` runs on its timer (29 distinct days to 2026-12-24, no failure seen) and
alerts exist. SNDK, VIXM and SITM are recorded. It still reads Alpaca's feed and only active names.

- [ ] Fix the active-only filter before part C: part C makes about 11,400 names canonical on unadjusted Massive bars.
- [ ] Move the source to Massive (`scripts/ops/bars/ops_massive_split_gap.py` lists what `corporate_action` lacks: 215
      since 11-16 on 12-23, 1 on an active name). Record none before part C; the Alpaca-seam rows are superseded there.
- [ ] Until part C, do not apply a candidate's date without checking it: `_LAST_OLD_SCALE_SQL` takes the last Massive 1d
      session before the ex-date, and raw now runs past the 11-16 seam. Bound it at the archive end
      (`src/intelligence/bars/archive_end.py`) and remove the bound at part C.
- [ ] AAOX: an unrecorded reverse split of about 1:16 around 12-02 (Alpaca adjusted bars are exactly 16x the Massive raw
      for 11-16 to 11-30). Its 5m 11-16..11-30 is held as a hole by a source-policy row until the split is recorded
      (ledger 2026-12-17a).

The by-hand procedure is in `docs/reference/gotchas.md`.

## Identity flags to rule before part C (2026-12-24)

`ops_massive_identity_check` on the 20261224 capture flags 65 of 13,222 open spans (58 on the 12-19 capture). A flagged
name is left out of every later load until cleared and reloaded by month. SYY (active) is the same security, so clear
it: its 8-K of 2026-12-16 (accession 0001104659-26-137621) is a holding company reorganization, one share for one, same
NYSE symbol, new CIK and FIGI, no split, continuous closes. Its identity span is pinned to the old share class FIGI, so
clearing needs the allow list (or a new span), then a December reload. Only SYY among the flagged names with 1d raw rows
from 11-19 is active. Rerun the check for the full list.

## Done when

Every name a book or the forward runner can read has canonical bars each session, splits included, and a flagged or
unmapped name is refused loudly, never read as "did not trade".

Full text of the Alpaca design (batched asks, G0 to G4, dropped with that feed) is in this file's history:
`git show 940b5d2fa:.planning/todos/pending/650-forward-feed-covers-a-quarter-of-the-stage-2-members.md`, and the 649
record in `git show 940b5d2fa:.planning/todos/pending/649-splits-after-the-massive-seam-need-a-detector.md`.

- [ ] The active flag and the compute universe follow current membership, not the old Alpaca set (owner 2026-12-24, relayed: "our activevshould be near 3000"; no new filter ruled). The chief measured 6,013 members at 2026-10-30 with 1,500 on active instruments. It also limits the tag calibrator. A flag change is a canonical write, so it follows the landing window rule.
  Ruled 2026-12-24 (owner, relayed by the chief at 21:35 EST: "yes to both ..." to "Activate only the members with 5-minute
  data, about 3,000 names?"): the activation set is the `tier_5m` members.
