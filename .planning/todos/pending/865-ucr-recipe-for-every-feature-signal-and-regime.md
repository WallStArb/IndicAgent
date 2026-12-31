---
objective: O2
status: pending
priority: P2
filed: 2026-12-31
source: owner 2026-12-31, chief window ("msybe ucr is what i thought"; "i thought that was our sop and plan")
owner: lead
claimable: false
---

# The concept registry holds a recipe for every feature, signal and regime

Unified design 10.2 (UD-13) makes UCR the recipe book. It is not: recipes are written when a spec is registered, so a
feature no spec ever named has none. The chief's read-only count of 2026-12-31: 11 of 326 features, 5 of 80 families,
14 of 18 members. Design and scheduling only; nothing changes before the 442 read.

- [ ] Generate recipes for every registered feature from the kernel registry and APR (`code_pointer`, `params`,
      `inputs`, `apr_values`), not by hand, and check the count against the registry so a new feature without one fails.
- [ ] Decide whether regimes are a recipe domain. Default (lead, owner veto): one shared pure function per regime with a
      runnable command around it, computed on read; store output only when a consumer needs it (design
      [858](858-macro-and-sector-regime-layer.md)).
- [ ] Recompute regimes on the current data once that code exists; the old values are not reproduced number for number
      (vendor change). Owner 2026-12-31: "new data is better tobrecompute as long as we rebuild the codecas a
      microservice that can be run and compute from our ideas in cvr or wherewver we save and maintain our logic".
