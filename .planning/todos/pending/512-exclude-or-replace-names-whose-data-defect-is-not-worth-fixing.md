---
objective: O2
status: pending
priority: P3
filed: 2026-10-08
source: owner policy relayed by the research-ledger session (indicagent-6a) on 2026-10-08; owner confirmation in the 185 session pending
---

# Policy: names whose data defect is not worth fixing leave the compute set; the owner allows a better replacement

## Status 2026-12-24

The work is done or overruled: the 14 candidates came from deleted vendor steps and now hold 2026 bars. Closing needs the
exclusion rule (data quality only, written and dated first, dry-run list, one transaction a name, tombstone, never a name
a recorded run used, replacement by rule) moved to a permanent document and the `CLAUDE.md` link repointed, which the
owner must approve. Check NEXN (Alpaca only in canonical) by name first. Open until then.

## What

If a name's data defect is not worth the effort to fix, it is excluded; the owner also allows replacing it with a better name. Guardrails (all consistent with CLAUDE.md):

1. Exclude, never erase. Set `compute_eligible_1d` false with a recorded reason code and date (a D0 label). Keep every raw D1 and IBKR observation (raw market data is permanent). No DROP, no hand-written `instruments` rows, no deactivation. "Delete" means leaves the compute set.
2. The test is data quality only, by a rule written and dated before it is applied: unrecoverable vendor basis (todo 508 names where option 1 cannot give a clean series), zero-volume rule failures (FUBO, LION, RCAT), listing history that cannot be resolved (the ISLAND 8, CLBK). Never exclude on returns, Sharpe or how a name behaved in any screen.
3. Effort rule: a fix that is a rule already built (508 option 1 head rows, the zero-volume rule) is applied, not skipped. Exclude only names that need per-name hand work.
4. Dead or delisted names with a clean series stay in; the test is data quality only.
5. A replacement goes through `docs/foundation/instrument-onboarding-sop.md` with a rule fixed beforehand (next name by liquidity rank in the same SCH classification node), never hand-picked, and enters with no look at its history or returns.

## Orchestrator notes

- Sequencing: this does not delay 189-10 Task 1b. Apply the rule after Task 1b and 185-47 have produced the measured answers (the ISLAND 8 are re-asked in Task 1b, todo 511), because "not worth fixing" must be decided on measured outcomes, not guesses.
- Promotion state moves through the integrity verdict gate (185-41) and UCR/SCH registries, not by hand edits to `instruments`; the plan that implements this must name the single writer and write the rule into an evidence doc before it runs.
- Replacements change the universe after the vintage was looked at; the plan must keep them out of any look-count that already used the old name.

## Done when

A dated rule document exists; each excluded name carries a reason code in its tombstone; the excluded and replacement lists are logged in the 185 summary.

## Proposed amendment 2026-10-08 (relayed by indicagent-6a; NOT accepted, needs the owner's explicit confirmation in the 185 session)

The relayed amendment replaces guardrail 1 (exclude, keep raw data) with archive-then-delete: per excluded name, dump every row from every table that holds it to data/backups/<plan>/ with row count and content hash, restore-prove one name per batch, delete from the hot tables in one transaction per name, and keep a tombstone instruments row (is_active false, reason code, date, plan id, archive path) written through the existing instrument path. Delete only after the rule is applied and the batch list is final, with the dry-run list (name, reason code, row counts per table) printed in the plan summary before the delete step. Names fixable by an existing rule (508 stale heads) stay.

Conflicts to resolve before any of it runs:
- CLAUDE.md states raw market data is permanent ("derived data is cache, raw is permanent") and the instrument SOP says never deactivate a dead name. Deleting raw D1 and IBKR observations contradicts both; the owner must amend those rules in CLAUDE.md first (or state a scoped exception), otherwise the pre-commit and review gates will treat the delete as a violation.
- The tombstone needs `is_active false`, which the SOP forbids for dead names; the exception must be written into the SOP with its reason-code vocabulary (CVR namespace, not free text).
- Point-in-time and lineage queries: a deleted name's rows leave the PIT universe snapshots only if snapshots were built from hot tables; snapshots already taken (research looks counted at the vintage) keep their hash, so a delete after a counted look changes reproducibility (determinism invariant: bit-exact from snapshot hash). Names that any recorded research run used must not be deleted, only excluded.
- Reversibility: the archive restore proof must precede the first delete, and the delete step must be a single writer with a dry run, like ops_source_policy.py.
- Recommendation: start with exclude-only (guardrail 1 as first sent). Revisit deletion only if exclusion measurably costs disk or confuses a gate; the data volume (a few hundred names at most) does not justify breaking the raw-permanence rule.

## Second proposed variant 2026-10-08 (relayed by indicagent-6a; NOT accepted, needs the owner's explicit confirmation in the 185 session)

Delete a rule-excluded name's bar data and everything derived (D1 raw, observations, D2 canonical, lineage, features, ctx, caches) with NO archive dump and NO restore proof; keep only the tombstone instruments row (is_active false, reason code, date, plan id) and per-table deleted row counts in the plan summary. Dry-run list first, one transaction per name, effort rule unchanged.

This removes the only recovery path from the previous variant; every conflict listed above still applies, plus: an unarchived delete of raw observations cannot be undone if the exclusion rule is later found wrong (a rule bug would permanently lose data). If the owner confirms deletion, the minimum safeguard this session will require is the cheap one: a per-name row-count and content-hash manifest plus a pg_dump of the name's rows kept for the same 30 days as the 185-45 archive (a few MB), because a rule written before it is applied can still be wrong. Owner may decline that safeguard explicitly.

## Owner decision 2026-10-08, stated directly in the 185 session (supersedes both proposed variants above)

