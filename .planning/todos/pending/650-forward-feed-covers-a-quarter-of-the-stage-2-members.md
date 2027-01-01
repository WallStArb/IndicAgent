---
objective: O2
status: pending
priority: P1
filed: 2026-11-21
source: indicagent-66 gate lane, 2026-11-21 (4,615 members since 2026-09 are inactive instruments)
owner: lead
---

# Forward feed upkeep: splits, 5m, new intraday bars and names that stopped trading

Absorbs 792, 856, 597.

What it gets us: every name a book or the forward runner can read has right canonical bars each session, splits included,
and a bad or unexplained series is refused loudly instead of read as "did not trade".

Where it stands: Massive daily files are the forward feed (owner 2026-12-23), with the Alpaca nightly kept as a second raw
feed. The 1d switch ran 2026-12-28 and the lead verified it 12-30 (record: `logs/lead/650-t5-switch-1228/journal.log`,
`logs/lead/handoff-current.md`, host only). `STATE.md` records canonical 1d complete through 12-30 except names under a
recorded hold. Design and rulings: [the feed plan](../../../docs/plans/2026-12-23-massive-forward-feed-plan.md) and the adopted [stage 2 amendment](../../../docs/plans/2026-12-25-stage2-massive-forward-policy-amendment-draft.md); order,
lanes and gates T3 to T9: [the sequence](../../../docs/plans/2026-12-05-path-to-first-frozen-book.md). The flags that
follow membership are [864](864-compute-flags-follow-current-membership.md).

Order and gates:

- Anything that writes canonical data or what the 442 panel reads lands only after the 442 read and its segment replay
  (the landing window rule in `PRIORITIES.md`).
- The intraday scrub (597) is needed by [745](745-phase-188-minimum-slice-sealed-shadow-ahead-of-the-selection-set.md)
  before its first forward read: the blend's window price reads 5m closes.

Owner 2026-12-25 about 15:1x EST, relayed by the chief: "we need to use both" and "yes massive raw data shpuld be pulled
daily as well files etc" (supersedes 2026-12-23 "we shoudl only be using fast Massive data for now"). Owner 2026-12-26,
relayed: "this needs fixing now" (the switch ahead of the daily blend). Open until canonical 1d is at most one session
behind (K2.2).

Traps:

- Member verdicts expire after 30 hours: rerun before use.
- The switch rescaled whole histories of names with recorded splits, and a later split rescales again, so stored bit-exact
  replays of 1d results stop matching.
