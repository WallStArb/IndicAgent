# Draft ledger entry: the scope-all data gate disclosure (class A, B, C)

Status: draft by indicagent-ef for the lead, 2026-12-09. The lead writes the final entry at landing and deletes this file. Nothing here is in the ledger yet. Numbers are from the scope-all gate re-run at origin/main 64a18259d, horizon 2026-12-01, read-only (the 12-08 line reproduces exactly).

Append to `docs/plans/methodology-change-ledger.md` (id 2026-12-09a is a placeholder for the next free id):

---

## 2026-12-09a: the scope-all data gate holds three disclosed classes (204 failing name-years, 11 names without a proven start); gate passes with none failing (lead record, owner veto reserved)

Finding. The scope-all gate on run dd6898ae (recheck PASS 2026-12-08T17:21Z) reads FAIL: failing name-years 204, names without a proven start 11, held 23, residual 1d 35, members before their proven start 36, 5m-term not gating 0. It is a coverage gate (missing sessions per name-year), so the 2026-11-20 materiality rule applies as missing share of judged sessions, which term failed, and whether the compute reads the year. No failing cell is split-shaped or wrong-scale.

Ruling. All three classes are disclosed, not repaired, and no look is charged.

- Class A, 196 name-years of 32 identity-gap names, 2003 to 2015, each a whole tier_5m year with no 5m (46,859 sessions, all 5m-missing; one of the 196 also misses a 1d bar). The 5m symbol policy gives these names Alpaca from 2016-01-04 and Massive 5m does not serve them (ledger 2026-12-03d, gap ruling 2026-11-13). Held through `infra.corpus_rerun.data_gate.held_name_years` by migration 651 (`wip/held-name-years-651`, e1d4e44e8), which lists all 196 with their evidence. Their 5m data stays NaN.
- Class B, 8 name-years with 3 to 5 isolated zero-bar sessions out of 251 to 253 judged (1.2 to 2.0 percent; 29 missing sessions of 1,970), the same sessions on the 1d and 5m term: ERIC 2006 (5), MDRX 2008 (5), EFOR 2026 (4 of 209), OPK 2018 (4), BRCD 2007 (3), FLG 2024 (3), GSK 2022 (3), SCHW 2005 (3). Held through `held_name_years` by the 651 extension (indicagent-8a), evidence naming this entry. The 1d value for a missing session stays NaN (no_fill).
- Class C, 11 names without a proven start: ACQR, CEP, DKA, ENGN, GGOV, KWT, PACQ~1726293, PRE, RRF, STNL, WTRE. Their `universe_membership` spans are 1 to 3 month-ends except CEP (2007-02-28 to 2008-09-30), RRF (2015-04-30 to 2017-03-31) and PRE (2003-12-31 to 2022-12-30). The compute starts a name at its proven start, so a name without one reads no session. Held through `infra.corpus_rerun.data_gate.held_names` (the 2026-11-21g mechanism), one `{symbol, evidence}` entry each. PRE: <PENDING indicagent-8a's check of why PRE has no proven start; if it holds readable bars, PRE is a defect to fix, not a hold, and this paragraph is rewritten>.
- Unchanged and already disclosed: 23 held name-years (migrations 607 and 610, 4,288 sessions), 35 residual 1d name-years (132 missing sessions, each under the 5 percent constant), 36 members before their proven start.

Materiality (2026-11-20 rule). Estimates, not measurements: 1,042,561 member-months over 12 is about 86.9k name-years, so the 204 failing name-years are about 0.23 percent of the panel and class B is about 0.009 percent. Class A touches only the 5m term and only years before the Alpaca era. Cost of a repair: class A needs a 5m source Massive does not serve for 32 names; class B is a per-session vendor refetch of 29 sessions; neither can move a counted statistic beyond the one-observation scale the rule says to disclose.

Change. The `held_name_years` list gains the class B entries (the 651 extension; version 3 to 4 if 651 has bumped it) and `held_names` gains the class C entries; both keys are in `APR_KEYS` and join the `apr_hash` of every run created after the migration. No code changes.

Effect on the count. None: no feature value, target or statistic changes. The gate verdict is the only output that moves: expected PASS with 0 failing name-years and 0 names without a proven start. Check by re-running the scope-all gate after the migration applies and before `--new-run`; any other count is a stop.
