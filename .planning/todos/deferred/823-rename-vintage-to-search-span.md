---
objective: O1
gate: "the 442 read is done, and a batch already moves a closure hash"
priority: P3
filed: 2026-12-22
source: owner via lead 29586f 2026-12-22 ("vintage_1" is context-free and fails the Renaissance test); senior dev 7fbee6
claimable: false
---

# Rename `vintage` to `search_span`, and the other vague names in its closure

End state: no research code, spec literal, column or glossary entry says `vintage` for the data span before `alpha.validation.oos_start`; the name is `search_span`, pairing with the existing `forward_span`. The glossary keeps one note that ALFRED uses "vintage" for revision snapshots (glossary line 1192), so the external sense stays distinguishable.

Why: "vintage_1" says nothing without the glossary, and "Vintage 1" implies a Vintage 2 that does not exist. Every counted test is charged to this span, so its name should read plainly in a spec, a ledger row and a gate.

Surface found 2026-12-22 (a grep, not a full audit):

- Spec literal: `factor_spec: Literal["vintage_1"]` (`src/intelligence/research/spec.py:415`), `FACTOR_SPECS = {"vintage_1": VINTAGE_1}` (`runner.py:154`), `FACTOR_SPECS["vintage_1"]` in `null_battery.py`, `null_battery_overnight_intraday.py` and `null_battery_daily_residual.py`, `factors.py` (`VINTAGE_1`), `scripts/research/generate_combined_feature_spec.py:328` and `scripts/research/determinism/workloads.py:202`, and `factor_spec: vintage_1` in 18 files under `research/specs/`.
- Prose and identifiers: `ledger.py` (`vintage` fields on the request and run records, `charged_book_tests(vintage)`, SQL on `research_run.vintage`), `book.py`, `null_battery_persistent_h5_stepm.py`, `null_battery_stepm.py`, `battery_pass.py`, `power.py`, `combiner.py`, `pod.py`, `factors.py`, plus scripts (`select_books.py`, `run_spec.py`, `stepm_null_battery.py`, `render_research_ledger.py`) and `src/api/routes/research.py`.
- Glossary: the `vintage` entry (line 1523) and the references at lines 1413, 1673, 1683, 2291 and 2615.

Hazards the plan must settle first:

- [ ] The literal feeds recorded spec hashes. Renaming `vintage_1` moves every recorded spec hash unless the hash input keeps the old string or the model accepts both through an alias that normalizes before hashing. Decide which, with a test that a recorded spec still hashes to its recorded value.
- [ ] Determinism proof: `.venv/bin/python tools/gate.py` on the head, every committed capture bit-identical (research and statistics edits, CLAUDE.md "Determinism proof").
- [ ] A ledger entry for the change (it touches the hash input path).
- [ ] Stored rows: `research_run.vintage` holds the old string. Either a migration plus the alias plan, or the column keeps its name with a mapped read; state which and why. A migration on a compressed table needs the VACUUM rule if it changes a column type.
- [ ] No live fingerprinted run imports a touched module: the E17 battery starts about 2026-12-22 09:40Z and imports the null_battery and runner closure; the change waits until after the 442 counted read, in a batch that already forces a rerun if it moves a closure hash (see 820).
- [ ] The retired-term check (`tools/check_glossary.py`) lists `vintage` as banned in new code only after the rename lands.

Other vague names met in the same closure, candidates for the same pass (each needs a ruling; the definition is what the code does today):

- `VINTAGE_1` / `FactorSpec()` in `factors.py`: the one residualization setting (252-session window, 21-session refit, 5 components); a plainer name is `default_factor_spec` or `search_span_factors`.
- `book_v1` (research/specs/book_v1.yaml, cited in `null_battery.py`, `spec.py`, `runner.py`, `certificate.py`): the first frozen ridge book spec; a numbered suffix with no v2; a name that says the book (for example the combined-feature ridge spec) reads better.
- `kappa_0.5`, `kappa_0.2`, `kappa_0.5_static` (null battery scenarios): the horizon-rule weight kappa at 0.5 or 0.2, with a static per-cell sd; the scenario names should say what is varied.
- `at_03` (`null_battery_overnight_intraday.py`): the leg standard deviations all set to 0.3; a name like `leg_sd_030` says it.
- `s1` (a scenario flag in `null_battery.py`) and `legs_s1_leg_stress`: the scenario residualizes through `runner.compute_residuals`; `s1` is the pipeline stage name, so `residualized` says it.
- `h5`, `h26` in spec file names and `null_battery_persistent_h5_stepm`: the horizon in sessions; spell `horizon_5` where a new name is chosen.

Gates: the determinism proof, an independent review (hash input path and ledger), `tools/lint_env_check.sh`, the full suite, and the glossary check. Do not start while a fingerprinted run or the E17 battery holds the closure. No code changes in the filing commit.
