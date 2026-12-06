# The 723 window landing plan

Status: proposed 2026-12-06, awaiting the lead's ruling. Sequences the merges of the re-pin batch (todo 723) and the 12-column, anchored and ridge-book branches. Nothing here has landed.

## Inputs (tips read from origin on 2026-12-06)

| Branch | Tip | Notes |
|---|---|---|
| `wip/batch-723` | 51e908051 | 25 commits, 186 behind main; migrations 640, 641, 648, 649 |
| `wip/12col-builder-passthrough` | 892e25c72 | group A, builder reach pass-through |
| `wip/12col-bc` | c250e0af9 | stacked on group A; migrations 655, 656; reviewed clean (opus, 2026-12-06) |
| `wip/12col-bc-fixes` | 06382e0a1 | nits, date-aligned cache `flight_quality_trailing`; owes an independent review |
| `wip/44-anchored` | 71c417d88 | todo 44 group 1; no migration; plan `2026-12-06-admit-path-dependent-columns.md` |
| `wip/442-ridge-book` | 3fe19920f | no kernel, key or migration overlap |

## Merge order and measured keys

Method: one detached scratch worktree off origin/main (143f9f54c), each branch merged with `--no-ff`, `rebuild_code_key()` and the three `job_code_key` values measured after each step with the worktree's own code on the path (the method reproduces main's recorded keys 0de904b9, 4f67daf5, 6c0c367d, d276d141). Keys are the first 8 hex characters.

| Step | Merge | rebuild | monitoring | proposer | regime_volatility |
|---|---|---|---|---|---|
| 0 | origin/main | 0de904b9 | 4f67daf5 | 6c0c367d | d276d141 |
| 1 | `wip/batch-723` | 217d2bb0 | 1cd75dd4 | 09df93fc | d34c3c25 |
| 2 | `wip/12col-builder-passthrough` | 63d259be | 854d3621 | a59595a5 | cb464fc1 |
| 3 | `wip/12col-bc-fixes` (carries 12col-bc) | 419d0a0e | 3e2a6717 | e19643ff | 06632663 |
| 4 | `wip/44-anchored` | a880a4c7 | 8302ac2c | 0f362039 | a9965bd3 |
| 5 | `wip/442-ridge-book` | a880a4c7 | 8302ac2c | 0f362039 | a9965bd3 |

Every step 1 to 4 moves all four keys; step 5 moves none. The keys at step 4 are not final: groups 2 and 3 of todo 44 and the rebase of step 1 onto current main move them again, so recompute after each real landing and record the values in its commit body. The ordering puts every key move in one batch so the stage recomputes once; the rebuild runs before any sweep, and the 732 item 3 chain precheck must refuse a sweep whose stored batches were written under another rebuild key.

## Conflicts met and their resolution

- Step 1: `tests/unit/test_code_health_ratchets.py`, the vulture whitelist size (main 570, batch 588). The ratchet demands the real size (568 in the simulation); re-measure on the real tree.
- Step 3: `kernels/cross_tf.py`, `_ctf_window_arrays`. Keep `_log_returns(closes)` (same arithmetic as the inline `np.diff(np.log(np.maximum(closes, 1e-10)))`, `EPS = 1e-10`) and take the 12col restructuring of `_htf_bar_arrays` and `_build_ctf_series`.
- Step 4: `tests/fixtures/kernel_parity/production_golden.json`. Never hand merge; regenerate once on the integrated tree.
- `registry.py` and `feature_inputs.py` merge textually. Semantically the anchored branch is checked first in `feature_memory_bars` (registry.py:730-754) and in `column_memory_bars` (feature_inputs.py:408-430). No column declares both an anchored reach and a builder reach today (308 stored outputs: 26 anchored, 12 builder reach, overlap empty). Latent gap: an anchored column reading a builder-reach upstream would have that reach ignored, because the anchored early return skips the non-daily refusal. Close it in the landing with one guard (refuse in the anchored branch when `declares_builder_reach` is true) and a test.

## Migration number map

| Number | Migration | Source |
|---|---|---|
| 640, 641 | sr default lookback, macro basket tags | `wip/batch-723` |
| 642 | drop `system_events` | `wip/711-642`, rides the batch |
| 643 to 647 | on main | |
| 648, 649 | ic_measure time chunk rows, ic_sweep min bar fraction | `wip/batch-723` |
| 650 | drop `universe_membership_pre605` | landing branches (the `wip/711-644` copy named 644 clashes with main's 644) |
| 651, 652, 653 | held identity gap years, ohlcv load file manifest, concept evaluation pre rebuild reset | own wip branches |
| 654 | massive load throughput floor APR | `wip/741-floor-apr-migration` |
| 655, 656 | ctf momentum horizon APR, flight quality trailing | `wip/12col-bc` |
| 657 | short interest | `wip/short-interest-pit`, renumbered from its 654 (clash) |
| 658 | group 2 APR keys (ret_autocorr, variance_ratio, vwap_dev windows) | todo 44 group 2 |

After steps 1 to 4 the simulated tree has no duplicate number (`test_migration_number_uniqueness` green). Numbers apply live in the order they land; a gap in the live database fails the live-catalog gate, so 642 and 650 to 654 land with their owners or are renumbered at the landing.

## Golden and tests

- Golden: regenerate `production_golden.json` once on the integrated tree. Expected movers: the 26 certified anchored columns (step 4) and `ctf_momentum` (step 3). `test_production_path_golden` fails 16 cases until then (anchored digests, for example 26 columns on `real|XLE|5m`).
- Finding 1 of the 12col review: add `flight_quality_trailing` to the golden manifest in that same regeneration commit, so the column has a real-data digest.
- `test_sweep_nlooks` EXPECTED is red until the pin. Measured on the merged tree, the admitted-column count per timeframe is 5m 242, 15m 241, 1h 242, 1d 226, each +11 against the current EXPECTED first element; the second element of each pair is re-measured at the landing. Update EXPECTED in the golden commit with the ledger note.
- Ratchets: vulture whitelist and any complexity census re-measured on the integrated tree.
- Gates per landing: the full suite on the final head, `tools/lint_env_check.sh`, the determinism proof for edits under `src/intelligence/research/` (`feature_inputs.py` is edited; `tools/gate.py` fails until todo 746 is ruled), an independent review of `wip/12col-bc-fixes` and of the integrated head, and no live fingerprinted run importing the kernel modules while the keys move.

## Not measured

The full suite, `lint_env_check`, mypy, the determinism proof, the regenerated golden values, and the final vulture size; the rebase of `wip/batch-723` onto current main (the simulation merged onto main directly); groups 2 and 3 of todo 44.
