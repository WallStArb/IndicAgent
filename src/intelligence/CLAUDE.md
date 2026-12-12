# Intelligence layer (Ring 1)

Domain code: pure functions over arrays, state at the edges. Ring rule, naming and the research invariants are in the root `CLAUDE.md`; this file lists what lives here now. Package docstrings in each `__init__.py` and each module's own docstring are the source of truth for details.

## Packages

| Package | What it is |
|---|---|
| `bars/` | Pure bar-integrity modules (scrub rules, seam detection, the daily rule (`daily_rule.py`, d2-v6, in force since the step 7 rebuild (2026-11-16)), canonical selection from `ohlcv_raw`, verdict gate, D0 labels, gap planning, session grids, the vendor-ingress seam). |
| `features/` | The feature kernels and their contract: 31 tracked files, listed below. Every `feature_vectors` column is computed here. |
| `research/` | The research DAG (S0 snapshot to S8 book test), runner, panel kernel (`panel.forward_returns`), spec; listed below. Edits here require `repro_frozen` to report bit-identical. |
| `statistics/` | Test statistics, StepM and the shared numeric kernels. Same `repro_frozen` rule. |
| `measure/` | The fresh IC engine's three jobs as pure functions: proposer, IC term structure, member monitoring. |
| `ensemble/` | Shrinkage covariance, IC shrinkage and mean-variance weights. |
| `portfolio/` | Instrument-level portfolio construction primitives. |
| `regime_signals/` | Signal-type registry for regime modules. |
| `utils/` | `core.py` (shared helpers) and `gradient_utils.py` (gradient transformation functions). |
| `concept_registry_service.py` | UCR; the only writer of a concept status. |
| `universe_membership.py` | Stage 2 universe rule (pure, preregistered constants); writer is `services/universe_membership_writer.py`. |
| `security_type.py` | Class mapping that resolves one type per security from its list labels; writer is `services/security_type_writer.py` (todo 648). |
| `hmm_jit.py` | Numba JIT forward filter for HMM regime inference. |
| `spread_leg_pairs.py` | The `spread_leg` pair check (todo 678): every tagged pair names existing, reciprocal instruments; pure, read by the nightly reconciliation audit. |

## features/ (31 files)

Top level (6, with the empty `__init__.py`):

| Module | What it does |
|---|---|
| `external_inputs.py` | External kernel inputs on the row grid: bar arrays with per-series constants, daily macro records, daily-family records and cross-timeframe values, as of each row's bar end. |
| `feature_factory_config.py` | `FeatureFactoryConfig`, the frozen APR-backed parameter container every feature kernel reads. |
| `feature_vector.py` | `FeatureVector`, the column schema of `feature_vectors` as a dataclass; its field order is what `ic_measure` and the row contract read. |
| `feature_vector_persistence.py` | Persistence contracts for feature rows: the `feature_vectors` row contract. |
| `macro_basket.py` | The macro basket: which instrument holds each macro role (todo 475). |

`contract/` (4): the kernel contract, a pure library.

| Module | What it does |
|---|---|
| `__init__.py` | Package marker: the registry and the causality probe. |
| `registry.py` | Kernel registry: declared inputs, memory and dtype over pure compute functions. |
| `causality_probe.py` | Causality probe and memory check over the pure kernel entry point. |
| `derived_inputs.py` | Inputs derived from the bar fields once per call by the registry layer, not by each kernel. |

`kernels/` (19): one module per feature origin.

