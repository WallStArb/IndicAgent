---
objective: O2
status: pending
priority: P0
filed: 2026-11-21
source: indicagent-66 gate lane, 2026-11-21 (4,615 members since 2026-09 are inactive instruments)
owner: lead
---

# Massive daily files as the forward feed, with splits

## What

Stage 2 members are mostly inactive instruments, and only active names get canonical bars. Massive daily files are the
forward feed (owner 2026-12-23), with the Alpaca nightly kept as a second raw feed (owner 2026-12-25, below). A forward book, the next daily book and the compute flags all need
bars for every member. Design and rulings: [the feed plan](../../../docs/plans/2026-12-23-massive-forward-feed-plan.md).
Order, lanes and gates: T3 to T9 of [the sequence](../../../docs/plans/2026-12-05-path-to-first-frozen-book.md).

The flags that follow membership are [864](864-compute-flags-follow-current-membership.md) since 2026-12-31.

## State 2026-12-30

The 1d switch ran 2026-12-28 and the lead verified it 12-30 16:00 EST. Record: `logs/lead/650-t5-switch-1228/journal.log`
and `logs/lead/handoff-current.md` (host only). Finished items are cut from this file; `git log -p` on it has their text.

- Migrations 698, 702 to 704, 706 to 709, 711 and 712 applied; `bar_derivation_writer` can read `ohlcv_feed_load_current`.
- Splits recorded: 192 tape rows (AAOX among them), CBSH market and route rows, VIXM, SNDK and SITM redated.
- 1d policy is Massive from 11-16, CRH and FTAI on Alpaca. The derivation over 13,222 symbols
  rescaled the whole history of 181 names, each by a constant, for the splits recorded that morning (146 have bars before
  2025-12-24); no feed or rule change touched a bar before 11-16. A later split rescales history again, so stored bit-exact
  replays of 1d results stop matching.
- Member verdicts written; no name failed the stop class of ledger 2026-12-26a. They expire after 30 hours: rerun before use.
- The [stage 2 amendment](../../../docs/plans/2026-12-25-stage2-massive-forward-policy-amendment-draft.md) is adopted.
  Capture, load, derivation and audit timers are on.
- Feed safety on main: stale captures, excluded names and a partial month refuse the night; whole loads and their
  unresolved names are recorded and the month-end guard reads them; a name in identity doubt gets no new canonical bar.
- SYY and WFRD are cleared (`config/bars/identity_cleared.csv`), reloaded for November and December, and not held.
- 1d holds: 314 (unresolved_load 215, identity_doubt 65, split_doubt 32, unclassified_rescale 2). 5m: identity_doubt 65,
  slot_coverage_gap 44.
- Open against "Done when": canonical 1d stood at 12-24 because the outage stopped the derivations; the next timer run
  should catch up.

## Feed safety left over from before the switch

- [ ] Split gap script: list vendor splits from 10 days before the archive end, match, then report only the window, so a
      later split cannot take an earlier one's stored row (c91c2069c in the `~/backups` bundles has the test).
- [ ] The reconciliation audit fits its 4 h timer gap at the new size. Measured: 1 h 47 min on 2026-12-25 (1,529 active
      names, 4 workers, 2.3 GB) and 3 h 11 min on 2026-12-30 (the 1d part judged 11,439 names in about 1 h 50 min). A bigger
      active set would push it past the gap: log seconds per D7 check, then cut the largest.

## 5m and names that stopped trading (T8, T9)

- [ ] 5m: load the days after 12-03 and the missing tier names (`ops_massive_nightly` passes the tier file; a bare 5m
      apply is refused), policy, grid, then the 5m flag. From todo 753 (dropped 2026-12-31): after the load, recheck the
      grid job's wall time against its 6 h cap (2 h 40 min on 12-25, 12-27 and 12-28; 3 h 34 min on 12-26 and 12-31). If it
      nears the cap, rebuild the time budget from `wip/753-grid-budget` (`docs/operations/branch-archive-stubs.md`).
- [ ] From 753: a symbol that raises while it is read or derived stops the whole grid pass; `services/bar_derivation.py`
      isolates only the write there, while the daily stage isolates each name. Record the symbol as failed and go on.
- [ ] Recording a split re-derives 1d only; nothing re-selects 5m. The nightly audit already finds it: on 2026-12-30 at
      20:05 EST `split_horizon_fresh` failed for exactly the 29 names above and AAOX, of 5,340. Nothing acts on it.
      Proposed 2026-12-30, not built or ruled: a `--reselect-stale-splits` mode of `ops_source_policy`, run by the grid
      unit before `bar_derivation`. It takes the names whose newest `split_horizon_fresh` verdict fails and calls
      `reselect_series` over their whole 5m; the grid's `--changed-only` then re-derives them, their 5m digests having
      moved. Over an APR cap of names it writes nothing and fails. It has its own time limit (or unit), so a hang cannot take the grid's run. Its failure never blocks the grid: the grid runs
      whatever the step returns, and the step reports its own failure (a failed job metric and an error line). A name
      "still fails" only when a failing verdict is newer than its last re-selection; it is then reported, not retried
      nightly. An older verdict says nothing about the re-selected bars. Dry run by default. Candidates come from the verdict, not from `recorded_at`: that
      stamp is the vendor's serve time, so rows added on 12-28 carry 12-24.
