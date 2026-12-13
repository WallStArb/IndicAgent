---
status: deferred
gate: "the counted run is over or a new dividend source is added (owner request)"
priority: P3
filed: 2026-10-07
source: owner request 2026-10-07 after indicagent-dividend-event-writer@yahoo failed on PSKY (Yahoo NaN close on 2026-09-15, a dividend day)
---

# dividend_event_writer: sources are a registry, one bad symbol does not fail the run

## What

The process is "get dividend events for a name"; Yahoo and the IBKR adjusted-last ratio are data vehicles. Today the vehicle is hard-coded in `services/dividend_event_writer.py`:

1. Source identity leaks into the logic: `SOURCE_IBKR`/`SOURCE_YAHOO`, `_CLI_SOURCES`, `if source == SOURCE_YAHOO` branches in the fetch path, `reconcile(ibkr, yahoo_events, ...)` with named parameters, `Reconciliation.ibkr_holes`/`yahoo_holes`, and metric outcomes named per vendor. A third source (a paid dividend feed, a corporate-action table from the broker) means editing the reconciliation, the dataclass and the metrics.
2. One unusable symbol fails the whole unit. After all symbols are processed `execute` raises `RuntimeError(... failures ...)`, so the systemd unit is red every night until the vendor fixes one name (PSKY since 2026-10-06). The loud-crash rule is right for a wrong answer; here the writer already refuses to write the bad name, so the failure carries no extra safety and hides new failures behind an old one.

## Design

- A `DividendSource` protocol (name, `fetch(symbol) -> Derivation`, examined span) and a registry keyed by name; the CLI `--sources` choices come from the registry. The vendor modules stay in `src/providers/` and know nothing of reconciliation.
- Reconciliation is pairwise over any registered sources: one primary, the others compared to it; outputs are `holes[source]` and `disagreements`, not vendor-named fields. Metric outcome labels carry the source name as a label value.
- Per-symbol failure policy: a failed (symbol, source) pair is recorded (log, a `failed` outcome counter, and the symbol's coverage stays unextended so dividends are unknown, never zero, per the CLAUDE.md dividend rule), and the run fails only when the failed share exceeds an APR threshold (`threshold.dividend.max_failed_symbol_share`, seeded small) or the same pair has failed N consecutive runs (alert, not unit failure). Needs a Grafana rule on the failed counter so a persistent failure is still loud.
- The failing-name decision needs the owner: whether any failed name should block promotion or total-return specs that touch it (the coverage gap already excludes it from `panel.total_return`; confirm).

## Done when

A new source is added by one registry entry plus its provider function with no change to `reconcile`, the dataclass or the metrics; the PSKY case produces a counted, alerting, non-fatal failure; tests cover the registry, pairwise reconciliation with 3 sources, and the threshold.

## Status 2026-10-22 (phase 191 plan 18)

Not delivered by phase 191; the todo stays open. What the phase did change: the IBKR dividend
derivation no longer reads `ohlcv_observation` (plan 191-10 moved it to `ohlcv_raw` with the
D-191-D `pair_d1_series` rule; the observation table is dropped since plan 16), so the old
"cutover rides 533 step 6" dependency is satisfied. The source registry (a `DividendSource`
protocol, pairwise reconciliation, CVR-registered sources) and the per-symbol failure policy
(APR threshold instead of one bad symbol failing the unit) remain open as designed above.

## Status 2026-11-24 (todo consolidation pass)

Verified 2026-11-24: failure policy (68f836774, `threshold.dividend.max_failure_fraction`); Massive added as a third source without a registry (806c06f20); no IBKR dividend input since Part F. Owner-requested, so only the status is corrected, nothing retired.

## Status 2026-12-05: the IBKR retirement landed (7e1fa6a76)

`ibkr_adjusted_last_ratio`, its TRADES/ADJUSTED_LAST derivation chain, the CVR requirement, the
two-source reconciliation and the `dividend_date_dispute` write path are deleted; the writer's
compute_version is 1.2.0. The registry entry holds the table as no-writer and the layer map
follows; historical rows stand and the research reader still marks disputed windows unknown.
Independent review passed with four nits, all applied. Still open, in this todo's design: the
`DividendSource` registry with pairwise reconciliation (massive against yahoo), noting that the
research snapshot still reads `threshold.dividend_event.source_yield_rel_tolerance` and
`.noise_margin`, and that two APR keys lost their last reader (`ex_date_match_days`,
`stable_sessions`): their config retirement is a migration gated on the scope-all stage's
compute, as is judging the two SQL readers that still name the retired source in literals
(`bar_reconciliation_audit.py:336`, `backfill_feature_factory.py:718-720`; correct while the
historical rows stand, never seeing new ones).

## Priority note (moved from PRIORITIES.md, 2026-12-09)

Owner request 2026-10-07. Failure policy done (68f836774, todo 541); the dead IBKR source retired with its reconciliation (7e1fa6a76, 2026-12-05, reviewed). Left: the `DividendSource` registry with pairwise reconciliation, after the scope-all stage; with it, the two unread APR keys' config retirement and a judgment on the two SQL literals that still name the retired source. Dividends already reach `panel.total_return` through the coverage rules.
