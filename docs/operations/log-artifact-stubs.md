# Log artifact stubs (2026-12-05)

Disposition records for log directories cleared under the owner's cleanup rule (2026-12-05: stub
then delete what the future state does not need). Deletions are executed by the backup lane
(indicagent-68), gated on the lead's go; this file is the surviving record. Each stub names what
the artifacts were, where the conclusion is recorded, and the commits whose bodies carry the
reasoning. Sizes and dates are measured at stubbing time.

## logs/massive_step7 (620 MB, 435 files, files dated 2026-11-13 to 11-21)

The Massive step 7 evidence tree: the section 8a admission records and their reviews, the A11
amendments, the D-series day-file dispositions, per-part run logs and sha256 manifests for the
canonical rebuild (Massive to the pinned seam 2026-11-16, then Alpaca; no IBKR).

- Conclusion: ledger E22 (the IBKR raw deletion at or after 2003-09-10, the 672,245 earlier rows
  retained) and the canonical-truth-registry transition recorded 2026-11-16; the procedure lives
  in `docs/operations/massive-step7-runbook.md`.
- Reasoning commits: the `docs(step7)` D-series of 2026-11-16 (`ade3d79d8`, `499ceb906`,
  `4a30d7865`) and `0b5af0466` (2026-11-27), which recorded todo 621's compression plan (a
  summary card plus sha256 files). That plan is superseded (lead ruling 2026-12-05, todo 621
  closed on it): this stub is the disposition record, and any deletion follows the owner's
  stub-then-delete rule through the backup lane, gated on the lead's go, respecting the
  runbook's references to the `unexplained_20261114` CSVs.

## logs/stage2_p1_map_20261121 (68 MB, 10 files, 2026-11-21)

The stage 2 P1 placement build's run logs: the scratch identity-map build, rehearsal and install
outputs (build.out/err, exit and end markers) for placement rule P1 (spans on existing equity
instruments; spanless names restricted to equities), preregistration amendment 2026-11-21b.

- Conclusion: the completed todo 609 ("Status 2026-11-21: placement P1 built, scratch map
  reviewed, install next") and STATE's stage 2 record (the s5 rebuild and re-pin done;
  membership 1,042,561 rows over 12,857 securities; `CLOSED_LIST_CANDIDATES_SHA256` af96da67,
  22be5378a).
- Reasoning commit: `1309c2cd8` (2026-11-21: the P1 placement rule, install and rollback).

## logs/split_audit_646 (48 MB, 22 files, 2026-11-19)

Run logs of the Massive split audit over the stage 2 members (per-group counts, tier-first
proposals, outside_span attributions for reused tickers) and the sweep gate runs beside it.

- Conclusion: the audit's outcome is in STATE's data-quality line (31 market split rows, 17
  dispositions and two bad bars; the disclosure and the open lists in the completed todo 629),
  with the applied split rows recorded in `corporate_action`.
- Reasoning commits: `e059ee9b7`, `0ace5aa04` and `76f783234` (2026-11-19: the audit's
  attribution and scope) and `6119545af` (2026-11-20: corrections, the member audit with 11,163
  proven starts and 0 findings).

## logs/split_audit_646_clip (46 MB, 12 files, 2026-11-19)

The clipped-variant rerun of the 646 split audit; its conclusions share the todo 629 record
above.

## logs/sweep_strict_members_20261120b and logs/sweep_strict_members_20261120c (4.5 MB and 4.1 MB, 2026-11-20)

The strict A3 sweep over all members, runs b and c: per-class unresolved break lists (4,086
unresolved by class at triage), scoped remainders and row exports that fed the pre-reset runs.

- Conclusion: ledger 2026-12-03b deleted the counted looks these runs fed; archived copies are
  under `logs/archive/reset-2026-12-03/`. The scope and materiality rulings are the ledger
  entries of 2026-11-20 (strict sweep scope by timeframe; the owner's gates-by-materiality rule).
- Reasoning commits: `c29dffc7e` (2026-11-20: the triage, four proposed reference-row
  corrections, nothing applied), `720ef6e4e` (the scope ruling) and `eb6517c1c` (the owner's
  materiality rule).

## logs/ scratch sweep (2026-12-15; about 5 MB at the repo log root, 16 MB under logs/lead)

Run output of the pre-reset campaign and of the 2026-12-10 to 12-12 lanes, removed under the owner's cleanup rule
(2026-12-05). Everything younger than 2026-12-10 at the root, anything under 2026-12-12 in `logs/lead/` that a tracked
file or the handoff names, `logs/archive/` (the 1,896 replaced looks and the reset dumps), `logs/research`,
`logs/harness`, `logs/gate`, `logs/guarded_run` and the rotating service logs stay.

- Root: the e17_* family and seasonality run directories (2026-11-17 to 11-24), f3_a2 and f3_lone_bar_corrections,
  selection_gate_* and feature_column_screen_* captures (newest screen kept), member_verdicts_1d_* outputs before
  2026-12-10, ic_sweep_dry_*, pilot_compute_gate_*, massive_capture/catchup/mirror_check/final/verify/tape_slice scripts
  and status files, empty corpus_pilot_* and corpus_stage_* outputs, and the older scratch directories (gate_66,
  647_universe, reused_ticker_scan_624, delta_missed_splits). Conclusions: the ledger entries that cite them
  (2026-11-17 to 12-03; counted looks deleted by 2026-12-03b) and the Massive stubs above. The ledger's path
  references to these names are historical and no longer resolve.
- `logs/lead/`: 236 entries dated 2026-11-29 to 2026-12-11 that no tracked file names: waiter and chain scripts,
  year-by-year compare and load outputs (2003 to 2026), dry-run and plan-only outputs, install before/after captures
  (707), the 2026-12-03 chain and ic_block review scratch. Their conclusions live in `handoff-current.md`, STATE and the
  ledger.
