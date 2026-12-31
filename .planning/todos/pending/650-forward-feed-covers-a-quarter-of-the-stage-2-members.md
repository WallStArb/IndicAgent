---
objective: O2
status: pending
priority: P0
filed: 2026-11-21
source: indicagent-66 gate lane, 2026-11-21 (4,615 members since 2026-09 are inactive instruments)
owner: lead
---

# Massive daily files as the forward feed, with splits, and flags that follow membership

## What

Stage 2 members are mostly inactive instruments, and only active names get canonical bars. Massive daily files are the
forward feed (owner 2026-12-23), with the Alpaca nightly kept as a second raw feed (owner 2026-12-25, below). A forward book, the next daily book and the flags below all need
bars for every member. Design and rulings: [the feed plan](../../../docs/plans/2026-12-23-massive-forward-feed-plan.md).
Order, lanes and gates: T3 to T9 of [the sequence](../../../docs/plans/2026-12-05-path-to-first-frozen-book.md).

Owner 2026-12-24, relayed: "our activevshould be near 3000"; no new filter ruled; then (relayed by the chief at 21:35
EST) "yes to both" to "Activate only the members with 5-minute data, about 3,000 names?": the activation set is `tier_5m`. The active flag and the compute universe
follow current membership, not the old Alpaca set. It also limits the tag calibrator. A flag change is a canonical write,
so it follows the landing window rule.

## State 2026-12-30

The 1d switch ran 2026-12-28 and the lead verified it 12-30 16:00 EST. Record: `logs/lead/650-t5-switch-1228/journal.log`
and `logs/lead/handoff-current.md` (host only). Finished items are cut from this file; `git log -p` on it has their text.

- Migrations 698, 702 to 704, 706 to 709, 711 and 712 applied; `bar_derivation_writer` can read `ohlcv_feed_load_current`.
- Splits recorded: 192 tape rows (AAOX among them), CBSH market and route rows, VIXM, SNDK and SITM redated.
- 1d policy is Massive from 11-16, CRH and FTAI on Alpaca. Derivation over 13,222 symbols changed no bar before 11-16.
- Member verdicts written; no name failed the stop class of ledger 2026-12-26a. They expire after 30 hours: rerun before use.
- The [stage 2 amendment](../../../docs/plans/2026-12-25-stage2-massive-forward-policy-amendment-draft.md) is adopted.
  Capture, load, derivation and audit timers are on.
- Feed safety on main: stale captures, excluded names and a partial month refuse the night; whole loads and their
  unresolved names are recorded and the month-end guard reads them; a name in identity doubt gets no new canonical bar.
- SYY and WFRD are cleared (`config/bars/identity_cleared.csv`), reloaded for November and December, and not held.
- 1d holds: 314 (unresolved_load 215, identity_doubt 65, split_doubt 32, unclassified_rescale 2). 5m: identity_doubt 65,
  slot_coverage_gap 44.
- Open against "Done when": canonical 1d stood at 12-24 because the outage stopped the derivations; the next timer run
  should catch up. No flag has been applied (1,529 active).

## Feed safety left over from before the switch

- [ ] Split gap script: list vendor splits from 10 days before the archive end, match, then report only the window, so a
      later split cannot take an earlier one's stored row (c91c2069c in the `~/backups` bundles has the test).
- [ ] 13 active names with no open span ruled (CRH and FTAI have Alpaca policy rows since 12-28): ACA ACVA BZH CCO CRH FTAI KVUE LXP MSGS PSKY QRVO ROKU WBD.
- [ ] The reconciliation audit fits its 4 h timer gap at the new size (it took 2 h 34 min on 2026-12-24 for 1,529 active
      names).
      The 2 h 34 min run was a full digest sweep (`intraday digest_fresh` 8,018 s), which the audit does only every
      `intraday_full_sweep_days` (7); size the gap against that night (about 4.5 h linear at 2,755 names, an estimate)
      and against a normal one, and cut the sweep night first. The dead-check deletion does not count toward it.
      Code (2026-12-24): the weekly sweep night is gone, each name is rechecked in full every 7 days on its own turn.
      Estimate at 3,000 active names: about 3 h 05 min, from small samples. Open until a run at the new size is timed.
      Measured 2026-12-25 (journal, first full run on the rotating recheck, 1,529 active names, 4 intraday workers):
      1 h 47 min wall, 2 h 49 min CPU, 2.3 GB peak. D7 checks and the 1d report 41 min (of it 1d verdicts about
      11 min by its own seconds column), intraday report 65 min. Linear to 2,755 names is about 3 h 10 min, inside
      the gap; that assumes every part scales with names, not measured. Next: log seconds per D7 check (the 30 min
      with no breakdown), then cut the largest.
