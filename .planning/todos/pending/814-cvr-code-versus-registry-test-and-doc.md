---
objective: O1
status: pending
priority: P2
filed: 2026-12-19
source: opus registry table-or-file review (2026-12-19, `logs/lead/registry-table-vs-file-review-1219.md`)
claimable: true
claimed_by: indicagent-4b7f1e
claimed_at: 2026-12-19T15:50:11+00:00
---

# CVR: a test that code and registry agree

Claimed by 4b7f1e (lead ruling 2026-12-19: claimable now; a test only, no closure module edited). Timing: now (tests and docs sit in no pinned closure); claimable false until the lead rules. The doc part is done (`docs/foundation/controlled-vocabulary-registry.md` refreshed 2026-12-19).

Change: a unit test that the codes hardcoded in code agree with the registry: the `kernels/_hmm.py` regime labels, the `research_*` namespaces and codes in `recipe.py`, and the raw-SQL readers (`services/ohlcv_ingress_contract.py`, `ledger.py`, the API route). Done when the test runs in CI and fails on a code present on one side only.
