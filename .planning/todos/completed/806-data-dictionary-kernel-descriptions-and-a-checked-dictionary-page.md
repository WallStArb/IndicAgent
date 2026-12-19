---
objective: O1
priority: P2
filed: 2026-12-19
source: opus check of the data documentation (2026-12-19, lead 81bcd1 ruling): code and the live schema carry little description of what a column means
status: completed
completed: 2026-12-19
---

# Data dictionary 806a: UCR feature rows, a checked dictionary tool and a generated page

Plan: `docs/plans/2026-12-19-data-dictionary-plan.md` (measurements, steps, decision). The wider idea is `docs/ideas/platform-semantic-and-entity-layer.md`; this todo is its step one. The feature definition lives in UCR (`concept_registry`, domain `feature`), not in a sidecar file or a `Kernel.description` field (806b is dropped unless the gap report shows UCR cannot carry it).

Claimed by 4b7f1e (lead go 2026-12-19; the lead set it claimable). Parts 1 to 3 touch no pinned closure and move no key (no edit under `src/intelligence/features`, `registry.py`, `feature_vector.py` or `feature_factory_config.py`); the description rewrite is a DB row and no closure code reads it.

Gap (re-measured 2026-12-19): 442 kernel outputs, 134 underscore internals that need no row; 326 UCR feature rows; 2 public outputs with no row (`regime`, `regime_volatility`); 20 rows with no output, all deprecated; 73 of 306 live rows with a description under 25 characters; `group_name` free text, 12 values and 13 NULL.

Change:
1. Gap report first, re-run, with the list.
2. A new `check_data_dictionary` tool under `tools/` (like `tools/check_glossary.py`, baseline only shrinks): kernel outputs vs UCR rows with underscore outputs excluded, a new research-path column with no comment and no glossary entry, and a report mapping non-banned glossary terms and the registries to code symbols.
3. One pass rewrites the 73 thin descriptions and adds the 2 missing rows (a sonnet draft from the kernel code, an opus check), landed by one migration (number checked at write time) or an extended `feature_lifecycle`; the lead rules which.
4. A generated page under `docs/reference/` from UCR joined to the live schema comments, with a cross-registry index (APR, ITR, CVR, SCH, UCR, glossary), and a test pinning it to the generator.
5. A CVR namespace for feature groups.

Done when the checker runs in CI with a baseline smaller than today's gap, the page is generated and tested, the description pass has landed, and an independent opus review is clear. Estimate 4 to 6 h (not measured).

## Done (2026-12-19, 4b7f1e)

- Gap report; `tools/check_data_dictionary.py` (public kernel outputs vs UCR feature rows, description floor 25, baseline now 0, `--live` also compares the committed snapshot with the live rows, label-output allow-list); migration 688 (73 thin descriptions rewritten, applied live); generated `docs/reference/data-dictionary.md` and `.json` with a cross-registry index; a no-database CI unit gate for new kernel outputs. Landed: cb7d06b9d, d43a74f28, 18c04bb4b, fb7460d6b, 2f29a44cd, 1b1236f07.
- Not done, by decision: `regime` and `regime_volatility` have no feature row (a row changes the sweep's admitted set); `Kernel.description` dropped (UCR carries the definitions). Not built: a CVR namespace for feature groups (`group_name` is free text, 12 values and 13 NULL) since no use exists today; the entity and concept layers wait for their trigger (`docs/ideas/platform-semantic-and-entity-layer.md`).
