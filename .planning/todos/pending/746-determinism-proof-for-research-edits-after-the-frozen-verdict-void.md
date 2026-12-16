---
objective: O1
status: pending
priority: P1
filed: 2026-12-05
source: owner 2026-12-05 via indicagent-68 (the old frozen verdicts are no longer valid; logs/phase179 and logs/phase181 deleted); lead indicagent-45 ruling 2026-12-05 (file it; the decision is due at family 1's landing)
claimable: false
---

# The determinism proof for research edits after the frozen-verdict void

## What

`repro_frozen` replays frozen artifacts from `logs/phase179` and `logs/phase181`, which the owner
ruled invalid and indicagent-68 deleted on 2026-12-05 (about 1.5 GB; `logs/archive`, the git
archive tags and `data/` untouched). The Done-Coding SOP's frozen-verdict gate is therefore
vacuous: an edit under `src/intelligence/research/` or `src/intelligence/statistics/` cannot prove
bit-identical behaviour against a frozen verdict. `tools/gate.py` failing loudly on any research
or statistics edit until a replacement exists is correct posture, not a defect in the gate.

## Scope

- [ ] Rule the replacement mechanism. Candidates compared in
      `docs/plans/2026-12-05-determinism-proof-after-the-frozen-verdict-void.md` (the
      recommendation there: capture first, rebuild to verify):
      - a fresh frozen-capture mode: capture a frozen run on a quiet tree, then replay it after
        edits (`repro_frozen` has no capture mode today);
      - the sample-equality rebuild method of the 2026-12-03 sweep re-check: rebuild sampled
        blocks on the recorded session and compare digests
        (`scripts/research/determinism/ic_sweep_recheck.py`).
- [ ] The chosen mechanism's first capture runs off the heavy slot, in a window the lead names.
- [ ] The methodology-change-ledger entry, owner-confirmed in the lead's session.

## Boundaries

CLAUDE.md's `repro_frozen` SOP line stays until the owner rules on the replacement. The decision
is due at family 1's landing (queue family 1, short interest: todo 736 lands after the intraday
stage's compute and carries a methodology-change entry), the first research edit that needs the
proof.

## Done when

A research edit lands with the replacement proof recorded, and the ledger entry is owner-confirmed.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-12-05, P1 (lead ruling). The owner voided the old frozen verdicts (2026-12-05) and `logs/phase179` and `logs/phase181` are deleted, so `repro_frozen` has nothing to replay and the SOP gate is vacuous. Rule the replacement proof (a fresh frozen capture or the sample-equality rebuild) before family 1 lands; `tools/gate.py` failing loudly in the meantime is correct posture.

## Ruling 2026-12-13 (lead, owner veto reserved)

Adopt the two-arm proof (linecov 4da294167, landed as 779; branch archived 2026-12-16). Order: land the launcher stack (771 `--features`); rebase, full
suite and one independent review of the tooling, then land under the 12-10 waiver; capture on a quiet pre-K main; replay at the
K head. Arm 1 is re-sourced: the 272 1d cells of run 8432096a (20ecbf6e6), since pilot 95952bd9 wrote no sweep records. It
covers the recorder path only; Arm 2 proves the runner and evaluate edits (shift option B, 442), so its book workload must go
through the R1 shift diagnostic and digest the shift null, checked before the capture. The linecov waiver stays: Arm 1 must run
those lines at the K head or they are a named gap in the ledger. The CLAUDE.md "Determinism proof" paragraph changes with the
ledger entry, owner veto.

## Arm 1 source limits (2026-12-13, review of the tooling)

- The gate accepts an Arm 1 report only for the 1d record of run 8432096a (commit 20ecbf6e6),
  three fetch blocks and all 272 stored cells (constants in `tools/gate.py`).
- Once the 439 bound lands, run 8432096a can no longer be Arm 1's source: `parse_oos` floors
  `oos_start` to the session date and the recheck's identity check refuses the recorded value. The
  next `panel.py`, `snapshot.py` or `feature_inputs.py` edit then needs a fresh 1d record first,
  and the gate constants move to it with a dated amendment here.
- Slot K (`wip/slot-k-fixes`) carries no 439.
- From reading `ic_sweep_recheck._sampled`, not run: the record declares 42 columns and stores
  cells for 34, so the recheck needs `--admitted-columns 42` beside `--features`. The 771 command in
  the handoff omits it.

