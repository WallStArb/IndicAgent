# Retired reference and design docs (archive stub)

**Date:** 2026-12-12 (docs lane 8, lead ruling a6fb49)
**Pre-delete head:** `ebcbf9f7a`. Full text of each path: `git show ebcbf9f7a:<path>`; `git log --diff-filter=D -- <path>` finds the deleting commit.
**Also deleted without a stub (duplicates or deleted subsystems):** `docs/operations/operations-memory-performance.md` (v2 agent memory benchmark, nothing carries over), `docs/reference/naming-conventions.md` (duplicate of `docs/foundation/naming-system.md`), `docs/reference/documentation-standards.md` (duplicate of `docs/foundation/documentation-system.md`, which gained its two residual rules).

## `docs/foundation/model-selection-principle.md`

Design only, never implemented (no gate in src, services, scripts or tests). Ideas kept:
- Prefer the simpler model when performance is a statistical tie or the gain is below a complexity penalty; prefer the complex one only when the gap is significant (p < 0.05) and exceeds the penalty.
- Complexity = parameter count x inference latency x training time; penalty weight default 0.5, never calibrated. Applies to shadow candidates only; rejection is reversible; complexity scores are logged.
- Modern home: StepM selection plus positive net expectation (`docs/foundation/principles.md`, "resist overfitting"); there is no separate gate. The genericised playbook copy was deleted 2026-12-23 (todo 826); git history holds it.

## `docs/foundation/v3-north-star.md`

Outcome: the North Star blockquote moved to `docs/foundation/north-star-truths.md`; the bar-aligned versus ambient vector split is in `docs/ideas/platform-blueprint.md`, section 14. Ideas kept:
- Seven measurement invariants, each with a current home: executable returns (kernel `panel.forward_returns`), walk-forward before promotion (E15-E18), stability over magnitude (E17 battery, S3 guards), regime-stratified not pooled (`market_regimes`), automated decay with hysteresis (per-member monitoring), causal labels only (`temporal_integrity`), non-overlapping windows (battery and kernel target conventions).
- V1 quant, V2 microstructure, V3 macro, V4 calendar are bar-aligned; V5 flow, V6 derivatives, V7 qualitative, V8 fundamental are ambient and expire to neutral, not to their last value. No vector earns data spend until its score shows positive out-of-sample IC.

## `docs/operations/massive-final-capture.md`

The job ended (todo 600 closed; `--verify` exit 0, mirror verified, commit `9dc76c93d`). Vendor behaviour facts moved to `docs/reference/massive-plan-entitlements.md`. Ideas kept:
- Total actual 7.70 GB gzip, 98,379 records, 0 defects, 98,381 files and 7,810,833,420 bytes on both sides of the mirror. Not captured: options daily aggregates (millions of requests), fx and crypto aggregates beyond 30 pairs (owner ruling 2026-11-26), full trades and quotes tapes (4.1 TB and 15.2 TB).
- Layout: `data/massive/reference/<endpoint>/<captured_at>/<key>__pNNNN.json.gz` plus `final_manifest/<captured_at>.jsonl` and `.summary.json`; pages written to `.part`, fsynced, renamed, then recorded; resume skips a recorded page whose size and sha256 match.
- Tape slice: 20 sessions 2026-10-29 to 2026-11-25, 40 files, 327.2 GB, kept beside 8 older days for slippage calibration; excluded from the ubuntu2 mirror. Tool: `scripts/infrastructure/massive/massive_final_capture.py` stays.

## `docs/reference/renaissance-naming-philosophy.md`

Not canonical; reasoning for `docs/foundation/naming-system.md` sections 1 and 5. Ideas kept:
- Whiteboard test (would a quant understand the object's role from the name), survival test (does the name stay right if the mechanism is swapped), portability test (Ring 0 only: reusable unchanged in another system).
- A name is correct if a domain expert can predict role, inputs and output contract from it alone.
- Names encode role, not version: an internal model change does not rename the class; version lives in an attribute.

## `docs/data/data-streaming.md`

Status was stale v2.x (topic catalog and ADRs of the removed pipeline). The dormant streaming path is described by CLAUDE.md "Data flow", `src/core/stream_keys.py` and `docs/operations/operations-infrastructure.md`. Ideas kept:
- Kafka is transport, not a state store; every topic key comes from `src/core/stream_keys.py`; topic pattern `{env}.{category}.{subcategory}.{name}`, one consistent env prefix across a deployment.
- One exclusive consumer group per service; every payload-parsing consumer has a dead-letter topic; shadow mode runs for parity before promotion.

## `docs/architecture/archive/architecture-v2-event-driven-pipeline.md`

The v2.x stack was removed in phase 185-45; the code and this document are in the git tag `archive/v2x-ai-stack-2026-10`. Nothing further is kept.

## docs/agents, docs/platform, docs/data, docs/concepts (2026-12-23)

Last present at `204020db2`. They described the v2.x streaming daemons; current homes are `docs/foundation/`, `docs/operations/` and `docs/reference/`. Ideas kept: a monitor that also restarts hides the failures it fixes (the service auditor reports only); liveness is tied to message receipt, not process existence; a bad message is quarantined, not retried in place.
