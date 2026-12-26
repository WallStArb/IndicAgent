---
objective: O1
gate: "todos 457 and 442 have landed; it runs with the daily families"
priority: P2
filed: 2026-12-19
source: lead brief 2026-12-19 (idea lane); `logs/lead/ctf-coverage-1219.md`; todos 457 and 442
claimable: false
---

# Cross-timeframe family: register and run the 1d family of ctf_momentum and ctf_vwap_align

## What

The preregistration draft is `docs/plans/archive/2026-12-19-ctf-family-prereg-draft.md`: one family of two members (`ctf_regime_align` is deleted in code), 1d full membership first, sign and horizon declared before any return is read, counted once and never per timeframe. The 5m-tier read is a separate later look with its own count. The memory declaration for the two columns' builder is a closure change; it rides the key-move batch of todos 457 and 442, so this cannot run before that batch.

## Steps

- [ ] Lead confirms sign, horizon, family name and panel set (draft sections 2, 4, 10).
- [ ] Read-only check of whether the 2026-12-15d record ran and recorded the two columns; fill the look count.
- [ ] No-look probes (draft section 8).
- [ ] Memory declaration lands in the key-move batch; closure list checked for which pins move.
- [ ] Ledger entry declaring the looks, then one 1d run, then the forward span once.
- [ ] Fix the stale `ctf_regime_align` mentions in `docs/foundation/glossary.md` and the memory note.

## Boundaries

Not claimable until the heavy order frees and the todo 457 and 442 batch lands. No return of this family is read before the ledger entry.
