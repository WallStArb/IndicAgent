# Instrument onboarding SOP

Author: Claude Opus 5.5, 2026-09-26, at Brandon's request. Informed by the 2026-09-26 expansion
(273 -> 932 names), `docs/plans/archive/2026-09-26-daily-data-foundation.md` (phase 185) and
`docs/plans/2026-09-26-unified-research-to-production-design.md` (E18).

How a security enters the universe, from a source file to a name research can read. The compute flags
of both paths, 1d and intraday, are derived from membership (stage 9), never set by hand.

## Principles

Adding names is a research decision, not housekeeping: the universe decides what every later
test can find. Six rules follow from that.

1. **Select without looking at outcomes.** The rule that picks names is written down before any
   of their data is fetched, and uses only facts known on the selection date: index membership,
   the price and weight in the holdings file, the asset class. Never history length, returns,
   volatility or data availability. The 2026-09-26 history screen broke this rule: it dropped
   names with no IBKR bar before 2016, which removed names that had changed listing venue (todo
   433) and tilted the small-cap draw toward long-listed firms. It was deleted and the 70 names
   it dropped were onboarded. Short histories are handled by each research panel's coverage
   rules, never at the door.
2. **Every name traces to its source.** Source file (committed, with its SHA-256), selection rule
   (seed, parameters, script revision), manifest row, onboarding time. `config/universe/README.md`
   holds the lineage and every deviation from a clean draw.
3. **One writer per fact.** `instruments`, `instrument_tags`, `instrument_classification` and
   `instrument_metadata`: `onboard_instrument()` or `onboard_stage2_instruments()` only. Raw
   answers of every vendor: the ingress write contract (`ohlcv_raw`, `ohlcv_load`,
   `ohlcv_revision`). Canonical 1d bars: the daily derivation (`services/bar_derivation.py`), the one
   writer, choosing each date's source by `bar_source_policy` (rule in force and sources:
   `docs/foundation/canonical-truth-registry.md`, provider matrix). Verdicts: the D7 audit. Flags of an
   existing row: `services/instrument_flags_writer.py` only. No hand `INSERT` or `UPDATE` on any of them.
4. **Stages are a DAG over persisted state.** Each stage reads what the previous one wrote and
   nothing else, is dry-run by default, and is safe to rerun. A stage that fails leaves the
   database as it was, or in a state the same command resumes from.
5. **Gates count ground truth.** Promotion reads computed verdicts, not bookkeeping: every
   required `bar_integrity` check D7 writes must be passed and fresh (the verdict gate,
   `src/intelligence/bars/verdict_gate.py`, plan 185-41). A log line saying "0 fetch errors" is
   not evidence: CLBK passed the fetch with no error and zero bars, and only the gate held it.
6. **Nothing leaves.** A name is never deleted or deactivated, even after it stops trading; its
   bars simply stop. Research selects its universe from current `instruments` flags
   (`snapshot.py::universe_symbols`), so deactivating a dead name would erase it from every later
   panel and corrupt the point-in-time record the research invariants stand on. (The original
   survivorship-bias rationale for this rule was retired by the owner 2026-10-09, todo 514; the
   record-integrity rationale stands on its own.)

## Universe dimensions

`is_active` alone conflates three scopes, so eligibility is three columns (migration 337, phase 174;
read through `get_active_contracts(dimension=)`):

- `compute_eligible_1d`: the name enters 1d compute: active and a member at the latest built month-end.
- `compute_eligible`: the name carries the intraday stack: active and in the 5m tier at that month-end.
- `live_tradeable`: the name may receive capital. False for every name today; no rule sets it yet
  (a note on todo 437).

## Known biases every onboarding carries

State them in the README entry for the batch; research discloses them through phase 185 D0.

- **Survivorship and selection.** Research membership is the point-in-time stage 2 universe, with
  dead names, judged each month-end (`docs/plans/2026-11-13-stage2-universe-preregistration.md`).
  Batches onboarded earlier from current index holdings carry survivor and current-cap selection;
  `instruments.universe_entry_date` and `universe_cohort` record which (todo 491).
- **Scrubbed, not cleaned.** Bad prints are flagged, never edited: the daily derivation runs the
  D2a scrub rules and a quarantined bar disappears from `market_data_ohlcv_tradeable` while the
  stored bar stays.
- **Price-only bars.** Stored bars are split-adjusted, not dividend-adjusted. Dividends live in
  `dividend_events` (Yahoo; todo 428), and a research spec gets total-return prices only if it
  declares `panel.total_return`. Until a name's dividend history is loaded, a total-return spec
  treats it as uncovered (NaN), never as paying nothing.

## Stage 2 exception: how a name enters

New names enter through the stage 2 path only. No path onboards a new active name today:
`onboard_instrument()` has no caller since the manifest onboarder was deleted, and a replacement is
unbuilt. The IBKR-based manifest procedure this SOP once
described (select, classify, manifest, qualify, fetch) used tools that are deleted; its text is in
git history.

