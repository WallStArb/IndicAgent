---
objective: O1
priority: P2
filed: 2026-12-19
source: opus registry table-or-file review (2026-12-19, `logs/lead/registry-table-vs-file-review-1219.md`)
status: completed
completed: 2026-12-19
---

# CVR: a test that code and registry agree

Claimed by 4b7f1e (lead ruling 2026-12-19: claimable now; a test only, no closure module edited). Timing: now (tests and docs sit in no pinned closure); claimable false until the lead rules. The doc part is done (`docs/foundation/controlled-vocabulary-registry.md` refreshed 2026-12-19).

Change: a unit test that the codes hardcoded in code agree with the registry: the `kernels/_hmm.py` regime labels, the `research_*` namespaces and codes in `recipe.py`, and the raw-SQL readers (`services/ohlcv_ingress_contract.py`, `ledger.py`, the API route). Done when the test runs in CI and fails on a code present on one side only.

## Done (2026-12-19, 4b7f1e)

`tests/unit/test_cvr_code_vs_registry.py` compares the codes in code with the codes the migrations seed (the CI replay seeds differently from live, so it parses the migration SQL, ignoring semicolons inside quoted seed text): the `_hmm.py` trend and volatility labels against `regime_hmm` and `regime_volatility`, the combiner, construction-rule and timeframe codes in `recipe.py` and `spec.py` against the three `research_*` namespaces, and the namespaces the ingress contract and the ledger name. A code on one side only fails; a migration that deprecates or deletes a code in a compared namespace fails the guard test. No disagreement exists today (live matches the seeds). Not built: a `--live` hand check (the live codes equal the seeds today; add it if a migration ever edits a code).
