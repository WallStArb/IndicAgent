---
objective: O1
gate: "the intraday record is written (todo 584) and its coverage failures are diagnosed"
priority: P1
filed: 2026-10-30
source: owner 2026-10-30 ("yes reset it after the rebuild")
---

# Reset the concept layer after the corpus rerun

The 306 `active` features in `concept_registry` were admitted by 590 `concept_evaluation` rows from
2026-09-24, on the old feature corpus and incomplete data. The owner voided every earlier test result
(migration 544 reset the research ledger) and wants this layer reset too, after the rebuild, not during it:
`feature_factory` reads concept statuses, so changing them mid-rebuild could change which features are
computed.

## Trigger

The corpus rerun at the current pin reaches feature_complete (the 186-26 rebuild was discarded, migration 569, and the rerun replaced it). The data lane gives the go; the reset itself is owner-approved here.

## Do

1. Back up first: `pg_dump -Fc` of `concept_registry`, `concept_evaluation`, `concept_gate`,
   `concept_transition_log`, `concept_recipe`, `concept_parent`, `concept_annotation` into
   `data/backups/reset-<date>/`.
2. Demote the 306 `active` features (and any `shadow_only`) to `candidate` through
   `ConceptRegistryService` only (it is the sole writer of a status; no direct UPDATE), with a reason naming
   this todo, so `concept_transition_log` records it. Clear `concept_gate` counters for them.
3. Decide with the data lane whether `feature_factory` must keep computing the full column set for the
   rebuilt `feature_vectors` regardless of status (the rebuild is a fact table; statuses govern which
   features are measured and trusted, which is the point of resetting them). Verify by reading
   `feature_factory.py` and `services/feature_lifecycle.py` before the demotion; do not assume.
4. `concept_evaluation` rows from 2026-09-24: delete with the same append-only-guard care as migration 544
   (check the table's triggers first; one migration, backup, guard re-enabled in the same transaction).
5. Re-earn `active` on clean data only, through the normal evaluation, after the restart conditions in
   `.planning/STATE.md`.

## Done when

No concept is `active` on evidence from before the rebuild; `concept_transition_log` shows the demotion;
a fresh evaluation run on clean features is what promotes anything next.


## Build-ahead 2026-12-04 (indicagent-61 for lead e2; nothing written until the lead rules)

Measured 2026-12-04: `concept_registry` feature rows are 288 active, 17 candidate, 20 deprecated. `concept_evaluation` holds 590 rows, all `evidence_kind = 'feature_ic'`, all dated 2026-09-24, all `evaluated_status = 'active'`. The table has no trigger and no rule, so migration 544's guard handling is not needed.

Musk step 1 on step 2 ("demote the 306 active to candidate"). Since phase 186 plan 09 (D-30, design 11), a feature's status means data quality, not evidence: `services/feature_lifecycle.py` writes one `data_quality` evaluation per governed feature per window and moves a concept only between `active` and `shadow_only` (`data_quality_fail`, `data_quality_restored`). Nothing promotes `candidate` to `active` except a per-concept operator override with an FDR attestation. So step 2 would strand all 288 features as candidates with no automated way back, which is the opposite of step 5. No compute, measure or recorder path reads a feature's status (`feature_factory` computes the kernel registry; `ic_sweep_recorder` reads concept rows by domain only), so the reset changes the record and not what any run computes.

Scope, replacing steps 2 to 5 (accepted by lead e2, 2026-12-04):
1. Back up the seven tables (step 1, unchanged).
2. Migration 653 (`production/migrations/653_concept_evaluation_pre_rebuild_reset.sql`) deletes the 590 pre-rebuild `feature_ic` rows. Its DO block refuses unless they are exactly those rows, and a rerun is a no-op. A dry run inside a rolled-back transaction on 2026-12-04 deleted 590 and left the live count at 590.
3. `feature_lifecycle` runs on the rebuilt corpus at two windows, the earlier first, so a feature failing both is demoted at once (`feature.lifecycle.demotion_min_consecutive` = 2; lookback 90 days; both windows end at or before `alpha.validation.oos_start`). On 2026-12-04, only 1d rows exist in those windows, so this judges the rebuilt 1d corpus; the intraday tfs are judged on the lifecycle's next run after the scope-all feature_complete.
4. Done when: no feature is `active` on an evaluation from before the rebuild (every governed feature's evidence is a `data_quality` row on the rebuilt corpus), and `concept_transition_log` shows any demotion the windows produced.

Slot (lead e2, 2026-12-04): at the B2 landing, right after B2's migrations are applied (641 first, then 640, 642, 648, 649, 651), so the numbers apply in order; the block is in `logs/lead/landing-runbook-batch-723.md`'s post-push list, gated on the `pg_restore --list` check. Step 3 aggregates `feature_vectors` over 90 days of 1d rows, a database read the heavy-slot rule covers. Migration 653 lands on main in the same breath as its apply (CLAUDE.md); todo 733 keeps 652 (lead ruling); `tools/gate.py` checks the number.

Commands at the slot, from the main checkout:

```
D=data/backups/reset-$(date -u +%Y%m%d) && mkdir -p "$D"
PGPASSWORD=postgres pg_dump -h localhost -U postgres -d indicagent -Fc \
  -t concept_registry -t concept_evaluation -t concept_gate -t concept_transition_log \
  -t concept_recipe -t concept_parent -t concept_annotation -f "$D/concept_layer.dump"
pg_restore --list "$D/concept_layer.dump" | grep -c 'TABLE DATA'        # 7
PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -v ON_ERROR_STOP=1 \
  -f production/migrations/653_concept_evaluation_pre_rebuild_reset.sql
.venv/bin/python services/feature_lifecycle.py --training-window-end 2025-09-25T05:15:00+00:00
.venv/bin/python services/feature_lifecycle.py --training-window-end 2025-12-24T05:15:00+00:00
PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -Atc \
  "select evidence_kind, evaluated_status, count(*) from concept_evaluation group by 1, 2; \
   select status, count(*) from concept_registry where domain = 'feature' group by 1"
```

2026-12-14 lead ruling (owner veto reserved): do not apply yet. A real run today moves 127 of 288 active features to
`shadow_only` on 1d-only windows, 26 of them intraday, volume-profile and cross-timeframe columns that 1d rows cannot
populate. Run it after the intraday record, with the 101 coverage failures diagnosed first. `feature_lifecycle --dry-run`
does not show this (window 2 does not see window 1). Prep: `logs/lead/571-apply-prep-1214.md`.
