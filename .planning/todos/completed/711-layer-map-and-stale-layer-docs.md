---
status: completed
objective: O3
priority: P3
filed: 2026-11-30
source: owner request in session indicagent-72 (a feature map and vocabulary for each layer); lead indicagent-e6 assigned the number
---

# Layer map, and the stale layer docs it replaces

## Done in the filing commit

- `docs/foundation/layer-map.md`: one section per v3.5 layer (reference, capture, canonical, universe, feature, measure, research, book/forward/capital, platform) with every table the migrations create, its writer module and notes. `tests/unit/test_layer_map.py` fails when a migration adds a table the page does not place, or a table sits in two layers (mutation-checked both ways).
- Deleted 11 docs that described deleted systems (AlphaEngine and the ensemble chain, the v2.x signal ledger, plugins, swarm, the retired Stage 0-4 layer doc), with their ideas kept in `docs/archive/2026-11-30-retired-concept-docs.md`; every live link repointed. The glossary and dangling-reference baselines shrank; the glossary ratchet is 141.

## Left (each a small, separate landing)

1. DONE 2026-12-01 (live part in `docs/foundation/ic-measurement-methodology.md`, rest stubbed in `docs/archive/2026-12-01-alphaengine-methodology.md`). Split `docs/intelligence/intelligence-alphaengine-methodology.md`. Its forward-return, rank-normalization, IC-estimation and shrinkage sections still describe `ic_measure`; its ensemble-weighting, emission and decay sections describe deleted code. Check each kept rule against `src/intelligence/measure/` and `services/ic_measure.py` before keeping it (a methodology doc that disagrees with the code is a silent wrong answer), move the live part to `docs/foundation/ic-measurement-methodology.md`, and stub the rest.
2. DONE 2026-12-01. Remove the IBKR-as-source text from `docs/data/data-provider.md` (22 mentions), `docs/data/data-foundation.md`, `docs/data/data-pipeline.md` and `docs/architecture/architecture-dag-topology.md`; IBKR survives only as the raw vendor label (CLAUDE.md, IBKR removed).
3. DONE at the batch 723 landing (migration 642, ruled 2026-12-01, held until then; applied live in the landing runbook's step 4 after 640, 641, 648 and 649). Rulings per table, each judged against "derived data is cache, raw and conclusions are permanent": `system_events` (0 rows, no reader or writer, no dependent object) is dropped by 642. `macro_features` (5,977 derived FTQ and yield-curve rows, 1m, from 2026-06-10; its compute is deleted, so not rebuildable) and `shadow_registry` (36 enrolment records of the deleted v2.x plugins; `tests/unit/tools/test_forward_span_guard.py` lists it) stay as retained history. `borrow_availability_snapshots` (15,315 point-in-time `vendor = 'ibkr'` shortable-share rows) is raw capture and stays. `concept_annotation` (4 conclusion records on concepts, foreign key to `concept_registry`, covered by the UCR tests) stays. `universe_membership_pre605` (858,454 rows, 57 MB) and `universe_membership_build_pre605` (278) stay: they are the pre-rebuild build, with a verified dump at `data/backups/stage2-membership-pre605-20261121/` (the runbook says -20261120; `counts.txt` reads 858454|278, matching), so they wait only for the stage 2 rebuild's rollback window to close, then drop (57 MB, no urgency). RULED 2026-12-01 (lead): the window closes when the first counted 1d sweep record ends (after that every counted result rests on the new membership and a rollback to the old one has no consumer). The drop is migration 650 (written as 644 on `wip/711-644`, renumbered at the batch 723 landing because main took 644 for the held verdicts BIL, SHV and PCVX), HELD with 640 to 642 and not applied: it locks both copies, aborts unless they hold the dumped 858454 and 278 rows, then drops both; apply after 642 and only once the record has ended. The dump is then the only copy of the old build: it is also on ubuntu2 at `/home/bg/backups/indicagent/stage2-membership-pre605-20261121/` (sha256 verified 2026-12-01). It holds the source tables, not the `_pre605` copies, so restore to a scratch database only (a `pg_restore --clean` into `indicagent` would drop the live membership). The old text: Decide the tables the layer map marks "no writer" with no reader: `macro_features` (5,977 rows), `borrow_availability_snapshots` (15,315), `shadow_registry` (36), `system_events` (0), `concept_annotation` (4), and the migration 605 copies `universe_membership_pre605` (858,454) and `universe_membership_build_pre605` (278). Dropping one is a migration: summary card first if it holds signal-bearing data (derived data is cache; raw is permanent).
4. DONE 2026-12-01 (`production/dag_manifest.yaml`, loaded by `src/core/dag_manifest.py`; the auditor's `_DAG_ORDER` and `_AGENT_ID_TO_UNIT` derive from it, identical to the old dicts; the census and the base-class compliance test read it; table inputs and outputs per node stay in the layer map, not the manifest). The old text: `_DAG_ORDER` in `services/service_auditor.py` still names dormant streaming units and IBKR-era comments; it becomes the DAG manifest of the unified design section 3.2, not a hand edit.

Related: todo 568 (the owner's 2026-10-30 docs cleanup) holds the earlier condense rules; item 2 follows them.

Status 2026-12-03 (indicagent-61 for lead e2): items 1, 2 and 4 re-checked on main. The data and DAG docs name IBKR only as removed or as a raw label, the old methodology doc is gone, and the dangling-reference and layer-map tests pass. Only item 3 is left: 642 (stage 3) and 650 (stage 5) are in the batch 723 stack, `wip/landing-723` d20d626fe, and the todo closes at that landing.

## Gates

Docs items: `tests/unit/test_no_dangling_references.py`, `tests/unit/test_layer_map.py`, the glossary check as CI runs it. Item 3 is a migration: the substantive-code gate.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-11-30, P3 (owner via indicagent-72): the layer map and its test landed with 11 stale layer docs deleted; items 1, 2 and 4 are done (IC methodology split, IBKR text, the DAG manifest) and item 3 is ruled: migration 642 (drop the empty `system_events`) is held on `wip/711-642` and lands with the re-pin batch (todo 723), the other no-writer tables are kept.

## Closed 2026-12-12

Item 3 done: migration 642 applied and `to_regclass('system_events')` is NULL (detritus audit, lead ruling).
