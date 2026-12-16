---
status: completed
completed: 2026-12-16
priority: P2
filed: 2026-10-01
source: macro context layer council pass (docs/ideas/signal-macro-context-layer.md)
---

# Economic series: availability and revisions from ALFRED release records, not an assumed lag

Deferred 2026-10-01. Gate: the start of phase 184 scope item B8 (the S0 economic block), whose first
step this is. Nothing reads `economic_series_observation` before B8, so the reload costs the same then
as now. Standing rule until it lands: no monthly or weekly FRED series is added.

## What

`economic_series_observation` stamps every backfilled FRED row with an assumed `available_at` (the end
of the business day after the observation date) and stores today's revised values. Measured
2026-10-01 against ALFRED:

- `THREEFYTP10` is a weekly release: the 2024-01-02 value was first published 2024-01-09, and the
  history was revised 2024-08-12. The stored rows are about a week early and hold revised values.
- Daily series first-release lag over Q1 2024 (61 days each): `DGS10` and `DFII10` 1 day (49), 3
  (10), 4 (2); `BAA10Y` 1 (47), 2 (1), 3 (10), 4 (3). The rule is early on holiday weekends and on
  `BAA10Y`'s two-day days.
- A monthly series under the rule would be weeks early (CPI January 2024: first release
  2024-02-13). Tier 2 FRED series must not be added before this lands.

No consumer reads the table until phase 184 B8.

## Recommendation

1. Fetch FRED series through ALFRED: `output_type=4` (initial release) for each observation's first
   value and first-release date, and the revision rows; ALFRED caps a request at 2,000
   release dates (it calls them vintage dates; `vintage` means a research data span here), so fetch long daily series in windows.
2. `available_at` = the end (next 00:00 UTC) of the release date; basis `release_record`. Keep the
   assumed rule only for the NY Fed, renamed `declared_rule` (08:00 New York time on the next
   business day), and verify it from forward fetch times. Its business days come from
   `src/core/market_calendar.py` with a bond-market calendar (the NY Fed does not publish on
   bond-market holidays), not a new holiday list.
3. Per-series `kind` (`daily_level`, `reference_period`, `schedule`) in the series registry
   (`economic_series_observation_coverage`); the writer refuses a declared rule on a
   `reference_period` series.
4. Drop the APR `revision` field (release records measure it).
5. Standing audits in the writer run, reported and never repaired: SOFR and EFFR across FRED and the
   NY Fed (2026-10-01: SOFR agrees on all 2,122 common days), the identity `T10Y2Y = DGS10 - DGS2`
   (2026-10-01: 3 days off, worst 2 bp; 1 day with a missing leg), and gaps against the publication
   calendar.
6. Conventions that land with the schema change: the fixed code sets (`source`, `availability_basis`,
   series `kind`) are hardcoded in the migration and in Python, so they become CVR namespaces
   (`docs/foundation/controlled-vocabulary-registry.md`, path D-07); the glossary's
   `availability time` entry moves to the new basis values.
7. Truncate and reload, verify the release-record `available_at` against the measured lags above,
   then re-run the writer twice (the second appends nothing).

## Acceptance

- Every FRED row has basis `release_record` (first value at its release date), `first_vintage` (the
  release date is the series' first vintage date V0: not a true first print, errs late) or `fetch`
  (a revision, stamped with the fetch time); the only exception is a day the reload no longer serves,
  re-inserted from the pre-reload snapshot under its old `assumed_lag` basis (runbook step 4b).
  `THREEFYTP10` first rows match its first-release values.
- A unit test per availability rule, including a Friday, a holiday weekend, a daylight saving
  transition and a monthly series.
- Audit counts appear in the run log and the outcome counter.

Not built: the NY Fed `declared_rule` (the NY Fed series keep `assumed_lag`), the SOFR and EFFR
cross-source audit, and the audit against the publication calendar. Only the `T10Y2Y` identity audit
runs. Revisions are stamped with the fetch time (basis `fetch`), not the revision's own release date.

## Status 2026-11-24 (deferred todo re-check)

Gate confirmed. Plan 184-13 (the economic block in S0) is unchecked in ROADMAP.md and 235,198 of 235,212 rows still carry `availability_basis` `assumed_lag`, so the reload is still owed and costs the same until B8 starts. Kept.

## Completion note (2026-12-16)

The reload ran on 2026-12-16 (run 1's canary failed and rolled back; run 2 completed). Result: 12 FRED
series now carry `first_vintage` and `release_record` rows from ALFRED; SP500 is FRED-only and stays
`assumed_lag`. 220 snapshot days the reload no longer served were re-inserted under `assumed_lag`.
Release clamps: NASDAQ100 1, NASDAQCOM 2. THREEFYTP10 has 8,725 revisions: it is a re-estimated model
series, so an as-of read now returns its first-release values, not the current ones. Migrations 683 and
684 are applied. Request logging now redacts the API key (`src/core/url_redaction.py`). Runbook:
`docs/operations/economic-series-alfred-reload-runbook.md`.
