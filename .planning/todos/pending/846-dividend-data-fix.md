---
objective: O1
status: pending
priority: P1
filed: 2026-12-24
source: owner 2026-12-24, typed in the lead window ("We also need to fix/correct our dividend data if you are planning to use it as a feature"); docs/plans/2026-12-24-dividend-data-fix.md
claimable: false
---

# Corporate events in the data: dividends, spin-offs, stale flags, republished history, then one rebuild

Absorbs 516, 842, 861, 504.

## What it gets us

The next daily book computes returns from the dividend and spin-off records when S0 runs, and reads bars through the
quarantine view. A missed dividend or an unmarked spin-off reads as a loss, and a stale flag drops a good bar. This todo
repairs those records, then rebuilds the stored features once.

## Order and gates

"After the replay" means after the 442 read and its segment replay (about two days later). Canonical data and anything
the 442 panel reads change only then.

1. Stage 1, events: dividends, spin-offs, quarantine flags, the republished-history count. No feature rebuild. It goes
   before [847](847-next-tradeable-daily-book.md)'s counted run (lead ruling 2026-12-31).
2. Stage 2, one feature rebuild: after the code of [614](614-refactor-audit-2026-11-14.md),
   [844](844-post-442-feature-layer-batch.md), [858](858-macro-and-sector-regime-layer.md) and
   [865](865-ucr-recipe-for-every-feature-signal-and-regime.md), and after
   [851](851-identity-holes-before-a-names-first-span.md), [837](837-5m-tier-floors-to-10m-and-5m-with-a-25m-book-floor.md) and
   [864](864-compute-flags-follow-current-membership.md). It runs once.

Plan, frozen validation thresholds (V1 to V7) and rule v2: [the plan](../../../docs/plans/2026-12-24-dividend-data-fix.md).
No threshold moves after a read.

## Standing rulings

- Owner 2026-12-24, relayed by the chief (about 17:05 EST), to "Should we buy dividend data from a company called
  Sharadar?": "no". Pushback quoted before it: "dividend info isnt thatvcritcal", "by the time they are delisted they
  likely wouldnt have been paying dividebds". No loosening of the 95% bar or any pass rule was approved.
- Owner 2026-12-24 about 17:02 EST, relayed by the chief, exact: "id do A" (to "Go with A?"): where no dividend is on
  record, 442 uses the price change alone and keeps the company, and the dividend yield feature is dropped; a missed
  dividend looks like a small loss, unmeasured on delisted names; the 2026-12-22 hold still applies. Scope: 442 only;
  not a hold lift, not a change to the 95% bar for anything else. A large dead-name bound goes back to the owner before
  anything counted runs.
- Owner 2026-12-24, relayed by the chief, exact: "wevwill nevervrealistically fill the data gap so thats not an option".
  A stands; do not plan on filling the gap (no source, no SEC-filing fill).
- Owner 2026-12-25 06:46 EST, relayed by the chief through the lead, exact: "yes and no", to (1) "Load the corrected
  dividends before 442?" (yes, done as the narrow load) and (2) "Also delete 195 records that may belong to the wrong
  company?" (no: they stay, and 442's record notes them). Ledger 2026-12-25c.

## Open, for 442's record

- [ ] Opus review, `tools/gate.py` and E17 key `fc1ee3ddb8ed` done; StepM pin to re-measure after 820.
- [ ] Rule `BN~00C9KL89` 2007-07-30 (1.00 special with no price drop) and `CAMT` 2024-04-03 (likely counted twice).
- [ ] Disclose pre-existing rows too: `TNL` 13, `GCI` 4, `TCF~814184` 8; 4,673 undecided-owner rows applied to members.
- [ ] Rehearse again before the counted run (after the 2026-12-25 withdrawal of 130 wrong-owner inserts).
- [ ] Write beside the 442 result the yearly tilt range against dead names, and disclose in the ledger entry both the
      measured gap and the assumed worst case. Recorded in `data/dividend_scoring_20261224/option_a_bound.json` (even half,
      unreviewed; dead, silent and unmeasured cells are 17.5% of member cells) and in the old text below. The owner was to be
      told before anything counted.

## Stage 1: dividends

