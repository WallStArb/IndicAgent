---
objective: O1
gate: "the first tradeable book is read"
priority: P1
filed: 2026-11-09
source: owner 2026-11-09 (a process that looks at the data we have and adjacent retrievable data, proposes new base features; same thinking for regimes and families)
---

# Base feature scouting: the data adjacency register, then admission gates

Absorbs 440.

## What

Design: `docs/ideas/base-feature-scouting-and-the-research-ladder.md`. The proposer measures every numeric column that exists; nothing asks what should exist. Build the lowest rung first.

## Steps

1. DONE (da2f91042, 2026-11-09, verified on origin/main 2026-11-29: `docs/reference/data-adjacency-register.md`, `scripts/ops/ops_adjacency_diff.py` and its test). Data adjacency register (a doc under `docs/reference/` first): one row per field each source serves or could serve (source, field, availability time, history start, retrieval cost, stored yes/no/partial, base features enabled, status). Seed from the Massive file columns and REST endpoints, Alpaca bar and quote fields, IBKR fields, FRED, Yahoo, EDGAR, FINRA; diff against `ohlcv_raw` and stored tables. Verify availability and point-in-time quality for each seed row before capture.
2. Capture the cheap ones with the Massive onboarding (todo 600): trade count, VWAP, extended hours in raw, dated shares outstanding and market cap, splits, dividends and ticker events.
3. Admission gate set as code (causality, memory, NaN-not-fill, asset-agnostic, point-in-time, unit-free, coverage floor, feature-to-feature uniqueness; never the target), recorded rejection reasons, registration through `ConceptRegistryService`.
4. Rejections and proposals recorded as `concept_registry` rows (no new table; a rejection is status `deprecated` plus a reason code in metadata, since the live check allows no `rejected` status); `n_looks` declared in the existing research ledger before each run and counting measured features (shares the budget of the grammar below).
5. DONE (glossary entries in da2f91042; composition `external` in migration 584, applied). Glossary first (naming rule; also widen the `composition` vocabulary for external-source features, which are neither `base` nor `interaction`): `base feature` (composition `base`), `data adjacency register`, `admission gate`, before any code.

## Gates

No IC before admission. Capture carries no look count; every admitted column does. No model admits a feature.

## Owner ruling 2026-11-09: extended hours

Extended-hours bars (pre-market, after-hours, and the overnight session from 2026-12-06) stay raw only: stored, never selected; canonical 5m stays the RTH grid. Summary features (pre-market return, range, volume share, after-hours return) come later from a separate kernel over raw and attach to open-time and daily features.

## Source findings 2026-11-09 (Massive docs, verified by reading)

Massive has no earnings endpoint in its own stocks section; earnings come from partner feeds (Benzinga from 2010-04-30, `date`, `time` EST, `date_status`, `last_updated`; TMX/Wall Street Horizon corporate events from 2018) on expansion plans, with no before-open or after-close flag and no revision history stated. Its point-in-time handling is thin: income statements have no as-of parameter and `filing_date` is the most recent filing for the period. Ticker events are marked experimental and market holidays are forward-looking only. Our `corporate_action` (effective_date, factor, recorded_at, supersedes) is stronger on point in time than Massive's; our `dividend_events` lacks declaration, record and pay dates, which Massive's dividends endpoint serves on all plans.

## Owner ruling 2026-11-09: blind model proposer allowed

A model may propose base features under four rules: it never sees IC, verdicts or returns; every proposal is a timestamped spec with a mechanism, logged always and counted in `n_looks` once measured; admission is mechanical and only `ConceptRegistryService` flips status; refining results into neighbours is a separate pre-registered step. Discovery classes A to E (mechanism, combinatorial, target-free structure, target-aware learning, error analysis) and the order of use are in the idea doc.

## Review 2026-11-09

Simplified after a five-step review: no daemon, no new ledger; four small artifacts (register, admission gate function, `n_looks` in the research ledger, discovery methods as runner jobs built after the first counted test). Admission statistics use the discovery span only; learned latent features are fit walk-forward inside the vintage, each fit frozen with a hash and applied only after its fit window. See the idea doc, 'Corrections after review'.

## Counting is a price, not a cap (2026-11-09)

Ideas are never limited by the look count; the count only sets the evidence bar for measured features. E18 already uncaps iteration and controls the selection universe with StepM (every series a person sees is counted; no free uncorrected real-data exploration). Keep the universe small with effective-dimension reduction (class C) and group-then-member testing. Sequential confirmation is a possible research note, not a change; see the idea doc.

## Review 2026-11-09 (Opus reviewer): open items

