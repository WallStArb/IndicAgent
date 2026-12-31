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
forward feed (owner 2026-12-23; Alpaca pulls stopped). A forward book, the next daily book and the flags below all need
bars for every member. Design and rulings: [the feed plan](../../../docs/plans/2026-12-23-massive-forward-feed-plan.md).
Order, lanes and gates: T3 to T9 of [the sequence](../../../docs/plans/2026-12-05-path-to-first-frozen-book.md).

Owner 2026-12-24, relayed: "our activevshould be near 3000"; no new filter ruled; then (relayed by the chief at 21:35
EST) "yes to both" to "Activate only the members with 5-minute data, about 3,000 names?": the activation set is `tier_5m`. The active flag and the compute universe
follow current membership, not the old Alpaca set. It also limits the tag calibrator. A flag change is a canonical write,
so it follows the landing window rule.

State 2026-12-25: 6,013 members at 2026-10-30, 1,500 of them active, 2,755 in `tier_5m`. The 4,513 inactive members have
no canonical 1d after 11-13. Massive 1d raw is complete from 11-16 to 12-23; Massive 5m raw stops at 12-03 and holds 1,461
of the 2,755, while the 5m files are on disk through 12-23 (843). No unit is installed.

## Before the switch (T3, T4)

- [ ] Identity flags ruled with a reviewed allow list, SYY first (below); a night status when an active or tier name is
      excluded.
- [ ] A daily `tickers_active` and splits capture, and a refusal when the newest is stale.
- [ ] Unresolved names recorded per night; the month-end guard refuses on them (today a loaded day file counts as the
      answer for every name).
- [ ] A flagged name with raw rows already loaded gets no new canonical bar: record the doubt as a `bar_hold` reason (a
      CHECK migration like 552) and make the month-end guard refuse on it, never excuse it as held (sweep 2026-12-24;
      8 members at 2026-10-30 among 48 flagged names with raw 1d rows).
- [ ] A load that failed or stopped part way is asked again: record completion per timeframe and month on exit 0 only,
      read by the nightly window and the guard, replacing the `max("timestamp")` window and the any-row rule (sweep
      2026-12-24; a month boundary can skip the remaining names for good).
- [ ] 13 active names with no open span ruled: ACA ACVA BZH CCO CRH FTAI KVUE LXP MSGS PSKY QRVO ROKU WBD.
- [ ] Split auditor on Massive and every mapped name: on main as 96453d39e, reworked by d8a8fbffe and 987e70983 (migration 698). Still
      open as of 2026-12-25: CBSH's 5% stock dividend recorded and the daily splits capture running (the repo holds its
      unit and timer, `indicagent-massive-reference-capture`; install state not checked).
  The auditor is on main; c91c2069c is not to be landed, and its remaining fix is redone per the note below. As of
  2026-12-25: the 02:45 timer runs the auditor from the shared checkout and would exit 1 nightly without the daily splits
  capture (path plan T3 gate), and 698 is not applied.
  Note 2026-12-30 (c91c2069c; branch removed 2026-12-30, commit in ~/backups bundles; its first two commits are on main as 96453d39e and
  d8a8fbffe): the split gap script lists vendor splits from the archive end only, so the stored row of an earlier split
  with the same factor within 10 days can be taken by a later one and hide it. Fetch from 10 days earlier, match, then
  report only the window (c91c2069c has the test). The gap file also only counts splits on tickers no span covers; it
  does not list them. Open by reading the code; not tested.
- [ ] Split auditor review findings (2026-12-24, `ebeb747a1` does not land as is): one split row satisfies every later
      same-factor split of the name (consume each effective date and factor once); unmapped names are a count at exit 0
      (list those that are instrument symbols, fail on an active name with no span); names held by the `is_active` filter
      stay green (judge by membership and flags at the switch); landing needs the splits capture unit, the CBSH row and
      migration 698, or it is red at once.
- [x] Derivation and the 1d audit read the capture set (on main, 5d25e8d97; c66d0cb54 then widened 1d derivation to
      every name Massive serves).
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
- [ ] A dated amendment to the stage 2 preregistration for the Massive policy
      ([draft](../../../docs/plans/2026-12-25-stage2-massive-forward-policy-amendment-draft.md), not adopted).