- [ ] Fix the v2 rule (`src/intelligence/bars/massive_dividends_v2.py`, the owner fallback at about line 262, which takes
      a later holder of a ticker nobody held that day, and the claims above it) before plan step 5, or a later load
      re-inserts these rows. Its test cases: the 153 withdrawn events (23 and 130) with the reason for each, in
      [the list](../../../docs/research/dividend-withdrawn-events-2026-12-25.csv). Still unfixed on main (checked 12-31).
- [ ] Steps 4 to 7 of the plan, thresholds unchanged. Before the held-out read: the frozen rule with its sources, and the
      lead's written V4 ruling on the odd-half names already seen (the plan's addendum). Step 4 (score V1 to V5 once on
      the odd half and the fresh sample) stops the plan if it fails; a failed test is recorded, the affected cells stay
      unknown and the survivor-conditioned label stays. If failed strata hold more than 5% of member cells, no counted run
      uses the panel.
- [ ] Step 4 scorers are not on main: `scripts/research/dividend_validation/`, kept at `refs/keep/c80e23ddd`.
- [ ] Step 5: save the old rows, delete the wrong-owner and halved ones, load events, coverage and gaps (migration 696).
      The delete needs an owner yes. It must delete: the writer keeps the first value stored for a name, date and source.
      The 195 undecided records stay (owner ruling above).

## Stage 2: the one rebuild

- [ ] Stored feature `dividend_yield` stays on the old events until plan step 6.
- [ ] Step 6: feature factory adds dividend facts to the unit digest; the kernel gets the panel's 10% rule; full 1d
      rebuild. Kept at `refs/keep/2dedfafc0` (migration 697, not applied). It cannot be skipped: the rebuild's input digest
      covers bars but not dividends, so a reload alone keeps the old feature with no error. Do not let the rebuild run
      `ic_measure`, a counted read.
- [ ] Step 7: V6, V7, dry S0, smoke, memory.
- [ ] Before the rebuild, any proof that needs the old corpus (the Arm 1 replay should no longer match for
      `dividend_yield` after step 6); after it, a new Arm 1 source (`tools/gate.py` holds the Arm 1 constants for run
      9e302e3b; ledger 2026-12-31a).

An edit to `bars/massive_dividends.py`, `bars/massive_symbol_map.py`, `research/dividends.py`, `research/snapshot.py` or
`research/runner.py` moves the StepM pin; leave the first two alone until the read.

## Done when

The option A entry is filed and 442 runs on it; then step 7 passes, or a failed test is recorded and the affected cells
stay unknown with the survivor-conditioned label. The spin-off, flag, republished-history and source items below are
each closed or ruled.

Old text: `git show fe1ec86f3:.planning/todos/pending/846-dividend-data-fix.md`.

## From 516: spin-offs as a recorded distribution, not a split

`corporate_action` admits only split, reverse_split and void, so a spin-off reads as a loss in every target, the 442 one
included. CTVA is held since 185-51 (`bar_hold_current` `72cc2b5e-8af7-4ade-b3da-0a869dc53b41`, reason
`unclassified_rescale`, factor 39/7): one Vylor share per CTVA share, distributed 2026-10-01; its wrong split row
(`90c2dc47`) is voided and it has no canonical 1d bars or membership. The share count did not change, so the raw closes
are the right series. HON (2026-06-29) is a real 1-for-2 reverse split (`f7cd5683`, do not void) on the same morning as
an unadjusted HONA distribution, one per two HON shares; the stored series steps far more than the holder lost.
Examples of other distributions: ATRO, ABT 2013, DELL 2021, HPQ 2015, POST 2022, XPO 2021.

Lead ruling 2026-12-24: disclose in the 442 registration entry, no fix and no pin move before 442. Count in
`logs/lead/516-spinoff-count-1224.md` (2004 to 2025): 94 events on 84 member names, a lower bound (filing route recall
about 40%, rough true count about 350); sizes are in that file. Also found: 87 unadjusted Massive stock dividends
(34 names). The HPQ bars gap goes to 851. Any feature fix lands before the dividend rebuild (stage 2 above).

- [ ] `spin_off` action type on `corporate_action` (CHECK, append-only) with the distribution ratio, ex date and, when
      known, the distributed value. The split rule never applies it as a split; dates before the ex date keep the
      observations fetched before the vendor restated them. Volume is never rescaled.