Before any real-data sweep: draft ledger entry E21 defining feature-level selection (unit, storage, writer, universe, `informed_by`); keep levels 1 and 2 in `ic_measure` and run level 3 and every learned fit in the research runner as walk-forward evidence jobs; widen the `composition` vocabulary for external-source features; amend unified design section 11 before stratifying beyond `regime_volatility`; reuse `contribution.py`'s `uniqueness`, `effective_breadth` and `correlation_clusters`.

Status 2026-11-09 (lead session): E21 and the section 11 amendment are drafted 2026-11-09 and ADOPTED 2026-11-13 (owner delegated to the lead). Step 1 LANDED 2026-11-09 (worker, verified): `docs/reference/data-adjacency-register.md` + `scripts/ops/ops_adjacency_diff.py` + glossary entries (da2f91042). The `composition` widening (step 5) LANDED the same day, amended to one code: `external` (migration 584, applied; the worker's proposed second code `calendar` was rejected for the legacy-group name collision and because a published calendar still carries availability-time discipline). Levels placement is as reviewed: 1 and 2 in `ic_measure`, level 3 in the runner.

Status 2026-11-28 (worker under the lead): step 1 refreshed and verified against the database and the disk. Stored is now `yes`, `raw`, `disk` or `no` from evidence; IBKR rows dropped (one residue line); Massive canonical to the 2026-11-16 seam, Alpaca after; `declared_on` (migration 608) carried. The register leads with the capture-before-lapse list: the dated ticker overview sweep (362,010 name-quarters, about 0.2 GB and 50 minutes, probe first) and the tail of the 2026-11-26 families that the final pass does not rerun (news and options contracts about 0.7 GB; filings text 7 GB optional). Both are Massive downloads for the lead to decide. `borrow_availability_snapshots` lost its only reader (the diff script) and is kept as raw capture in `_KEEP_TABLES`. Steps 2 to 4 stay open.

## Owner decision 2026-12-05: the hypothesis-generating machine

The scouting ladder is the other half of the standing hypothesis-generating machine (the grammar below is the generation half): it proposes new base features and new families from stored and adjacent data, with admission gates that never peek at returns. Steps 2 to 4 are built as a build-ahead lane and land in the re-pin window after the scope-all stage's compute.

## Merged from todo 606 (triage 2026-12-13)

The three concept-row boxes moved to [865](../pending/865-ucr-recipe-for-every-feature-signal-and-regime.md) (2026-12-31).

## From 440: `generated_family`, the first registered grammar (attempt 3b)

Owner decision 2026-12-05: the machine generates hypotheses, tests them at scale and proposes new ideas inside existing families
and new ones. The grammar is the generation half of that program, this todo's ladder the other. Its first generated families run
after the named families. First version over daily OHLCV; intraday primitives follow once the daily version has run. Design and
preregistration draft: `docs/plans/archive/2026-12-06-generated-family-grammar-prereg-draft.md`; the owner's five open design questions:
`docs/operations/owner-action-sheet.md` section 15.

Discovery without preconceptions: a registered grammar enumerates candidate predictors from primitives (returns, volume, range,
overnight and intraday legs, calendar position, SCH sector aggregates) with causal operators (lag, difference, trailing mean, z-score
and rank, cross-sectional demean and rank, products of two terms), windows from a fixed menu, depth 2. Selection and weighting
only inside training folds (in-fold IC, then ridge); one grammar configuration plus selector is one attempt. The candidates share
the look count with the discovery sweep.

- [ ] Before any panel is read, fix: terminal set, operator set, maximum depth and size, enumeration order, in-fold selection rule,
      panel set and seed.
- [ ] Write and register the grammar spec (the only preconception is the grammar).
- [ ] Enumerate lazily: never materialize the library (about 5,000 candidates x 931 names x 5,000 sessions is about 93 GB in float32);
      per-fold sufficient statistics one candidate block at a time, as `combiner.py` does for ridge.
- [ ] Declared memory per generated expression from its windows (E17 L rule, design section 4.5); S3 causality probe on a sample of
      generated members.
- [ ] A battery cell for the grammar size; a failed cell refuses the run. Then the spec and its hash.
- [ ] The enumerator and in-fold selector pass synthetic power and H0 checks; then attempt 3b runs on the S1 residual target and is
      recorded.
- [ ] A daily-clock spec declares `panel.total_return: {suspect_yield: <x>}` (0.10 is the value the reference checks used) and states
      it in the preregistration: price-only returns carry every ex-dividend drop as a loss and can manufacture price-level signals on
      high-yield names (`research/dividends.py`).

Old text: `git show 138153a43:.planning/todos/deferred/440-generated-family-grammar-daily-ohlcv-931-names.md`.
