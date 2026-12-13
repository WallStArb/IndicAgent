# Post-rerun prep: K=3 refusal share (todo 583) and concept layer reset (todo 571)

Items run after the corpus rerun has written the rebuilt `feature_vectors` and no heavy job is running. Nothing here has been run; the queries and steps are written ahead so the day the rerun lands is mechanical. Read-only queries use one connection and one timeframe at a time. Judge every result by the printed numbers, never a tail.

## 583: refusal share of the K=3 regime fit on the full 1d universe

Goal (todo 583 "Done when" 1 and 2): count the names with no regime at all and the share of walk-forward segments the occupation gate refused, then either fix the cause or declare those names regime-unknown before any 1d spec segments by regime.

Facts the queries rely on:
- `feature_vectors` is keyed `(symbol, tf, bar_ts)`. The trend HMM's `regime` and the volatility HMM's `regime_volatility` are non-null only where the walk-forward segment was written (segment status 1, `src/intelligence/features/kernels/_hmm.py`, status codes at line 1073). Refused segments (status 2 degenerate occupation, 3 not converged) leave the column NULL.
- Todo 661 closed without a stored status column: presence of the regime column is the written-segment test, as `scripts/ops/ops_hmm_refusal_screen.py --stored` already uses.
- K=3 is the decided 1d value (E20, migration 566). Warmup rows are NULL by design, so judge a name only from its first written row.

Per-name coverage on 1d, trend HMM (run once, then repeat with `regime_volatility`):

```sql
WITH per_name AS (
  SELECT symbol,
         count(*)                                   AS rows_total,
         count(regime)                              AS rows_written,
         min(bar_ts) FILTER (WHERE regime IS NOT NULL) AS first_written
  FROM feature_vectors
  WHERE tf = '1d'
  GROUP BY symbol
)
SELECT
  count(*)                                                   AS names,
  count(*) FILTER (WHERE rows_written = 0)                   AS names_no_regime,
  count(*) FILTER (WHERE rows_written > 0
                   AND rows_written < rows_total)            AS names_partial,
  round(100.0 * count(*) FILTER (WHERE rows_written = 0) / count(*), 2) AS pct_no_regime,
  percentile_cont(0.5) WITHIN GROUP (ORDER BY rows_written::float / rows_total)
                                                             AS median_written_share
FROM per_name;
```

Names with no regime, for the declaration list (write to a file, do not load into a table):

```sql
SELECT symbol, count(*) AS rows_total
FROM feature_vectors
WHERE tf = '1d'
GROUP BY symbol
HAVING count(regime) = 0
ORDER BY symbol;
```

Refusal reason (refused-segment share by status) needs a recompute, not a stored read, because the status is not stored. Use the existing instrument, 25 to 100 names at a time, outside any heavy job:

```bash
.venv/bin/python scripts/ops/ops_hmm_refusal_screen.py --tf 1d --n-components 3 \
  --symbols-file <names_no_regime.txt> --out <scratch>/583_k3_refusal.jsonl
.venv/bin/python scripts/ops/ops_hmm_refusal_screen.py --summarize <scratch>/583_k3_refusal.jsonl
```

Compare the summary against the K sweep table in todo 583 (1d refusal set at K=3 refused 29.9 percent of segments, 2.2 percent of names with zero output, median written share 76.1 percent). A stored share far from that means the rebuild and the screen disagree: stop and report before declaring anything.

Decision rule: names with zero output and a refusal reason of `degenerate_occupation` on every segment are declared regime-unknown in the research panel (a spec that segments by regime drops them and says so); any other reason is a defect to fix, not a declaration. Record the counts and the declaration in todo 583, then close its "Done when" items 1 and 2.

## 571: concept layer reset

Follow todo 571, section "Build-ahead 2026-12-04", which replaces the earlier plan here. Do not
demote the `active` features to `candidate`: a feature's status means data quality, and nothing
promotes a `candidate` back without a per-concept operator override, so the demotion would strand
them all. On 2026-12-12 `concept_evaluation` holds no rows and `concept_registry` holds 288 active,
18 candidate and 20 deprecated feature concepts.

## Other parked measurements

- Todo 558 (`ret_acf1_z` against `ret_autocorr_1`, feature against feature, not counted): pooled and
  per-name correlation on 1d rows before 2025-12-24; a redundancy finding fills `redundancy_group`
  through the registry service and drops nothing on its own.
- Todo 461 (`gap_z`, counted): never an ad hoc query; its cells are read from the first 1d IC pass.
- Todo 466 (303 and 304 regime benchmark, counted): a runner spec declared before it is read.