- [ ] Research layer: a return spanning the ex date takes the distribution as a total-return event
      (`panel.total_return`); with no value recorded the return is unknown, never zero. Kernel edits run `tools/gate.py`.
- [ ] Release CTVA (`ops_split_detect.py --release-hold`, daily dry run, apply, D7 checks).
- [ ] Keep HON, and SCCO's hold, out of any forward or confirmation read that crosses them until recorded.
- [ ] XLF 2016-09-19 (real estate shares, 4.44 a share, Massive only) reads as a large one-day loss in `total_return`;
      found 2026-12-26 by the todo 858 design.
- [ ] Lead ruling 2026-12-23: the distribution mask comes from the spin_off action type on `corporate_action`, not a second
      `distribution_event` table; `sweep_dispositions.csv` is not a source (it mixes real moves, reversals and coverage
      holes with distributions).

Done when: the action type is applied and read by the research layer, or the count shows it is immaterial and that is
recorded.

### Lead ruling on the list, 2027-01-01 (`logs/lead/516-list-0101/list.csv`)

Build after 857: migration and research reader on one branch, `tools/gate.py`, independent review. The load is a canonical
write: counts by group before it, and the way back. Name the type for what it is, a distribution in kind, spin-off its
main case (check the glossary first).

1. Proven with a ratio (70): valued only if parent return plus distribution is inside that name's ordinary one-day range,
   the range and its width fixed in writing before computing. Outside: unknown, listed. This replaces the unread filings.
2. Proven without a ratio (32): unknown across the day, never zero.
3. The 16 on a vendor split record alone: same security handed out (BBVA, SAN) joins the stock dividends; another security
   is unknown unless a second record names it.
4. FLNA (warrants): a distribution of another security, valued from the warrant's first close like the rest.
5. day_uncertain (17): unknown from the filing's completion date for 2 sessions, and the step's own session if outside.
6. Unproven (13): not loaded, listed.
7. Stock dividends (87): loaded as splits, volume included; show on three names that price and volume then join.
CTVA, HON and SCCO go in the same load if they qualify by the same rules, no exceptions by name.

### Storage and reader rulings, 2027-01-01 (they replace the action type above)

- Distributions live in `distribution_event` (migration 718, append-only, supersede and void), not in
  `corporate_action`. A type there holds only while every reader filters it, and five read the base table:
  `universe_membership_writer._STALE_SPLITS_SQL` and `ops_member_history_audit._STALE_SQL` (canonical would read as
  stale), the `bar_derivation` revision waiver (an operator row would waive a vendor revision, silently),
  `ops_massive_split_audit._ACTIONS_SQL` and `ops_split_calendar_audit._EXISTING_SQL`.
- The value rule, the when-issued case, the double-count rule and the sealed span are in
  `docs/plans/2027-01-01-distribution-in-kind-value-rule.md`.
- Landing: table and migration after landing 2 and 851. The reader changes the research closure: `tools/gate.py`, one
  independent review, never between the definition and the run of a real-return measurement; ask the lead first.

Old text: `git show fe1ec86f3:.planning/todos/pending/516-spin-off-action-type-as-a-research-layer-distribution.md`.

## From 842: stale quarantine flags drop good daily bars

Re-judging the stale flags (first box) was a candidate for the window before 442's final dry S0, or for the rebuild after the
read. Not a gate: hold neither for it. It changes canonical input, so it needs its own review
and follows the landing window rule in `PRIORITIES.md`. The per-field rule and the guard come later; disclosed
meanwhile. Recount 2026-12-24: 285 flags, 272 on Massive bars, 259 matching IBKR or Tradier.

- [ ] 1d `vendor_disagreement` flags from the 2026-10-28 arbitration (`d191q-arbitration`): 259 of 284 sit on Massive bars
      whose stored close matches IBKR or Tradier, so they judge a value no longer stored (close checked, open not).
      Re-judge them against the stored bar.
- [ ] Rule-wide: a flag naming only `low` or `high` (scrub-v2 wicks) drops the whole bar, open included. Decide whether
      quarantine is per field.
- [ ] Guard the class: a flag carries the values it judged, and it lapses or re-runs when the stored bar changes.

Measured 2026-12-24 in the 442 panel from 2009-11-27: 341 distinct quarantined (symbol, date) cells, clustered on stress
days (2020-03-12 80, 2010-05-06 72).

