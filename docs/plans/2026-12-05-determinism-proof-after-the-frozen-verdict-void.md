# The determinism proof after the frozen-verdict void: the two candidates compared

Status: comparison for the lead's decision at family 1's landing (todo 746, filed 2026-12-05).
Written by indicagent-3b on the lead's brief. No mechanism is built and no ledger entry is
drafted here; the owner rules on the chosen mechanism before it lands. What was lost: the old
`repro_frozen` replayed frozen pickles from `logs/phase179` and `logs/phase181`, which the owner
voided and indicagent-68 deleted on 2026-12-05; the gate is vacuous for edits under
`src/intelligence/research/` and `src/intelligence/statistics/` until a replacement exists.

## Candidate A: a fresh frozen-capture mechanism

What a capture tool would snapshot. At a chosen commit (the landing head), one command runs a
declared workload and writes a capture: the inputs (spec hash, APR snapshot digest, seed bases,
the sampled panel blocks' input digests) and the outputs (the statistic series' digests, plus the
small sampled artifacts themselves), under `logs/research/captures/<code-key>/` with a manifest
that names the commit, the workload and the capture date. Captures are written once and never
regenerated; a capture that cannot reproduce is a finding, not a regenerated base.

Cost in the heavy slot. The workload is smoke-scale by design: the family's own statistic path on
its fixed synthetic panel plus one sampled real-panel block (the 50-name smoke pattern already
used before every record), minutes of one worker, run off the heavy slot on a quiet tree. Storage
is digests plus a few sampled blocks, megabytes per capture.

How it stays honest as the corpus grows. The capture is keyed by (battery or rebuild code key,
spec hash, vintage id), so a growing corpus does not grow the capture: the synthetic arm is fixed
and the real arm is a pre-declared sample, not the corpus. A new vintage or a key move means a
new capture, taken before the first counted run it protects.

What it misses. Until a capture exists for a path, nothing replays against it; and a capture
only proves the code is deterministic against itself, not that the recorded database evidence
matches the code (that is B's strength).

## Candidate B: the 2026-12-03 sample-equality rebuild method

What it proves. `ic_sweep_recheck.py` rebuilds sampled blocks on the recorded session from stored
data and compares (spec hash, series digest) per block. It validates the strongest claim: the
current code reproduces the actual recorded evidence in the database, end to end, including the
load and target paths.

What it misses. It needs a recorded run of the code path being edited. Family 1's landing edits
kernels and a reader that have no recorded run yet, so at that landing there is nothing to
rebuild against; the method only bites from the second edit onward. It also inherits the base's
quality: a recorded run produced by defective code reproduces defect, not correctness. Its cost
is a sampled rebuild plus database reads, comparable to A's capture, in the same smoke scale.

## Recommendation

Capture first, rebuild to verify: they are the two halves of one mechanism, not alternatives.

1. At family 1's landing, capture once (A): the family's smoke workload, digested and manifest
   keyed, taken before the first counted run and declared in the same ledger entry as the
   family's methodology change.
2. From the next research edit onward, replay (B) against that capture: rebuild the sampled
   blocks and compare digests, and where a sweep record exists, against the recorded database as
   the recheck already does.
3. `tools/gate.py` runs the replay when research or statistics changed, replacing its
   `repro_frozen` call; until the owner rules, it keeps failing loudly as it does now.

Ordering constraint (lead, pre-ruling 2026-12-05, checked at the landing): the captured base is
written from the pre-edit working tree, before family 1's edit is applied, so the base and the
edit cannot contaminate each other.

Why this shape: A alone would let the base drift from the recorded evidence; B alone cannot
certify the first landing, which is exactly the hole the void opened. The combined cost is one
smoke-scale capture per code key plus a sampled replay per edit, both off the heavy slot.

## Decision record

The lead decides at family 1's landing; the owner rules on the mechanism (a methodology change)
before it lands, and only then does the CLAUDE.md SOP line change. If the lead rules differently,
this page records the comparison and the reasons, and the ledger entry records the choice.
