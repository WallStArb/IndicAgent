---
objective: O1
status: pending
priority: P2
filed: 2026-12-19
source: opus registry table-or-file review (2026-12-19, `logs/lead/registry-table-vs-file-review-1219.md`)
claimable: false
---

# Record every APR value a counted run reads

Parked, not claimable until the lead rules. Timing: key-move batch (`runner.py` is hashed whole in the persistent closure, so the edit waits).

Gap: `ContributionConfig` is read from APR and not visibly recorded with a run; `seed`, `samples` and `cluster_corr` look unused (unverified). Change: record every APR value a counted run reads in the run record, contribution settings first, and delete any key that is unused. Done when a counted run carries every APR value it read and a test pins the list. Reference: `docs/foundation/adaptive-parameter-registry.md`, "Storage decision".

## Design (2026-12-19, read only; design only, nothing edited)

### Inventory: what the counted-run launcher reads (`scripts/research/run_spec.py` `_apr`) against what the record carries

| APR key | Used by | Moves a decision | Recorded today |
| --- | --- | --- | --- |
| `alpha.research.vintage_id` | `BudgetConfig`, ledger `start_runs` | yes (which budget a look is charged to) | yes, `research_run.vintage` |
| `alpha.research.budget_m`, `screen_alpha` | the S8 bar (`alpha / M`), `evidence.screen` | yes | yes, recipe `apr_values` (hashed) and the evidence `screen` block |
| `...contribution.shapley_exact_max_families` | `contribution.required_subsets` and `account` (how many subset refits run, whether Shapley is computed) | indirectly yes: it sets how many `subset_refit` rows a book writes, and those are counted attempts that `select_books` puts in the vintage's StepM candidate set (`select_books.py:102,110`), so it sizes the multiplicity universe | not as a value (the refit rows are in the ledger); only the words "needs 4 to N families" in a `not_computed` reason |
| `...contribution.shapley_samples`, `shapley_seed`, `cluster_corr` | nothing | no | no |
| `alpha.research.segment.*` (4 keys) | `segments.attempt_segments` | no (disclosure) | yes, `config` beside the table (`segments.py:398`) |
| `alpha.research.term_structure.min_band_shifts` | `runner._term_structure_block` and `kappa` | no (disclosure, never a selection input; it decides whether the block, its band and `kappa` exist) | no: `TermStructureRecord` (`evidence.py:47-63`) carries status, lags, ic, band, `n_shifts` and `k_max` but not the threshold (verified by the opus check) |
| `infra.research_runner.workers`, `infra.blas_threads_per_worker` | pool size, BLAS threads (a `ridge_multi` book is forced to 1) | no, except float summation order for a non-`ridge_multi` book | no |
| S0 dividend dispute parameters (`threshold.dividend_event.*`) | `snapshot.py` at S0 (and re-read by `runner._dividend_columns` for the size estimate) | yes | yes, snapshot manifest `dispute_rule` |
| `alpha.validation.oos_start` | S0 refuses any `end_exclusive` past it (`snapshot.py:1321-1328`) | yes | yes, snapshot manifest (`snapshot.py:1460`) |
| `infra.research.snapshot_feature_chunk_symbols`, `snapshot_feature_column_block` | S0 read sizes and the memory estimate | no (their comment: no value or byte changes) | no |

Verified by grep: `shapley_samples`, `shapley_seed` and `cluster_corr` are read by the launcher and carried in `ContributionConfig`, and no production code reads them. The only callers of `contribution.shapley_sampled` and `contribution.correlation_clusters` are tests. So the todo's "look unused" is confirmed: three dead keys, two dead functions, three dead fields. (Possible intent: a sampled Shapley for more families than `exact_max_families`; `account` instead writes `not_computed` with a reason, so the path is not wired.)

### The edit

1. Delete the three dead fields from `ContributionConfig` (`runner.py`) and their launcher reads (`_CONTRIBUTION_KEYS` and the `ContributionConfig(...)` call in `run_spec.py`); delete `shapley_sampled` and `correlation_clusters` from `contribution.py` with their tests and their entries in `tools/vulture_whitelist.py` (lines 235-237, 253, 257), unless the lead wants sampled Shapley wired instead (recommendation: delete; the exact path covers the families a book has).
2. Record `exact_max_families` in the contribution block (`contribution.account` writes `settings: {"exact_max_families": N}`, bump `contribution.SCHEMA`), and the `min_band_shifts` value in `TermStructureRecord` (`evidence.py`, also in the closure). Not in the recipe `apr_values`: neither moves a t or p, and adding a key there changes every book's recipe hash. A `ridge_multi` book never carries a contribution block (`run_spec.py:318-319`, `runner.py:1085,2685` refuse the combination), so for those the refit count is not recorded this way; say so in the test. Verified: no recipe, spec or evidence hash covers the block, the only reader is `ledger._contribution_headline` (reads `headline`), and no test pins the block's keys.
3. One classification test: every key `_apr` reads is listed in exactly one of three tuples (RECIPE, EVIDENCE, EXECUTION), each RECIPE or EVIDENCE key is found in the record a stub run writes, and an unlisted key fails. That is the "test pins the list". Execution keys (workers, BLAS) are recorded by the launcher log only; say so in the test, not in the evidence.
4. A migration deleting the three `config_schema` keys is optional and not part of the first batch: a dead key is harmless in the table, and a delete needs the 633 history rewrite bypass. If migration 689 (todo 812) has landed, its guard seed and `tests/unit/test_apr_guarded_keys.py` list these three keys (the test imports `_CONTRIBUTION_KEYS`), so removing them from `run_spec.py` means editing the 689 seed list in a follow-up migration (`DELETE FROM config_guarded_key`) and that test in the same change.

### Closure moved and size

`runner.py` and `contribution.py` sit in `src/intelligence/research`, hashed whole into the persistent closure: the edit moves the persistent `code_content_key` and waits for the key-move batch. No counted statistic moves (the contribution block is diagnostic), so the determinism proof is expected to replay bit-identical; `tools/gate.py` still runs, and the changed contribution lines need a capture that executes them or a `--waive`. `scripts/research/run_spec.py` is not in any closure (`FIRST_PARTY_PACKAGES` is `src` and `services`, `src/core/code_identity.py:37`); editing it moves no key. The persistent closure is 119 modules including `runner`, `contribution`, `evidence`, `segments`, `recipe` and `ledger`; the module source is normalized before hashing, so a comment-only edit does not move it. `battery_pass.battery_code_key` hashes only named runner functions and `ContributionConfig` is not among them. The `runner_book` determinism workload builds no contribution and no `min_band_shifts`, so the captures stay bit-identical, and `tools/gate.py` flags the changed lines (no capture executes `contribution.account` or `_term_structure_block`) so the edit carries a `--waive` or a new capture. Estimate (not measured): 2 h with the gate, one review round (a launcher and a record writer), fits the key-move batch.