Old text: `git show fe1ec86f3:.planning/todos/pending/842-stale-arbitration-quarantine-flags-drop-good-massive-bars.md`.

## From 861: Massive republished its daily history

Every `us_stocks_sip/day_aggs_v1` file from 2003-09-10 to 2026-02-20 (5648 files) was rewritten by the vendor on
2026-12-14, and every one is larger than the copy we hold. Daily history and the books built on it come from the old
copies. The nightly takes new days only and reports the drift (`data/massive/manifest/etag_drift_<date>.json`), exiting
0. The download and copy check are done (2026-12-31): 5,648 files in `data/massive/files_repost`, sha256 equal to the
manifest on both hosts, md5 equal to the vendor etag.

- [ ] After the 12-28 switch and the 442 read: count added tickers, removed tickers, changed values and changed columns,
      from `data/massive/files_repost` against the held copy (never over the held copy). Read-only.
- [ ] Rule from the counts whether anything canonical changes. A change to bars a registered book or a counted run reads
      waits until that read is done.
- [ ] Say in the nightly's output when drift is new or unexplained, so it is not a permanent line nobody reads.

Sample, 2027-01-01 (levels only, no return; every eighth session before `oos_start`, 702 sessions, 3.03M name-days above $1M): no open
or close differs, 1,615 highs or lows do, and volume only ever rises: by more than 5% on 0.7% to 2.6% of name-days by period, by more
than 20% on at most 0.44%. 1,594 name-days are missing from the repost. So the repost cannot move a return of the 442 book; it can move volume and range
features, disclosed in the registration. The held trade files agree with the first posting on the days checked (830).

Do not reload history before the ruling.

Old text: `git show fe1ec86f3:.planning/todos/pending/861-massive-republished-daily-history.md`.

## From 504: dividend sources are a registry, one bad symbol does not fail the run

Owner request 2026-10-07, after the Yahoo writer failed on PSKY (a NaN close on a dividend day). Gate: the counted run is
over or a new dividend source is added. P3, after stage 1. Already on main: the failure threshold
(`threshold.dividend.max_failure_fraction`, 68f836774); Massive added as a third source without a registry; the IBKR
source and its two-source reconciliation retired (7e1fa6a76).

- [ ] A `DividendSource` protocol (name, `fetch(symbol) -> Derivation`, examined span) and a registry keyed by name; the
      CLI `--sources` choices come from the registry. The vendor modules stay in `src/providers/` and know nothing of
      reconciliation. Today `services/dividend_event_writer.py` hard-codes `_CLI_SOURCES` and per-source branches.
- [ ] Reconciliation is pairwise over any registered sources (massive against yahoo today): one primary, the others
      compared to it; outputs are `holes[source]` and `disagreements`, not vendor-named fields. Metric outcome labels carry
      the source name as a label value.
- [ ] Per-symbol failure policy, what is left of it: a failed (symbol, source) pair is recorded (log, a `failed` outcome
      counter, coverage left unextended so dividends are unknown, never zero); the run fails only over the APR share or when
      the same pair has failed N consecutive runs (alert, not unit failure). Needs a Grafana rule on the failed counter so a
      persistent failure is still loud.
- [ ] Owner decision: whether any failed name blocks promotion or total-return specs that touch it (the coverage gap
      already excludes it from `panel.total_return`; confirm).
- [ ] The research snapshot still reads `threshold.dividend_event.source_yield_rel_tolerance` and `.noise_margin`. Two APR
      keys lost their last reader (`ex_date_match_days`, `stable_sessions`): retire them by migration, gated on the
      scope-all stage's compute.
- [ ] Judge the two SQL readers that still name the retired source `ibkr_adjusted_last_ratio` in literals
      (`services/bar_reconciliation_audit.py:268`, `services/backfill_feature_factory.py:736-740`): correct while the
      historical rows stand, never seeing new ones.

Done when: a new source is added by one registry entry plus its provider function with no change to `reconcile`, the
dataclass or the metrics; the PSKY case produces a counted, alerting, non-fatal failure; tests cover the registry,
pairwise reconciliation with 3 sources, and the threshold.

Old text: `git show fe1ec86f3:.planning/todos/deferred/504-dividend-event-writer-source-registry-and-per-symbol-failure-policy.md`.