- Date a split row at the last session before the ex-date (the gap script's rule, shared with the split auditor). Never
  cap it at the archive end: a row dated 11-13 for a later ex-date leaves the real step, adds one at the seam, and a second
  row beside it divides twice. Alpaca bars on the old scale between the archive end and the ex-date need their own
  `alpaca/sip_rth` route row (as SITM).
- 1d holds at the switch: 314 (unresolved_load 215, identity_doubt 65, split_doubt 32, unclassified_rescale 2). 5m:
  identity_doubt 65, slot_coverage_gap 44.
- The by-hand procedure is in `docs/reference/gotchas.md`.

Done when: every name a book or the forward runner can read has canonical bars each session, splits included; a flagged or
unmapped name is refused loudly, never read as "did not trade".

## Splits and feed safety

- [ ] Split re-select, built 2026-12-31, not landed (branch `wip/059cd5-650-reselect`, kept at `refs/keep/85d621a9c`):
      recording a split re-derives 1d only and nothing re-selects 5m; the nightly `split_horizon_fresh` verdict finds the
      names (30, counting AAOX, on 2026-12-30). The job is `scripts/ops/bars/ops_stale_split_reselect.py`, its own unit
      with a 45 minute limit ordered before the grid, which waits for it and never requires it (migration 715, limit
      `infra.stale_split_reselect.max_names` 60). Lands only after 442's load, price build and segment replay are done; the
      first `--apply` waits for the split freeze to end. Then: apply 715, install the service and timer and the changed grid
      and audit units, dry run, enable the timer. The branch also edits this file.
- [ ] Split gap script: list vendor splits from 10 days before the archive end, match, then report only the window, so a
      later split cannot take an earlier one's stored row (`refs/keep/c91c2069c` has the test).
- [ ] R3 Mis-stamped rows are dropped and the day still counts as loaded (`massive_flat.py`, `ops_massive_load.py`). Fail
      above a small excluded count.
- [ ] `massive_reference` rows carry the splits page's serve time as `recorded_at`, so the membership build's stale-split
      check (`_STALE_SPLITS_SQL`) and derivation's `action_since` test can miss a row inserted after the last derivation.
      Both compare the time the row was inserted, or the writer stores it; until then re-derive each recorded name without
      `--changed-only`.
- [ ] F4 follow-up, before the first rename span: Alpaca rows served after a later ticker's span are exempt, but the
      nightly asks Alpaca under the symbol, not the span's ticker (same flaw in `vendor_asks`). No such span exists.
- [ ] A split listed on two nearby dates, or a second row more than 10 days off or of another factor, still passes.
      `ops_split_detect.py` and `ops_sip_raw_landing.py` insert outside the writer's nearby-row guard.
- [ ] `ops_massive_split_rows.recorded_split_dates` still counts route corrections (fails safe, blocks a proposal).
- [ ] Opus re-review of T3 (the T3 review ran on sonnet, lead 2026-12-25; no record that it ran before the switch).
      Include `--end-span` and the selection's skip of doubted series (both sonnet-reviewed).

## Audit and code

- [ ] The reconciliation audit fits its 4 h timer gap at the new size. Measured: 1 h 47 min on 2026-12-25 (1,529 active
      names, 4 workers, 2.3 GB) and 3 h 11 min on 2026-12-30 (the 1d part judged 11,439 names in about 1 h 50 min). A
      bigger active set would push it past the gap: log seconds per D7 check, then cut the largest. Do this before the
      856 verdicts add names.
- [ ] Delete `nightly_skipped` when 843's monitor lands.
- [ ] (761) One CLI to reselect a single name after an operator split row (`--reselect-name SYMBOL --timeframes ...` on
      `write_and_reselect`), exit on `ops_selection_gate --compare --symbols`, refused while a corpus run or `ic_measure` is
      live; test, independent review.
- [ ] (686 hotspot) Split `bar_derivation._run_symbol` into read, classify and write and share the skeleton of
      `_execute_daily` and `_execute_grid`; no function past 100 lines; same D7 and selection-gate results.

## 5m and names that stopped trading (T8, T9)

- [ ] 5m: every placed name is loaded by [857](857-load-all-names-and-keep-the-identity-map-current.md); this item keeps the policy row, the grid, the run-time check
      and the 5m flag. From 753: after the load, recheck the grid job's wall time against
      its 6 h cap (2 h 40 min on 12-25, 12-27 and 12-28; 3 h 34 min on 12-26 and 12-31). If it nears the cap, rebuild the
      time budget from `wip/753-grid-budget` (local ref `refs/keep/4e4178485`).
- [ ] From 753: a symbol that raises while it is read or derived stops the whole grid pass; `services/bar_derivation.py`
      isolates only the write there, while the daily stage isolates each name. Record the symbol as failed and go on.
- [ ] 5m policy, non-tier names: a Massive-primary session with no Massive row is held even with an Alpaca fallback, so the
      186 active names outside `tier_5m` get no new canonical 5m unless each has an Alpaca-primary row or joins the Massive
      load. Closed by 857's canonical step once the Massive 5m policy is in force.
- [ ] 5m policy: a Massive-primary open default row leaves `read_seam` (`ops_massive_load`) with no non-Massive seam, so a
      month with any unselected slot exits 3 and is never recorded. Settle with the policy row.
- [ ] AAOX has no canonical 5m from 11-16 to 11-30: policy row b2274110 holds it as a hole (ledger 2026-12-17a) and its
      close condition, the split recorded, was met 12-28. Do not only close the row: selection would take the Alpaca bars,
      which are split-adjusted (16x the Massive ones). Give the window a Massive row, or refetch unadjusted Alpaca bars.
      Until then a 5m load of November needs AAOX in `--exclude-file`, because the gate counts its 744 slots as unselected
      and does not expect them.
- [ ] (762) SITM canonical 5m is continuous; close the exception by ledger line and rederive 1h and 15m.
- [ ] Names that stopped trading have no recorded end (112 with a bar on 11-13 and none since 12-16; 4 have
      `listing_end`): a nightly list, each ruled ended, renamed or not traded through one reviewed writer, never automatic.
      From 724 (31 Alpaca nights stored, 11-16 to 12-30): one session the vendor answered with no bars, where a second
      witness shows volume 0, gets an answered-empty 1d record through the load engine (lead ruling 2026-12-01), never a
      hand insert. Then BOW's two held entries of migration 643 go. Several absent sessions in a row are a listing end.
      Write the rule and the nightly rate in the data-quality doc.

Old text: `git show fe1ec86f3:.planning/todos/pending/650-forward-feed-covers-a-quarter-of-the-stage-2-members.md`.

## From 792: record each selection, so a late split is detectable

No table records when a series was last selected: `bar_session_choice` holds only non-plain sessions and its
`decided_at` changes only when a choice changes; `bar_content_digest.computed_at` tracks derivation writes, and a
re-select that changes nothing writes none. A digest-based check on 2026-12-17 gave 87 findings across 10,911
(series, split) pairs, almost all already reflected, so it was dropped. SITM's 5m stayed on a 3x step for eight days for
want of this signal. The split re-select branch records only the names it re-selects, so it does not close this. It changes
a canonical writer, so it waits for the 442 read.

- [ ] "`select_and_write` and the 1d derivation append one row per (symbol, timeframe, run) with the horizon, the split
      rows known at it and the time, and the reconciliation audit discloses a series whose latest record predates a market
      split row it covers (disclosed verdict, not a gate). Migration, writer and audit check; reviewed as a shared write."
      The split landing step already re-selects in the same transaction, so this covers the other paths (nightly, manual).

Old text: `git show fe1ec86f3:.planning/todos/pending/792-selection-time-record-for-canonical-bars.md`.

## From 856: 1d verdicts stop at the capture set

The daily stage derives canonical 1d for the capture set and every name with Massive raw from the archive end
(`DERIVED_1D_SYMBOLS_SQL`); the D7 1d verdicts judge only the capture set (`CANONICAL_1D_SYMBOLS_SQL`), so about 1,770
derived names carry no verdict. Disclosed, not confirmed: no reader gates on them. See the audit timing box above.

- [ ] "Every derived name is judged, or a ledger line rules which are not and why; the nightly's added runtime is measured
      (the daily derivation ran about 0.8 s a name on 12-25, about 3 h for 13,209 names, under its 6 h timeout)."

Old text: `git show fe1ec86f3:.planning/todos/pending/856-1d-verdicts-stop-at-the-capture-set.md`.

## From 597: new intraday bars are not scrubbed

The `isolated_wick` and `busted_trade_window` rules (migration 580) and older scrub rules run on 1d through the nightly
daily derivation, but nothing scrubs new 5m, 15m and 1h bars: the 594 flags came from a manual
`ops_scrub_historical_pass.py` run, and a bad print is served by `market_data_ohlcv_tradeable` until someone runs it. D7's
`isolated_wick` count reports it, which is detection, not prevention. Gate: the first forward-span read; the 770 loads are
scrubbed there.

- [ ] "The grid derivation timer (`indicagent-bar-derivation-grid`, after the Alpaca nightly) runs the scrub on the 5m bars
      it touched and the 15m/1h bars it derived, through the same bar_scrub path, before the tradeable view serves them. One
      code path for every timeframe; no second scrub service."
- [ ] "Done when: A bad intraday print inserted into a test fixture is flagged by the nightly path in the integration test;
      the adjacent-pair count is measured and either handled or recorded with its number."
- [ ] "two adjacent bad prints widen each other's neighbour span, so both stay served (CORT 2007-09-11). Measure how many
      such pairs exist before deciding whether the rule needs a pairwise form."

Already decided, do not reopen without an independent tape (a second vendor's consolidated 1d before 2016, or sub-5m data):
no scrub rule for the 2.0 to 2.5 wick band, `isolated_wick` keeps its 2.5 floor. Known bad prints stay served there;
`busted_trade_window` and known-event labels are the only handles for 2008-09-19 and 2010-05-06. Vendor agreement is
necessary, never sufficient. Measurements: `git show 9bc8020be:docs/research/wick-band-2.0-2.5-second-witness.md`.

Old text: `git show fe1ec86f3:.planning/todos/deferred/597-intraday-bars-not-scrubbed-nightly.md`.
