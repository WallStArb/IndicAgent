---
objective: O3
status: completed
priority: P2
filed: 2026-12-25
source: owner 2026-12-25 ("OKR yes"); key results in OBJECTIVES.md
owner: lead
claimable: false
---

# Compute the key results

One read-only script prints each key result in `.planning/OBJECTIVES.md` from its named source, with the date, and says
"not measured" where no source exists yet. No hand-kept numbers. Run at the weekly triage.

- [x] K1.1, K1.2, K2.2, K2.3, K3.1, K3.2, K3.3 from existing sources.
- [x] K1.3, K1.4, K2.1, K2.4: name the record each needs, or drop the key result.
- [x] A test that every key result id in OBJECTIVES.md is printed.

Done 2026-12-25: `tools/key_results.py`. K1.3, K1.4, K2.1, K2.4 and K4.1 print "not measured" with the record each needs.
K3.2 reads about 11.5 hours a day against the hand-written 7.5 in `OBJECTIVES.md` (definition: two or more workers idle
at once, relays excluded, averaged over covered time); the owner's table is not edited here.