Junk symbols (no depth, not useful, failing the written data-quality rule) carry no useful information: delete their bar data and everything derived from it (D1 raw, observations, D2 canonical, lineage, features, ctx, caches, partial compute). Keep the instrument information and metadata, plus a tombstone (is_active false, reason code, date, plan id) and the per-table deleted row counts in the plan summary, so the SOP cannot re-onboard the name unseen. Reason: old junk data for avoided instruments is clutter in a clean data layer. No archive dump required. Still required: the rule written and dated before it is applied, never on returns, the dry-run list (name, reason code, row counts per table) before the delete, one transaction per name, the effort rule (fix by existing rules where cheap, 508 stale heads stay), and no name used by a recorded research run (reproducibility). CLAUDE.md Data line carries the scoped exception. Applied after Task 1b and 185-47.

## Candidates from plan 185-49 (todo 508), 2026-10-08

14 names that the 508 policy left undecided, with no row; each needs per-name hand work under this
todo's rule (reasons in docs/research/stale-tradier-heads-policy.md, "Name sets" and "H2 checked
exactly"): BNY, CF, CPAY, MGM, WELL (IBKR steps inside the run), DOV (IBKR steps on 2014-03-03 and
the run ends on one bad Tradier print), EWS (head basis 10.42 bp against 10), EWT, ELE, LION, W,
KDP (the 185-37 rule leaves the run undecided), PATK (Tradier steps inside the run), NEXN (IBKR
interior removals, day-to-day vendor noise). All but BNY block D7's vendor_basis_run.

## Record: written data-quality deletes applied

- 2026-10-15, migration 488 (phase 191 plan 10, owner request 2026-10-15): IBKR 4h series.
  Rule written the same day before it was applied: 4h is no timeframe of the data layer's end
  state, and nothing fetches, derives or reads these rows. Not a name exclusion: LLY and MSFT
  stay active; only the 4h series goes. Deleted row counts: ohlcv_raw 2,184 (LLY 432, MSFT
  1,752; 2023-08-08 to 2026-08-06), market_data_ohlcv 2,184 (equal to raw on every key),
  ohlcv_coverage 2; bar_source_policy 4h row closed (valid_to 2026-10-15). Every raw value was
  logged to ohlcv_revision first (origin raw, 2 ohlcv_load rows, caller dq-delete-191-10).

## Rule for the step 7 residue, written 2026-11-14 before it is applied (lead, owner restatement 2026-11-14: single securities are not worth the effort)

Source: `logs/massive_step7/a11_amend_20261114_v2/coverage_remaining_by_name.csv`, the names the amended identity witness cannot place: BWXT (BWC, 11 sessions), EXP (CXP, 12), HWM (ARNC, 10), RGA (RGA.A, 51, ambiguous), SPXC (SPW, 10), UHAL (UHAEQ and UHALQ, 130), USAU (DRAM, 242 1d, 1,601 5m) and PIPR (PJC, 4,028 1d sessions and 230,022 5m rows, Massive holds no record of PJC).

1. Test (data quality only, never returns): the unplaced share of the name's Massive-era sessions, from the same file. Above 10 percent the name is excluded under this todo; at or below 10 percent it stays, its unplaced sessions are a counted gap row and disclosed in the B4 card, and no further identity work is spent on it. The 10 percent line is fixed here before the shares are computed and changes only by a dated amendment.
2. Expected outcome (shares measured in the dry-run list, not asserted here): PIPR is far above the line; the other seven are days to one year of gap and stay.
3. An excluded name is handled as the scoped exception in CLAUDE.md says: dry-run list first, per-name row-count and content-hash manifest, one transaction per name, tombstone (is_active false, reason code `identity_unresolved`, date, this todo), no name that any recorded research run used is deleted (excluded only). The delete runs after B4 and before the step 7 rebuild, so the one-pass rebuild never computes it.
4. Replacement: by the stage 2 universe rule (todo 609, point-in-time liquidity rank in the same classification node), never hand-picked, entering with no look at history or returns.

Amendment 2026-11-14 (lead, owner: no one cares about these names, remove them if they are missing data). Supersedes items 1 and 2 above: the 10 percent line is deleted (Musk step 2), because it only guards eight names nobody wants. All eight (BWXT, EXP, HWM, PIPR, RGA, SPXC, UHAL, USAU) leave the compute set with reason code `identity_unresolved`. The mechanism is exclusion (`compute_eligible` and `compute_eligible_1d` false, tombstone fields written through the one registry writer the implementing step names), not deletion: the raw rows are 20 years of good data for these names, disk is at 13 percent, and a delete adds a manifest, a transaction per name and an irreversible step for no gain. The delete variant of item 3 stays available if the owner asks for it. Done before the rebuild (after B4), so the one-pass rebuild never computes them; replacement by the 609 rule as in item 4.

## Status 2026-11-24 (lead ruling, ledger 2026-11-24f)

The eight `identity_unresolved` names (BWXT, EXP, HWM, PIPR, RGA, SPXC, UHAL, USAU) stay in the 1d compute set: the amendment's premise was an IBKR identity gap and Massive now serves them. Tombstone status read from the database 2026-11-24: none written, by decision. All eight are `is_active` true, `compute_eligible` false (5m excluded) and `compute_eligible_1d` true, and all eight are in `universe_membership`; there is no `identity_unresolved` code in `controlled_vocabulary` and no reason column on `instruments`. Disclosed with the corpus run.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-10-08, owner policy relayed (confirmation pending). Names whose data defect needs per-name hand work leave the compute set with a reason code and date; raw data stays; replacement only by a pre-fixed liquidity-rank rule through the onboarding SOP. Disclose in D0's survivorship bound.