- [ ] Flag owner, built (on main as 06725fc03). One writer derives the flags from the newest built month and refuses a
      stale one. Its review covers every reader that widens: the Yahoo dividend writer, the reconciliation, regime
      coverage and classification audits, the split auditor, the tag calibrator, and `_DAILY_UNSEEN_SQL` in
      `research/snapshot.py` (the frozen daily residual universe, so a change there is disclosed).

## The switch and the flags (T5, T6, T8, T9)

- [ ] 1d: splits recorded, policy, derivation on the capture set. No month-end after L is built before this is in canonical.
- [ ] First 1d flags from the newest built month, 2026-10-30, with the Yahoo dividend timer stopped or pinned first: it
      writes for every active name and the 442 panel reads its rows.
- [ ] After the 442 read: November and December membership builds, then the flags again. Before the read a November row
      makes 442's S0 refuse, because a new member has no 1d feature batch.
- [ ] 5m: load the days after 12-03 and the missing tier names (`ops_massive_nightly` passes the tier file; a bare 5m
      apply is refused), policy, grid, then the 5m flag.
- [ ] Units installed, derivation after the 12:00Z load.
- [ ] (762) SITM canonical 5m is continuous; close the exception by ledger line and rederive 1h and 15m.
- [ ] (785) The 1d catch-up covers the inactive tier names. Their 1d-reading features are rebuilt after the 442 read.
- [ ] 1d acceptance (T5): `ops_selection_gate --compare` rejects 1d. Both verdict writers judge a captured name to the
      last delivered session unless it has a `listing_end` row. Stopped names fail until each is ruled, and T5
      acceptance lists every failure with its evidence (ledger 2026-12-26a).
- [ ] Derive the capture set plus names whose span was live in an unbuilt month plus names with a split newer than
      their 1d digest, or the month-end build refuses on stale splits (`ACP~017VSC04`, `FBYDP`, `MTEKW` today; sweep
      2026-12-24).
- [ ] Names that stopped trading have no recorded end (112 with a bar on 11-13 and none since 12-16; 4 have
      `listing_end`): a nightly list, each ruled ended, renamed or not traded through one reviewed writer, never
      automatic. Takes over todo 724, whose 30-Alpaca-night gate cannot be met (sweep 2026-12-24).
- [x] Delete the audit checks on dead feeds (`route_disagreement`, `adjusted_vs_trades`, `partial_daily`, `late_heads`,
      `listing_venue_coverage`, `unconfirmed_empty`) with their tests (sweep 2026-12-24). Other facts identical old
      against new on samples (12 names 1d, 15 intraday; the lineage read stubbed in both), not on a whole run.
- [ ] Apply migration 700 (drops their APR keys) once the main checkout runs the new audit; 701 any time.
- [ ] Delete `nightly_skipped` when 843's monitor lands.

## Not needed for the switch, after it

- [ ] (761) One CLI to reselect a single name after an operator split row (`--reselect-name SYMBOL --timeframes ...` on
      `write_and_reselect`), exit on `ops_selection_gate --compare --symbols`, refused while a corpus run or
      `ic_measure` is live; test, independent review.
- [ ] (686 hotspot) Split `bar_derivation._run_symbol` into read, classify and write and share the skeleton of
      `_execute_daily` and `_execute_grid`; no function past 100 lines; same D7 and selection-gate results.

## Splits

SNDK, VIXM and SITM are recorded for the Alpaca seam and are superseded at the switch. On the 20261224 capture, 216
splits since 11-16 are unrecorded (1 on an active name) and 74 are on tickers no span covers. Record none before the
switch.