| Module | What it does |
|---|---|
| `__init__.py` | Package marker for the kernels. |
| `_cache_state.py` | `FeatureCache`, the mutable state container for slow-changing features. |
| `_hmm.py` | Walk-forward HMM math for the regime kernels. |
| `_primitives.py` | Shared rolling and ATR helpers imported by kernels and the factory. |
| `_windowed.py` | Trailing-window families the registry owns: maximum-distance and VWAP-deviation statistics. |
| `bar_statistics.py` | Daily-source bar statistics: hurst, shannon, garch_ratio, hma_slope_z, adx. |
| `calendar.py` | Calendar and session-time kernels. |
| `control.py` | Canary control kernels. |
| `cross_tf.py` | Cross-timeframe kernels: the CTF source series, the higher-timeframe as-of join, pass-through and divergences. |
| `distribution.py` | Return-distribution and scale kernels. |
| `dividend.py` | Dividend kernels: the trailing dividend yield. |
| `liquidity.py` | Bid-ask spread estimators from OHLC bars: Corwin-Schultz and Roll. |
| `macro.py` | Cross-asset and factor-beta pass-through plus the two macro products. |
| `price.py` | Price dynamics kernels. |
| `regime.py` | Walk-forward HMM regime kernels. |
| `residual.py` | Market-residual kernels: the single-name stat-arb residual family. |
| `smc.py` | Smart money concept kernels: order blocks, fair value gaps, liquidity sweeps, zones, BOS/CHoCH. |
| `volume.py` | Volume and order-flow kernels. |
| `vp_sr.py` | Volume profile and structure kernels: session VP, POC, support and resistance, swings, Fibonacci zones, session levels. |

`research_kernels/` (2): research-only kernels under the registry contract.

| Module | What it does |
|---|---|
| `__init__.py` | Package marker for research-only kernels. |
| `rolling.py` | Vectorized trailing-window kernel for research: the percentile family. |

## research/ modules

| Module | What it does |
|---|---|
| `snapshot.py`, `store.py` | S0: the only node that reads Postgres, read-only and content-hashed; `store.py` is the on-disk form of every snapshot. |
| `panel.py`, `transforms.py`, `membership.py`, `dividends.py`, `clock.py`, `align.py`, `data_quality.py` | The panel (dense `[row, symbol]` arrays and `forward_returns`), its transforms, point-in-time membership mask, total-return prices, availability clock, the only two-clock align node, and S0 data-quality pinning. |
| `feature_inputs.py`, `kernel_source.py`, `member_memory.py`, `member_sources.py`, `smoothing.py`, `signals.py`, `families/` | Feature reads and signal sources: S0 feature-read decisions, registry and research kernels on a panel, member memory, panel-source members and orthogonalization, the smoothing menu, signal sources; `families/` is the only package a spec's member paths may point into. |
| `factors.py`, `guards.py`, `portfolio.py`, `evaluate.py` | S1 residual returns, S3 guards and gross arm returns, S5 arms on the real panel and whole-panel shifts. |
| `combiner.py`, `combiner_multi.py`, `certificate.py`, `construction.py`, `horizon.py`, `legs.py`, `contribution.py` | S7 combiners (single and multi-input ridge), fitted-book admission, the construction and horizon rules, session-legs panel, contribution accounting. |
| `book.py`, `pod.py`, `timing.py`, `timing_persistence.py`, `power.py`, `synthetic.py`, `static_sizes.py` | S8 book test, pod books, the tested series (and the unadopted persistence-robust variant), synthetic power check and its panels, the per-family static-size precondition. |
| `null_battery.py`, `null_battery_*.py`, `null_panels.py`, `battery_pass.py` | The E17 H0 batteries per family and the StepM-level batteries, their shared stress primitives, and stored pass records a real run requires. |
| `spec.py`, `recipe.py`, `provenance.py`, `runner.py`, `ledger.py`, `evidence.py`, `legacy_cards.py` | The pre-registered spec, recipe hash, git provenance checks, the runner, the S6 ledger (sole writer of `research_run`), the evidence record and summary cards as ledger input. |

## Removed

The v2.x signal path, plugin tiers, executor, typed bus and I8 AI stack are deleted; `pipeline/` is gone. The archive is the local git tag `archive/v2x-ai-stack-2026-10`; the pre-removal text of this file is in git history at that tag.