- [ ] Flag owner, built (on main as 06725fc03). One writer derives the flags from the newest built month and refuses a
      stale one. Its review covers every reader that widens: the Yahoo dividend writer, the reconciliation, regime
      coverage and classification audits, the split auditor, the tag calibrator, and `_DAILY_UNSEEN_SQL` in
      `research/snapshot.py` (the frozen daily residual universe, so a change there is disclosed).

## 5m, membership and flags (T6, T8, T9)

- [ ] First 1d flags from the newest built month, 2026-10-30, with the Yahoo dividend timer stopped or pinned first: it
      writes for every active name and the 442 panel reads its rows.
- [ ] After the 442 read: November and December membership builds, then the flags again. Before the read a November row
      makes 442's S0 refuse, because a new member has no 1d feature batch.
- [ ] 5m: load the days after 12-03 and the missing tier names (`ops_massive_nightly` passes the tier file; a bare 5m
      apply is refused), policy, grid, then the 5m flag.
- [x] The splits recorded 12-28 reached canonical 5m, 15m and 1h of 29 names on 2026-12-30 (lead approval; before that
      only their 1d was re-derived). 5m over raw changes scale only at recorded splits and its closes agree with 1d.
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
- [ ] (785) The 1d catch-up covers the inactive tier names. Their 1d-reading features are rebuilt after the 442 read.
- [ ] Names that stopped trading have no recorded end (112 with a bar on 11-13 and none since 12-16; 4 have
      `listing_end`): a nightly list, each ruled ended, renamed or not traded through one reviewed writer, never
      automatic. Takes over todo 724, whose 30-Alpaca-night gate cannot be met (sweep 2026-12-24).
- [x] Migrations 700 (one of its two keys checked, gone) and 701 are applied (read 2026-12-30).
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

## Before `--apply` of the flags

Built (on main as 06725fc03), migration 699 applied, no flag applied: `services/instrument_flags_writer.py` (dry run by default, migration 699) replaces
the promote script.

- [ ] Canonical 5m of the new tier names stops at 11-30 (the 5m item above); 1d was done by the switch.
- [ ] Rerun the split gap file: 215 splits were missing on 12-24, 192 tape rows and CBSH went in on 12-28. The writer holds the names the gap file lists; it cannot see the 74 on tickers no span covers.
- [ ] The Yahoo dividend writer asks for the symbol itself (`yahoo_symbol`), so those 287 fail or answer for nothing, over its 5% failure cap. Map by span first.
- [ ] The 2026-11-30 month-end cannot be built before the 442 read: use `--accept-month 2026-10-30`, or wait for the build.
- [ ] The 27 active names without the daily flag (action sheet 6.6) stay excluded through `alpha.universe.flags_excluded_names` until the owner rules.
- [ ] `ops_member_verdicts_1d --apply`, then the gap file, then the flags, in one window (the first two expire after 30 hours). The writer does not read the 1d acceptance of the switch: it requires a bar on every session since the membership month-end itself. That check does not see a partial intraday day.
- [ ] 139 new tier names (682 for every member) have features and no regime label, none of them short history: the regime auditor fails nightly until they are fixed or registered.
- [ ] The 28 names that lose the daily flag: CRH and FTAI still trade and have no open span, CTVA and SCCO are off canonical under a hold, OKE restarted its history on 2026-09-01.
- [ ] Ruling: the 1,471 names have no classification row, and the vendor serves none.
- [ ] `family1_*` (h2, h4, h8, h26, intraday periodicity) and `family2_overnight_intraday` read `universe: compute_eligible` (233 names at preregistration); after `--apply` a replay resolves about 3,000. Pin their names without moving a spec hash first.
- [ ] The nightly audit's `_grid_checks` over about 2,700 compute names: up to 5 h (estimate, not measured).
- [ ] DBB and the other regime-model peers outside the tier get no Massive 5m: add them to the Part C 5m load list.
- [ ] Explain the daily-flag clears before any `--apply`: 20 of the 28 have never been a member in any month (ROKU, WBD, OKE, CRH, KVUE, DHC, PBFS among them, with years of daily bars), which looks like a membership defect. Also give the writer an APR limit on clears: a too-small build that matches its own count would clear every other name (sonnet review 2026-12-25).
- [ ] Also from that review: a split with a later execution date is not in a gap file that stays valid for 30 hours; a name failing both gates reports only its 1d reasons; rolling back a run that cleared flags grants again with no gate; `ops_minute_cache_load.py` and `ops_minute_cache_check.py` select on `compute_eligible` and widen after apply.
- [ ] Opus re-review of the flag writer before the first `--apply` (the landing re-review was sonnet; lead 2026-12-25).
- [ ] Independent review and the landing window rule (activation widens the nightly 1d derivation and the dividend writer).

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
unmapped name is refused loudly, never read as "did not trade"; and the flags follow the newest built month.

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