The names the pit-anchor map places and the 1,529-name list does not hold (dead, merged and
never-listed-by-us names, todo 609 gate 4) enter through `onboard_stage2_instruments()` in
`src/config/instrument_onboarding.py`, not through `onboard_instrument()`. It differs in exactly
four ways: qualified by the pit map's placement; `is_active` false with every eligibility flag
false and `universe_cohort` `stage2_pit` (no name becomes a capture target by this path); no
classification, tag or metadata rows, because the vendor serves no sector for a dead name and a
guessed one would be a hand-written fact (the provenance sits in `contract_details.provider_meta`);
and a rerun accepts a row this path already wrote for the same key and refuses any other existing
symbol. Nothing is deleted or deactivated, so rule 6 holds. Design:
`docs/plans/2026-11-15-pit-anchor-map-and-stage2-instruments.md`.

## Price history for a new active name

For a name that is already active (none can be newly onboarded as active today): the nightly capture
script with a wide window; dry run first (it still asks the vendor), then
`--apply`:

```
.venv/bin/python -m scripts.ops.bars.ops_bar_nightly --vendor alpaca \
    --symbols <space-separated batch> --days 3950
```

1d answers are raw capture only: the daily derivation
(`services/bar_derivation.py --stage daily --symbols <comma-separated batch> --apply`) decides what
serves. 5m answers are selected into canonical in the same transaction.

## Verify (stage 8)

Read-only checks. Record the results in the README entry. `:batch` is the list of new symbols.

1. **Held names.** The flags dry run counts the held names by failing check and lists each with its reasons:
   ```
   .venv/bin/python -m services.instrument_flags_writer --split-gap <csv> --names-out <held.csv>
   ```
   Each held name gets the failing verdict as its reason in the README. A held name stays
   onboarded and unpromoted; it is never removed. D7 judges every active name (todo 502), so the
   dry run reports pass or a named failing check. An inactive member is judged by
   `ops_member_verdicts_1d --apply` only, and reads "missing" until that has run.
2. **History heads.** Names whose first bar is after the request window's start are either real
   late listings or truncated history:
   ```sql
   SELECT symbol, min(timestamp)::date AS first_bar
   FROM market_data_ohlcv_tradeable
   WHERE timeframe = '1d' AND symbol = ANY(:batch)
   GROUP BY symbol HAVING min(timestamp) > '2006-10-10'
   ORDER BY first_bar;
   ```
   Record a venue move in `listing_venue` (D6):
   `.venv/bin/python -m services.listing_venue_writer --apply` (dry run without `--apply`;
   append-only, skips names already recorded).
3. **Scrub flags.** Read what the derivation's scrub wrote; never flag by hand:
   ```sql
   SELECT rule, quarantine, count(*) FROM bar_quality_flag
   WHERE timeframe = '1d' AND symbol = ANY(:batch) GROUP BY 1, 2 ORDER BY 3 DESC;
   ```
   A wrong flag is fixed by a rule or APR change and a rerun, never by an edit.
4. **Classification coverage** (names onboarded through `onboard_instrument()`; stage 2 rows carry none):
   ```sql
   SELECT count(*) FROM instruments i
   WHERE i.is_active AND NOT EXISTS (
       SELECT 1 FROM instrument_classification c WHERE c.symbol = i.symbol AND c.valid_to IS NULL);
   ```
   Must be 0.

## Derive the flags (stage 9)

```
.venv/bin/python -m scripts.ops.bars.ops_massive_split_gap --out <csv>
.venv/bin/python -m services.instrument_flags_writer --split-gap <csv>            # dry run
.venv/bin/python -m services.instrument_flags_writer --split-gap <csv> --apply
```

The flags follow the latest `universe_membership` month-end; the activation set (the 5m tier or every
member) is APR `alpha.universe.flags_activation_set`. A grant needs current bars (one on every session since the
month-end), passed and fresh verdicts and no unrecorded split; a name that leaves the membership or the tier loses the compute flags
and stays active. Names on APR
`alpha.universe.flags_excluded_names` are granted nothing. The run refuses on a stale membership build
or a feed that is behind; `--accept-month` waives the first for one named month-end and is recorded. Every change
is recorded in `instrument_flag_change`, and `--rollback RUN_ID` undoes a run. It changes what the
derivation, the audit and research specs on a flag universe read, so it follows the landing window
rule in `.planning/todos/PRIORITIES.md`.

## Record

Update `config/universe/README.md`: the cohort table (rows, source, rule), deviations, names held
at promotion and why, and the verify results. Update `.planning/STATE.md`'s universe line with the
new counts.

## Failure modes and their guards

| Failure | Guard |
|---|---|
| Name with no data passes "clean" | Bar currency and verdict gate (session_coverage) when the flags are derived |
| Selection biased by data availability | Rule 1; no screens on history |
| Corrupt prints reach research | D2a scrub in the daily derivation; quarantine hides the bar |
| Dead name deactivated, history erased from panels | Rule 6 (no automated guard; 185 D8 descoped) |
| Onboarding run crosses UTC midnight | Refused loudly by migration 368's same-day guard; rerun |

## Gaps

1. **No delisting guard** (185 D8 descoped 2026-09-26; D-03). A delisted name is never
   soft-deleted or deactivated. The flags writer never clears `is_active`; its bars stop and it stays in every panel; rule 6 is the
   only protection.
