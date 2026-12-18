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

## Diagnosis 2026-12-14 (supersedes the scope above and the 2026-12-09 migration 667 draft, deleted with its branches)

Measured read-only on the writer's own series (proven start, then 12-01 horizon and 12-11): stored volatility label
counts reproduce to the row, so the writer is sound. 38 gaps:

- 27 too short (23 of the 32 listed above, plus CHYM, CRWV, ECG, JBS): derived by the auditor, never listed.
- 8 degenerate fits with no data defect found (ARTV, BTSG, EU, HUT, MBX, VIK, VLTO, VSTS): migration 681,
  each with an expiry at the next refit segment plus a rebuild.
- KDP: a kernel-input defect, todo 783. `dividend_events` records 103.75 on a 123.66 prior close for
  2018-07-10 (IBKR and Yahoo); the regime kernel reads price returns, so it sees -1.72 and 9 of 9 trend segments are
  degenerate. With that one return neutralised 5 of 9 label. Any name with a large special dividend is exposed.
  ARTV and EU also recover when their large moves are neutralised, but holders took those as returns (inferred from
  volume, not witnessed), so they are excused and KDP is not.
- SW: Alpaca bars before 2024-07-08 belong to other issuers (todo 624); 0 of 9 segments, 8 of 9 from 2016-05-16.
  Every SW feature before 2024-07-08 is affected, not only the regime.
- SSB: proven start 2004-02-05 admits the structured note before 2004-03-09 (todo 624); 0 of 21 segments, 21 of 21
  from 2004-03-09 (5,176 rows). Its old exception (class d, rebuild pending) was wrong.

The coverage sweep script ignores the proven start, which is how SSB was misread; SSB, NESR and NIQ classify
differently with it. UPB is derived today and turns into a degenerate fit at the next rebuild, so it will go red
then and need a fresh diagnosis.

Remaining: independent review, land code and apply migration 681 together after the scope-all pin, then KDP, SW and
SSB fixes (the auditor stays red on those three until then); give the sweep script the proven-start floor.


## Measured 2026-12-17 (service logs 12-13 to 12-16)

- Not a lock or a timeout. Each failing run completes (`regime_coverage_auditor.complete`, 55, 73 and 79 s, the scan of a
  populated `feature_vectors`) and exits 1 on `gap_found`. No error or timeout line. The shared fire time with
  bar-reconciliation-audit is not involved.
- 12-13 and 12-14 failed on the 32 unregistered names above. 12-16, the first audit after migration 681 and the rebuild,
  fails on exactly KDP (783), SSB and SW (624), with 27 short-history names derived and 8 excepted.
- 12-15 passed without auditing anything: status `empty_table`, 0.18 s, `feature_vectors` held no rows. The 1 s passes of
  12-10 to 12-12 have the same duration; their logs are rotated away, so that they were also empty is inferred.
- So the unit stays red every night the table is populated until 783 and the SW and SSB fixes in 624 land; a green night
  is no evidence that any of the three is fixed.
