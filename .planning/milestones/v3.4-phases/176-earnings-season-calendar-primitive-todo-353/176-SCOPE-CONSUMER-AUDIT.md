# Plan 176-05 audit: who reads feature_ic_scores (stub)

Status: closed 2026-09-23. All 39 files outside the engine and the trainer were read. Rows with `regime_scope='earnings_season'` were
measurement only and fed no weighting, emission, lifecycle or promotion decision; every reader that drove a decision already excluded
them or was patched to. The chain it audited is deleted (phase 186).

Cut 2026-12-31. Full text: `git show d4c1f5753:.planning/milestones/v3.4-phases/176-earnings-season-calendar-primitive-todo-353/176-SCOPE-CONSUMER-AUDIT.md`.
