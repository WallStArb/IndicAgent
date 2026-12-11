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

## Landing steps (prepared 2026-12-11; do not run before the scope-all pin)

Source: `wip/8a-754-r1209` (86b896011), migration 667 (APR only, no table rewrite, no VACUUM). 667 is a free number on main and every wip branch as of 2026-12-11 (the todo file 667-ic-measure-time-chunk is a different artifact). Live state read 2026-12-11: `alpha.regime.coverage_auditor.known_exceptions` is version 4, 11 entries (BIL, EMLC, ETHA, IBIT, VIXY, SSB, VSTS expire 2026-12-29; CHYM, CRWV, ECG, JBS expire 2027-06-30), which is the exact list the migration guards on.

1. Land the migration file and its contract test (`tests/unit/test_regime_coverage_exceptions_754_migration_contract.py`) on main in one commit; run the contract test and `tools/check_glossary.py`.
2. Apply it live in the same step as the commit (migrations applied live are committed in the same breath): `PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -v ON_ERROR_STOP=1 -f production/migrations/667_regime_coverage_exceptions_754.sql`. It refuses unless the list holds exactly the 11 entries and none of the 32 symbols, and is a no-op when already applied.
3. Verify the state: version 5, 38 entries, no BIL, EMLC, ETHA, IBIT or VIXY, and `config_history` has one row `changed_by = 'migration_667'`:
   `select version, jsonb_array_length(config_value::jsonb) from config_state where config_key='alpha.regime.coverage_auditor.known_exceptions';`
4. Run the auditor once: `.venv/bin/python services/regime_coverage_auditor.py; echo exit=$?`. It must exit 0 (it fails only on an unregistered gap or an expired exception; stale entries warn). Read `logs/regime_coverage_auditor.log` for `gap_found` and `stale_exception`. A name outside the 32 that is a new gap means a new listing arrived since 2026-12-09: diagnose it with the sweep and extend the list in a follow-up migration, not by editing this one.
5. Expiry renewal, due before the 2026-12-30 run (the job fails when `expires` is before today): after the migration 12 entries expire 2026-12-29 (SSB, VSTS and the 10 class d new listings). If the 186-26 rebuild has landed and they now carry labels, remove them (the auditor logs them as stale); otherwise renew with a fresh sweep diagnosis and a new review date in a follow-up migration (APR write with `changed_by` and reason). The 22 class a and ARTV and MBX entries expire 2027-06-30.
6. Rollback: restore version 4 through `ConfigService.set` with the 11-entry list from `config_history` (version 4), recording the reason; the auditor then fails again on the 32 gaps, which is its correct state.
