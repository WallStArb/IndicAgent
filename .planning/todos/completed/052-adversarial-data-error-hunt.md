

## Phase 185 revision 2 (2026-09-26)

Folded into phase 185's D2a scrubbing stage (spec revision 2) as the known-answer validation set plus a search for new error classes.

Planned 2026-09-27: phase 185 plans 01 (restore this body and the known-answer fixtures) and 05 (rules validated on them).

## Original body (restored 2026-09-27)

# 042 — Adversarial Data-Error Hunt

**Reconciled against shipped/pending 148-family 2026-07-19:** the "corrupt-print" thesis that
motivated this todo (bad IBKR prints fabricating fake IC) is exactly what todos 148 (shipped,
`forward_returns.return_{scale}_suspect`), 149 (pending, bar-ingestion plausibility guard at
`ProviderMerger`), and 151/152 (cleanup + false-positive fix for 148's guard) already cover or
are actively building — but each targets a narrower slice than this todo's 6 checks. Per-check
overlap:

| This todo's check | Status |
|---|---|
| 1. Impossible OHLC relationships (`high<low`, zero-range+volume) | **Covered by 149** once it ships — same "plausibility at ingestion" fix. Drop from this todo's scope, don't duplicate. |
| 2. Stale prints (N identical closes) | **Not covered.** 148/149 are magnitude/relationship checks, not repetition checks. Still this todo's scope. |
| 3. Split/dividend artifacts | **Not covered.** Distinct check class (needs a corporate-actions reference). Still this todo's scope. |
| 4. Volume anomalies | **Partially covered** — 148 guards the *return* computed from a bar, not the bar's volume field directly. A `volume > K × trailing percentile` check with no return-magnitude trigger is still a gap. Still this todo's scope. |
| 5. Timestamp alignment (gaps/dupes/DST) | **Not covered.** Different failure class from all of 148/149/151/152. Still this todo's scope. |
| 6. Cross-source sanity | **Not covered.** No other todo does an external cross-check. Still this todo's scope. |

**Revised scope:** drop check 1 entirely (149 will own it — don't build the same "impossible
OHLC" detector twice against the same table). Keep 2/3/5/6 as originally scoped; narrow 4 to
volume-only anomalies that 148's return-magnitude guard wouldn't catch. The **IC-impact
quantification methodology** below (recompute IC with flagged bars excluded, promote to
`feature_ic_scores` flag if a cell's IC collapses) is still the right general pattern and is
exactly what 152 independently had to build ad hoc for the Flash Crash false-positive case —
worth checking 152's cross-symbol corroboration code before writing this todo's version, in case
it's reusable rather than a fresh build.

From the 2026-07-01 Simons-lens review: treat data errors as an alpha-integrity problem (and
occasionally an alpha source), not a hygiene chore. Renaissance lore is specific that hunting
bad prints was itself profitable — uncaught, bad data creates fake IC for us; caught, the
mispricing behind a bad print is sometimes real information.

Current data-quality services are uptime/completeness-flavored. This is different: an
adversarial batch job that actively hunts anomalies in `market_data_ohlcv` and quantifies
their effect on `feature_ic_scores`.

## Checks (batch, per symbol/tf)

1. **Impossible OHLC relationships** — `high < low`, `open/close` outside `[low, high]`,
   zero-range bars with nonzero volume
2. **Stale prints** — N consecutive identical closes at 5m/15m during RTH on liquid symbols
3. **Split/dividend artifacts** — overnight return outliers that coincide with corporate
   actions vs. ones that don't (the latter are either real events or bad data — both worth a
   row in the report)
4. **Volume anomalies** — bars with volume > K × trailing percentile that don't coincide with
   known events; zero-volume RTH bars on liquid symbols
5. **Timestamp alignment** — bar_ts gaps/duplicates vs. the exchange calendar; DST boundary
   artifacts
6. **Cross-source sanity (cheap version)** — daily close vs. a second free source for a sample
   of symbols/dates; systematic disagreement flags a feed problem

## Output

- `docs/analysis/data-error-hunt-<date>.md` — findings ranked by IC impact
- **IC-impact quantification:** for each anomaly class, recompute IC for the most-affected
  (feature, symbol, tf) cells with flagged bars excluded — if a qualifying cell's IC collapses
  without the anomalous bars, that IC was fake and the cell must be flagged in
  `feature_ic_scores` (ties into feature lifecycle / decay machinery)
- Recurrent checks graduate into the existing data-quality service; one-off findings get fixed
  in place with the fix recorded

## References

- `docs/research/data-edge-source-thesis.md` — data quality as edge context
- `docs/plans/methodology-change-ledger.md` — any exclusion rule added as a result of this
  hunt is a methodology change and gets a ledger entry

## Triage 2026-09-26 (backlog review with the owner)

OHLCV data-quality bundle (with 052, 155, 347), linked from phase 185 (`docs/plans/archive/2026-09-26-daily-data-foundation.md`). Bars are the input to everything.

## Closed 2026-10-06 (phase 185 plan 24)

Done inside phase 185's D2a scrub. Plan 185-01 restored this body and pinned the known answers
(the 2026-09-26 dry run's 45 corrupt 1d bars, 27 and 1,864-row sets, 15 legacy
`confirmed_corrupt` rows, SPY/MRNA/ALMS fixtures) under `tests/fixtures/bars`; plan 185-05 built
the eight scrub rules plus the two ported flags as pure APR functions in
`src/intelligence/bars/scrub_rules.py` and proved them against that set; plan 185-10 ran the
historical pass (`services/bar_scrub.py`, results in `docs/research/scrub-historical-pass.md` (docs/research/scrub-historical-pass.md removed 2026-12-18; last at 330c33876))
and the daily derivation reruns the rules every night (185-17/18). The search for new error
classes found one, ultra-thin series (RCAT), filed as todo 454. Live flags 2026-10-06: 14,984
`ohlc_invariant`, 67 legacy and 48 `price_sanity`, 1 `non_positive_price` quarantined; the
informational rules carry the rest.
