---
objective: O2
status: pending
priority: P1
filed: 2026-12-31
source: split from todo 650 on 2026-12-31 (lead ruling on the loose-ends list); items dated 2026-12-24 to 2026-12-26
owner: lead
claimable: false
---

# Compute flags follow current membership

Absorbs 397.

## What it gets us

The active and compute flags follow the newest membership month, not the old Alpaca set, so every current member is
computed and nothing else is. A boundary test then stops a new reader from picking the wrong universe.

Owner 2026-12-24, relayed: "our activevshould be near 3000"; no new filter ruled; then (relayed by the chief at 21:35
EST) "yes to both" to "Activate only the members with 5-minute data, about 3,000 names?": the activation set is
`tier_5m`. The flags also limit the tag calibrator.

## Order and gates

- A flag change is a canonical write: after the 442 read and its segment replay, then after the membership build.
- Canonical 5m of the new tier names comes first
  ([650](650-forward-feed-covers-a-quarter-of-the-stage-2-members.md), "5m and names that stopped trading").
- T6 of [the sequence](../../../docs/plans/2026-12-05-path-to-first-frozen-book.md). No flag has been applied (1,529
  active, 2026-12-30). Boxes dated before 12-31 were not all checked again.

## Apply

- [ ] Flag owner, built (on main as 06725fc03). One writer derives the flags from the newest built month and refuses a
      stale one. Its review covers every reader that widens: the Yahoo dividend writer, the reconciliation, regime
      coverage and classification audits, the split auditor, the tag calibrator, and `_DAILY_UNSEEN_SQL` in
      `research/snapshot.py` (the frozen daily residual universe, so a change there is disclosed).
- [ ] First 1d flags from the newest built month, 2026-10-30, with the Yahoo dividend timer stopped or pinned first: it
      writes for every active name and the 442 panel reads its rows. The 2026-11-30 month-end cannot be built before the
      442 read, so use `--accept-month 2026-10-30` or wait for the build.
- [ ] After the 442 read: November and December membership builds, then the flags again. Before the read a November row
      makes 442's S0 refuse, because a new member has no 1d feature batch.
- [ ] (785) The 1d catch-up covers the inactive tier names. Their 1d-reading features are rebuilt after the 442 read.
- [ ] One opus review of the flag writer and the landing window before the first `--apply` (the landing re-review was
      sonnet, lead 2026-12-25). Activation widens the nightly 1d derivation and the dividend writer.

## Before the first `--apply`

Built (on main as 06725fc03), migration 699 applied, no flag applied: `services/instrument_flags_writer.py` (dry run by
default) replaces the promote script.

- [ ] Rerun the split gap file: 215 splits were missing on 12-24, 192 tape rows and CBSH went in on 12-28. The writer
      holds the names the gap file lists; it cannot see the 74 on tickers no span covers.
- [ ] The Yahoo dividend writer asks for the symbol itself (`yahoo_symbol` in `src/providers/yahoo.py`, which maps dots and
      spaces only), so the 287 `~` names among the 1,471 new tier names fail or answer for nothing, over its 5% failure
      cap. Map by span first. (The split auditor's half of this is done: it maps by span.)
- [ ] The 27 active names without the daily flag (action sheet 6.6) stay excluded through
      `alpha.universe.flags_excluded_names` until the owner rules.
- [ ] `ops_member_verdicts_1d --apply`, then the gap file, then the flags, in one window (the first two expire after 30
      hours). The writer does not read the 1d acceptance of the switch: it requires a bar on every session since the
      membership month-end itself. That check does not see a partial intraday day.
- [ ] 139 new tier names (682 for every member) have features and no regime label, none of them short history: the regime
      auditor fails nightly until they are fixed or registered.
- [ ] The 28 names that lose the daily flag: CRH and FTAI still trade and have no open span, CTVA and SCCO are off
      canonical under a hold, OKE restarted its history on 2026-09-01.
- [ ] Ruling: the 1,471 names have no classification row, and the vendor serves none.
- [ ] `family1_*` (h2, h4, h8, h26, intraday periodicity) and `family2_overnight_intraday` read
      `universe: compute_eligible` (233 names at preregistration); after `--apply` a replay resolves about 3,000. Pin their
      names without moving a spec hash first.
- [ ] The nightly audit's `_grid_checks` over about 2,700 compute names: up to 5 h (estimate, not measured).
- [ ] DBB and the other regime-model peers outside the tier get no Massive 5m: add them to the Part C 5m load list.
- [ ] Explain the daily-flag clears before any `--apply`: 20 of the 28 have never been a member in any month (ROKU, WBD,
      OKE, CRH, KVUE, DHC, PBFS among them, with years of daily bars), which looks like a membership defect. (The APR limit
      on clears from the same box is built: `threshold.universe_flags.max_cleared_names`, migration 705.)
- [ ] Also from that review: a split with a later execution date is not in a gap file that stays valid for 30 hours; a
      name failing both gates reports only its 1d reasons; rolling back a run that cleared flags grants again with no gate;
      `ops_minute_cache_load.py` and `ops_minute_cache_check.py` select on `compute_eligible` and widen after apply.
- [ ] 13 active names with no open span ruled (CRH and FTAI have Alpaca policy rows since 12-28): ACA ACVA BZH CCO CRH
      FTAI KVUE LXP MSGS PSKY QRVO ROKU WBD. Spans: [851](851-identity-holes-before-a-names-first-span.md).

## Done when

The active and compute flags are derived from the newest built month by the one writer, every name that loses a flag has a
stated reason, and the boundary test below is on main.

Old text: `git show fe1ec86f3:.planning/todos/pending/864-compute-flags-follow-current-membership.md`.

## From 397: boundary test on raw `instruments` reads

Each eligibility universe has one definition (`settings.dimension_where_clause`), but nothing forces a new reader to use
it: `FROM instruments WHERE is_active = true` can silently mean the wrong universe. When filed (2026-09-23), nine readers
in `src/` and `services/` filtered on `is_active` or eligibility by hand (about 56 raw reads in 35 files in all; not
recounted). Do it after the flags are applied, which changes these readers.

- [ ] One CI test in the style of `tests/unit/test_market_data_ohlcv_boundary.py`, aware of multi-line SQL (a line grep
      misses `research/snapshot.py`), with a shrink-only allow-list and a reason per entry. No database views.

Done when: the test is on main and a new unlisted raw read fails it.

Old text: `git show fe1ec86f3:.planning/todos/pending/397-universe-dimension-views-and-instruments-boundary-test.md`.
