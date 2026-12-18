# Single-name book cross-sectional correlation structure (2026-09-15)

Status: stub 2026-12-18. Phase 174 diagnostic. The full prior text is in git history: `git log --follow -- docs/research/phase174-single-name-book-correlation-structure-2026-09-15.md`; last full commit `96773213c`. This stub also absorbs the residualized-correlation doc (`docs/research/phase174-residualized-correlation-and-ic-engine-methodology-check-2026-09-15.md`, removed 2026-12-18; last full commit `32149271f`, find it with `git log --follow -- <path>`). The reusable code was `scripts/analysis/universe_expansion_correlation_structure_check.py`, deleted in `e2cc0299d` (186-16; read it with `git show e2cc0299d^:scripts/analysis/universe_expansion_correlation_structure_check.py`); the gate that used this baseline is in `docs/research/phase174-down-cap-correlation-gate-verdict.md`.

Purpose: check whether adding raw symbols to the 128-name single-name equity book raises effective breadth proportionally, before a large down-cap backfill (D-09/D-10 in `174-CONTEXT.md`).

## Method

- Population: `instrument_tags` symbols tagged `single_name_equity` (128), 117 retained after dropping 11 with under 95% daily-bar coverage since 2018 (BNTX, COIN, CRWD, CTVA, DOCS, DOW, GEV, LIN, ODFL, RVMD, UBER).
- Data: `market_data_ohlcv_tradeable`, `timeframe='1d'`, 2018-01-01 to 2026-09-02 (2,175 days); close-to-close log returns (a descriptive characterization, not an IC measurement).
- Regimes: `market_regimes` with `regime_group='equity'`, `tf='1d'`, joined on date.
- Effective breadth: `n_eff = N / (1 + (N-1) * avg_pairwise_corr)`.

## Results

| Regime | N | Avg pairwise corr | Median | PC1 variance share | PC1-3 variance share | n_eff |
| --- | --- | --- | --- | --- | --- | --- |
| All regimes (unconditional) | 117 | 0.3164 | 0.3050 | 33.50% | 45.32% | 3.10 |
| low_bull | 117 | 0.1731 | 0.1624 | 20.09% | 35.05% | 5.55 |
| mid_bull | 117 | 0.1423 | 0.1244 | 17.43% | 32.94% | 6.68 |
| high_bull | 117 | 0.3020 | 0.3097 | 33.24% | 47.92% | 3.25 |
| high_neutral | 117 | 0.2030 | 0.1977 | 22.62% | 37.08% | 4.77 |
| high_bear | 117 | 0.4789 | 0.4832 | 49.49% | 61.01% | 2.07 |
| mid_bear | 117 | 0.3213 | 0.3103 | 34.78% | 46.92% | 3.06 |
| mid_neutral | 117 | 0.2061 | 0.1926 | 22.96% | 36.07% | 4.70 |
| low_neutral | 117 | 0.1985 | 0.1894 | 22.20% | 34.71% | 4.87 |
| low_bear | 117 | 0.3111 | 0.3060 | 33.53% | 46.82% | 3.15 |

N is 117 in every row.

## Findings

1. The book delivers about 3 independent bets out of 117 symbols, consistent with the separately measured 8.4 effective breadth against 230 raw features.
2. `high_bear` is the worst case (PC1 about 49%, n_eff about 2.1); common-factor dominance peaks when idiosyncratic signal is most needed.
3. Because n_eff tends to 1 / avg_corr as N grows, more large-cap names cannot lift breadth past about 3.2. Effective breadth does not scale with symbol count, so the down-cap hypothesis (D-02) is the lever.
4. This cannot test the down-cap hypothesis (no down-cap history existed); D-10's pilot gate does that.

## Residualized correlation does not gate D-10

Each symbol was regressed on SPY (closed-form OLS, the `equity_beta` convention) and the same statistics re-run on the residuals. Unconditional average correlation fell from 0.3168 to 0.0417 and n_eff rose from 3.10 to 20.05; `high_bear` went from 0.4789 to 0.0334 (n_eff 2.07 to 23.99). Mean fitted beta was 0.987, so most of the raw poor diversification is shared market beta.

It still does not gate D-10. The old IC engine ranked each feature across all symbols and timestamps of a pooled `(tf, regime)` cell, with no per-timestamp demeaning, so market-wide moves were not netted out of realized IC. Raw correlation therefore matched what limited its effective breadth, and D-10's thresholds (0.10 unconditional, 0.30 in `high_bear`) stayed raw. The residualized view is a non-gating diagnostic in the check script. If cell computation later standardized per timestamp before ranking, the residualized structure would become the relevant proxy and the thresholds would need re-deriving.

## Reproduction

Query: `instrument_tags` filtered to `tag='single_name_equity'`, joined to `market_data_ohlcv_tradeable` (`timeframe='1d'`) and `market_regimes` (`regime_group='equity'`, `tf='1d'`). The original analysis was an ad hoc script not committed at the time; PC variance shares came from `np.linalg.eigvalsh` on the filled correlation matrix and the pairwise summary from `pandas.DataFrame.corr(min_periods=20)`. Plan 174-14 later turned it into the committed script named above.