- [ ] AAOX has no canonical 5m from 11-16 to 11-30: policy row b2274110 holds it as a hole (ledger 2026-12-17a) and its
      close condition, the split recorded, was met 12-28. Do not only close the row: selection would take the Alpaca bars,
      which are split-adjusted (16x the Massive ones). Give the window a Massive row, or refetch unadjusted Alpaca bars.
      Until then a 5m load of November needs AAOX in `--exclude-file`, because the gate counts its 744 slots as unselected
      and does not expect them.
- [ ] (762) SITM canonical 5m is continuous; close the exception by ledger line and rederive 1h and 15m.
- [ ] Names that stopped trading have no recorded end (112 with a bar on 11-13 and none since 12-16; 4 have
      `listing_end`): a nightly list, each ruled ended, renamed or not traded through one reviewed writer, never
      automatic. From todo 724 (merged 2026-12-31; 31 Alpaca nights stored, 11-16 to 12-30): one session the vendor
      answered with no bars, where a second witness shows volume 0, gets an answered-empty 1d record through the load
      engine (lead ruling 2026-12-01), never a hand insert. Then BOW's two held entries of migration 643 go. Several
      absent sessions in a row are a listing end. Write the rule and the nightly rate in the data-quality doc.
- [ ] Delete `nightly_skipped` when 843's monitor lands.

## Later

- [ ] (761) One CLI to reselect a single name after an operator split row (`--reselect-name SYMBOL --timeframes ...` on
      `write_and_reselect`), exit on `ops_selection_gate --compare --symbols`, refused while a corpus run or
      `ic_measure` is live; test, independent review.
- [ ] (686 hotspot) Split `bar_derivation._run_symbol` into read, classify and write and share the skeleton of
      `_execute_daily` and `_execute_grid`; no function past 100 lines; same D7 and selection-gate results.

## Splits

- Date a split row at the last session before the ex-date (the gap script's rule, which the split auditor shares).
  Never cap it at the archive end: a row dated 11-13 for a later ex-date leaves
  the real step, adds one at the seam, and a second row beside it divides twice. Alpaca bars on the old scale between
  the archive end and the ex-date need their own `alpaca/sip_rth` route row (as SITM).

- [ ] Opus re-review of T3 (the T3 review ran on sonnet, lead 2026-12-25; no record that it ran before the switch). Include `--end-span` and the selection's
      skip of doubted series (both sonnet-reviewed, lead 2026-12-25).

The by-hand procedure is in `docs/reference/gotchas.md`.

## Left from the opus reviews of 2026-12-25

R1, R2, R4 to R8 and F1 to F6 are fixed on main.

- [ ] R3 Mis-stamped rows are dropped and the day still counts as loaded (`massive_flat.py:271`,
  `ops_massive_load.py:549,662-667`). Fail above a small excluded count.

## Recorded splits and the recorded_at guard (review 2026-12-25)

`massive_reference` rows carry the splits page's serve time as `recorded_at`, so the membership build's stale-split
check (`_STALE_SPLITS_SQL`) and derivation's `action_since` test can miss a row inserted after the last derivation.

- [ ] Both compare the time the row was inserted, or the writer stores it; until then re-derive each recorded name
  without `--changed-only`.

## 5m policy and the selection gate

- [ ] 5m policy, non-tier names: a Massive-primary session with no Massive row is held even with an Alpaca
      fallback, so the 186 active names outside `tier_5m` get no new canonical 5m unless each has an
      Alpaca-primary row or joins the Massive load.
- [ ] 5m policy: a Massive-primary open default row leaves `read_seam` (`ops_massive_load`) with no
      non-Massive seam, so a month with any unselected slot exits 3 and is never recorded. Settle with the
      policy row.

## Done when

Every name a book or the forward runner can read has canonical bars each session, splits included; a flagged or
unmapped name is refused loudly, never read as "did not trade".

## Owner 2026-12-25 about 15:1x EST: both feeds

Relayed by the chief to the lead, exact: "we need to use both" and "yes massive raw data shpuld be pulled daily as well
files etc". Supersedes the 2026-12-23 ruling "we shoudl only be using fast Massive data for now": the Alpaca nightly is
re-enabled, and `indicagent-massive-nightly` (with the reference capture an hour before it) is to run daily. Raw load
only; no canonical write and no policy change.

### Found while fixing F1 to F6 (2026-12-25)

- [ ] F4 follow-up, before the first rename span: Alpaca rows served after a later ticker's span are exempt, but the
      nightly asks Alpaca under the symbol, not the span's ticker (same flaw in `vendor_asks`). No such span exists.
- [ ] A split listed on two nearby dates, or a second row more than 10 days off or of another factor, still passes.
      `ops_split_detect.py` and `ops_sip_raw_landing.py` insert outside the writer's nearby-row guard.
- [ ] `ops_massive_split_rows.recorded_split_dates` still counts route corrections (fails safe, blocks a proposal).

Owner 2026-12-26, relayed: "this needs fixing now" (the switch ahead of the daily blend). Open until canonical 1d is at most one
session behind (K2.2).
