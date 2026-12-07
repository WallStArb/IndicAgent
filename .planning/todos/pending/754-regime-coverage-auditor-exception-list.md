---
objective: O1
status: pending
priority: P3
filed: 2026-12-07
source: indicagent-f4 read-only check for lead indicagent-1f, 2026-12-07
claimable: false
claimable_after: the pin of the scope-all run (no APR edit before it)
---

# The regime coverage auditor is red until its exception list is current

## What

`indicagent-regime-coverage-auditor.service` is not crashing: `services/regime_coverage_auditor.py` exits 1 on status `gap_found` (log `logs/regime_coverage_auditor.log`, 2026-12-07 06:01Z, 63 s). It has failed this way on 12-02, 12-05, 12-06 and 12-07. Two findings:

1. 32 new listings have `feature_vectors.regime` 100% NULL and no APR exception: ARTV, AUGO, BMNR, BTSG, CBC, CMDB, CRCL, ELE, EU, FIG, FIGR, GLIBA, HUT, KDP, MBX, NESR, NIQ, PRMB, Q, RAL, SARO, SNDK, SOLS, STUB, SW, TTAM, UPB, VIK, VLTO, VOYG, WSHP, XZO. They sit outside the load universe. Diagnose each with `scripts/infrastructure/features_regime_kernel_coverage_sweep.py`, then register an exception with its reason.
2. Five exceptions are stale: BIL, EMLC, ETHA, IBIT and VIXY now have regime labels, and the auditor says to remove their entries from APR.

## Scope

Run the sweep on the 32, register the exceptions and remove the five stale entries through `ConfigService` (each write recorded in `config_history`), then confirm the next 01:00Z run reports a clean status. Not on the path to a counted test.

## Gates

No APR edit before the scope-all pin. After the edit, one auditor run exits 0.