- CBSH (todo 649; lead ruling 2026-12-26: the issuer's declaration is an accepted witness). 5% stock dividend,
  declared 2026-10-30, record date 12-01, payable 12-22
  ([release](https://investor.commercebank.com/news-info/financial-news-releases/press-release/2026/Commerce-Bancshares-Inc--Declares-Stock-Dividend-and-Quarterly-Cash-Dividend-on-Common-Stock/default.aspx),
  read 2026-12-26; it states no ex-date, the lead's ex 12-01 is the record date and matches the canonical step
  53.73 to 49.92). Not written yet: record with the step 6 splits, dated 11-30, factor 1.05: the market row
  (`massive/sip_flat`) and its `alpaca/sip_rth` route row together, since Alpaca raw through 11-30 is on the old
  scale. From 12-01 both raw series are on the new scale. Todo 649 (migration 698) lands in that window.
- Date a split row at the last session before the ex-date (the gap script's rule, which the split auditor shares).
  Never cap it at the archive end: from 11-16 canonical is Alpaca, and a row dated 11-13 for a later ex-date leaves
  the real step, adds one at the seam, and a second row beside it divides twice. Alpaca bars on the old scale between
  the archive end and the ex-date need their own `alpaca/sip_rth` route row (as SITM).
- AAOX: an unrecorded reverse split of about 1:16 around 12-02 (Alpaca adjusted bars are exactly 16x the Massive raw
  for 11-16 to 11-30). Its 5m 11-16..11-30 is held as a hole by a source-policy row until the split is recorded
  (ledger 2026-12-17a).

- [x] Raw to canonical selection (`bar_selection.select_and_write`) leaves a series in identity doubt as it is,
      neither written nor retracted; only the ruling's own `ops_source_policy.py --add/--close` selects it while held.
- [x] A way to end a confirmed reassigned span: `ticker_entity_map_writer --end-span SYMBOL --ticker T --valid-to DAY
      --reason TEXT` (rehearsal unless `--apply`; `--valid-to open` reopens). Then a source-policy row over the raw
      rows it counts, and `ops_split_detect --release-hold` of both the 1d and 5m holds.
- [ ] Apply migrations at the switch (T5), not before (lead 2026-12-25): 702 before the Massive nightly or any
      month-end after 11-10, 703 before any load with `--identity-file` (else the first hold is rejected), 704 optional
      (default 1 day).
- [ ] Opus re-review of T3 before the 1d switch (after 2026-12-28; the T3 review ran on sonnet, lead 2026-12-25). Include `--end-span` and the selection's
      skip of doubted series (both sonnet-reviewed, lead 2026-12-25).

The by-hand procedure is in `docs/reference/gotchas.md`.

## Identity flags to rule (2026-12-24)

`ops_massive_identity_check` on the 20261224 capture flags 65 of 13,222 open spans (58 on the 12-19 capture). A flagged
name is left out of every later load until cleared and reloaded by month. SYY (active) is the same security, so clear
it: its 8-K of 2026-12-16 (accession 0001104659-26-137621) is a holding company reorganization, one share for one, same
NYSE symbol, new CIK and FIGI, no split, continuous closes. Its identity span is pinned to the old share class FIGI, so
clearing needs the allow list (or a new span), then a December reload. Only SYY among the flagged names with 1d raw rows
from 11-19 is active. Rerun the check for the full list.

WFRD cleared (lead ruling 2026-12-25): Irish plc to Delaware redomestication 2026-11-13 (8-K12B 0001603923-26-000135), one
share for one, same symbol and CIK, continuous closes. It needs a month reload of November and December, as SYY does of
December.

## Opus review 2026-12-25 of the feed safety code and flag writer (not safe to switch or apply yet)

T5 blockers:
- [ ] R1 Nothing places identity holds before the first Massive derivation (`ops_massive_load.py:556-565` is the only
  caller; `bar_derivation.py:1580` reads what exists). 46 flagged names have Massive 1d raw since 11-16, six of them
  members. Fix: hold step before derivation, and refuse the Massive 1d policy without a recorded current check.
- [ ] R2 "No comparable identifier" reads as same security (`ops_massive_identity_check.py:107-114,165`): 123 open
  spans, 106 members (BN among them). Compare CIK; record not comparable as unresolved.
- [ ] R3 Mis-stamped rows are dropped and the day still counts as loaded (`massive_flat.py:271`,
  `ops_massive_load.py:549,662-667`). Fail above a small excluded count.
- [ ] R4 A capture taken before the session can clear that session's file
  (`massive_reference_capture.py:696-713`). Require the capture to be newer than the newest file day.
- [ ] R5 No step refuses an unrecorded or misdated split; `ops_massive_split_gap.py:30,63` accepts any row within 10
  days (SNDK, VIXM, SITM are misdated). List a misdated row.
- [ ] R6 An identity hold can be released with no ruling (`bar_hold.py:266`).

Flag `--apply` blockers (with R5's date matching):
- [ ] R7 An identity hold does not stop a flag grant (`instrument_flags_writer.py:317`).

Before the units are installed:
- [ ] R8 A truncated active listing loads unlisted names (`massive_reference_capture.py:672` skips `full_last_page`);
  nightly refusal statuses raise no alert (`alertmanager-rules.yml:160`).

## Before `--apply` of the flags

Built (on main as 06725fc03), not applied as of its writing: `services/instrument_flags_writer.py` (dry run by default, migration 699) replaces
the promote script.

- [ ] Part C: canonical bars stop at 11-13 for inactive members and at 12-22 for active ones, and the 5m bars of the new tier names at 11-30.
- [ ] The splits missing since 11-16 recorded (215 on 12-24; 54 on members, 21 in the tier). The writer holds the names the gap file lists; it cannot see the 74 on tickers no span covers.
- [ ] `split_feed_auditor` matches feed tickers to `instruments.symbol`, so a split on one of the 287 `~` names among the 1,471 new tier names is never seen after activation. Map by span first.
- [ ] The Yahoo dividend writer asks for the symbol itself (`yahoo_symbol`), so those 287 fail or answer for nothing, over its 5% failure cap. Map by span first.
- [ ] The 2026-11-30 month-end cannot be built before the 442 read: use `--accept-month 2026-10-30`, or wait for the build.
- [ ] The 27 active names without the daily flag (action sheet 6.6) stay excluded through `alpha.universe.flags_excluded_names` until the owner rules.
- [ ] `ops_member_verdicts_1d --apply`, then the gap file, then the flags, in one window (the first two expire after 30 hours). The writer does not depend on the T5 "1d acceptance" item above: it requires a bar on every session since the membership month-end itself. That check does not see a partial intraday day.
- [ ] 139 new tier names (682 for every member) have features and no regime label, none of them short history: the regime auditor fails nightly until they are fixed or registered.
- [ ] The 28 names that lose the daily flag: CRH and FTAI still trade and have no open span, CTVA and SCCO are off canonical under a hold, OKE restarted its history on 2026-09-01.
- [ ] Ruling: the 1,471 names have no classification row, and the vendor serves none.
- [ ] `family1_*` (h2, h4, h8, h26, intraday periodicity) and `family2_overnight_intraday` read `universe: compute_eligible` (233 names at preregistration); after `--apply` a replay resolves about 3,000. Pin their names without moving a spec hash first.
- [ ] The nightly audit's `_grid_checks` over about 2,700 compute names: up to 5 h (estimate, not measured).
- [ ] DBB and the other regime-model peers outside the tier get no Massive 5m: add them to the Part C 5m load list.
- [ ] Explain the daily-flag clears before any `--apply`: 20 of the 28 have never been a member in any month (ROKU, WBD, OKE, CRH, KVUE, DHC, PBFS among them, with years of daily bars), which looks like a membership defect. Also give the writer an APR limit on clears: a too-small build that matches its own count would clear every other name (sonnet review 2026-12-25).
- [ ] Also from that review: a split with a later execution date is not in a gap file that stays valid for 30 hours; a name failing both gates reports only its 1d reasons; rolling back a run that cleared flags grants again with no gate; `ops_minute_cache_load.py` and `ops_minute_cache_check.py` select on `compute_eligible` and widen after apply.
- [ ] Opus re-review of the flag writer before the first `--apply` (the landing re-review was sonnet; lead 2026-12-25).
- [ ] Independent review, migration 699, and the landing window rule (activation widens the nightly 1d derivation and the dividend writer).

## Recorded splits and the recorded_at guard (review 2026-12-25)

`massive_reference` rows carry the splits page's serve time as `recorded_at`, so the membership build's stale-split
check (`_STALE_SPLITS_SQL`) and derivation's `action_since` test can miss a row inserted after the last derivation.

- [ ] Both compare the time the row was inserted, or the writer stores it; until then re-derive each recorded name
  without `--changed-only`.

## Opus re-review 2026-12-25 of the flags writer and feed safety (do not switch T5 yet)

R1, R2 and R4 to R8 are fixed on main as written; R3 above 50 mis-stamped rows a file.

- [x] F1, blocks T5 and flag `--apply`: a split can be applied twice with every check green. `unrecorded()` in
      `ops_massive_split_gap.py` uses up the exact-date row and never reports a leftover near-date row of the same factor
      (SNDK, VIXM, SITM are exposed). Report it as `duplicate_split`.
- [x] F2 (on `wip/166a8e-650-f2`, reviewed "land"), blocks the 5m part of T5: 5m selection (`bar_selection.py`) and the grid stop only for `identity_doubt`, not
      for the month's unresolved names (unrecorded splits, unlisted names).
      Apply migration 707 before T5's 5m policy (the writer role cannot read the load record).
- [ ] Before T5 acceptance by the selection gate: it skips held sessions without counting them, so a frozen
      name compares clean. Add a held count to its report.
- [ ] T5 5m policy, non-tier names: a Massive-primary session with no Massive row is held even with an Alpaca
      fallback, so the 186 active names outside `tier_5m` get no new canonical 5m unless each has an
      Alpaca-primary row or joins the Massive load.
- [ ] After applying 707, read the view once under `SET LOCAL ROLE bar_derivation_writer`.
- [ ] T5 5m policy: a Massive-primary open default row leaves `read_seam` (`ops_massive_load`) with no
      non-Massive seam, so a month with any unselected slot exits 3 and is never recorded. Settle with the
      policy row.
- [x] F3 (on `wip/166a8e-650-f3`, limit in migration 708), settle with T5: the month-end guard excuses `unresolved_load` names with a warning and no limit (146 members of
      2026-10-30, BN among them). Refuse above an APR limit; run `--attach-cik` first.
- [x] F4, before the first `--end-span`: releasing the hold on "span ended" alone can derive another security's raw rows.
      Refuse while Massive raw on or after `valid_to` is still selectable.
- [x] F5, before hand loads: `identity_check.json` should store the newest day file, and the load refuse a newer one.

Splits, 2026-12-25 16:50: capture 20261224 loaded into `reference_raw` (splits lines only). Without `--read-tape`, 210 of
215 unrecorded splits are blocked only as `tape_not_read` (1 active, CBSH; 54 members at 2026-10-30, 21 in `tier_5m`);
4 have no stored page and 1 several events, all inactive.

## Done when

Every name a book or the forward runner can read has canonical bars each session, splits included; a flagged or
unmapped name is refused loudly, never read as "did not trade"; and the flags follow the newest built month.

## Owner 2026-12-25 about 15:1x EST: both feeds

Relayed by the chief to the lead, exact: "we need to use both" and "yes massive raw data shpuld be pulled daily as well
files etc". Supersedes the 2026-12-23 ruling "we shoudl only be using fast Massive data for now": the Alpaca nightly is
re-enabled, and `indicagent-massive-nightly` (with the reference capture an hour before it) is to run daily. Raw load
only; no canonical write and no policy change.

### Found while fixing F1 to F5 (2026-12-25)

- [x] F6, blocks T5: 1d derivation never re-checks the splits after a load. The doubt is stored at load time
      (`ops_massive_load._split_doubts` into `ohlcv_feed_load.unresolved`) while derivation reads the split rows live, so
      a second row added later divides twice before anything looks. Run `gap_against_database` on the newest splits
      capture at derivation and hold every listed name before writing.
- [ ] F4 follow-up, before the first rename span: Alpaca rows served after a later ticker's span are exempt, but the
      nightly asks Alpaca under the symbol, not the span's ticker (same flaw in `vendor_asks`). No such span exists.
- [ ] A split listed on two nearby dates, or a second row more than 10 days off or of another factor, still passes.
      `ops_split_detect.py` and `ops_sip_raw_landing.py` insert outside the writer's nearby-row guard.
- [ ] `ops_massive_split_rows.recorded_split_dates` still counts route corrections (fails safe, blocks a proposal).

### Lane state 2026-12-25 19:00 EST (lead's order)

1. F6, F2 and F3 landed 12-26 by the lead (migrations 707, 708 applied).
2. capture-universe (on main, 5d25e8d97; the lead's condition was a live-policy dry run with 0 bar changes on
   the added names), 649 (on main; see the 2026-12-30 note above; migration 698, dry run shown first), T5 dry run, read by the
   lead before Part C ends (about 02:00 EST 12-27).
3. CBSH: a 1.05 split executing 2026-12-01 is unrecorded and canonical 1d steps at it. Record it through the witnessed
   line, dry run to the lead first.
4. No `--read-tape` until the owner's ruling arrives. No T5 `--apply`, policy row or flag `--apply`.
5. `--attach-cik --apply` done: 118 rows; rows before it in `logs/lead/650-t5-dry-1225/attach_cik_preimage.csv`.


Owner 2026-12-26, relayed: "this needs fixing now" (the switch ahead of the daily blend). Open until canonical 1d is at most one
session behind (K2.2).
