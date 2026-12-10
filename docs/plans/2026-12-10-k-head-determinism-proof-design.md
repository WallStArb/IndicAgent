# The K-head determinism proof: design for todo 746

Status: design draft by indicagent-0f for the lead, 2026-12-10. Nothing is built, no ledger entry is drafted, and the owner rules on the mechanism before it lands. It makes the recommendation of `docs/plans/2026-12-05-determinism-proof-after-the-frozen-verdict-void.md` ("capture first, rebuild to verify") concrete for the slot K landing (T9b S0 streaming, 442 plan 2, short interest, 747 tasks 5 and 6; `docs/operations/slot-k-runbook.md`).

## What has to be proved

Slot K edits code the recorded counted results were produced under: `src/intelligence/research/panel.py` and `snapshot.py` (streaming), dividends, the short interest modules, `feature_inputs.py` and `runner.py`. The ic_measure job keys and the battery code keys move; `rebuild_code_key` does not (13a8247b3f76). The claim to prove: on the data the records were produced from, the K-head code reproduces every recorded output bit for bit, except where the ledger entry names an intended change (new short interest columns, segment disclosure tables; no statistic changes).

Step 3c of the scope-all chain does not prove this: `ic_sweep_recheck.py` replays the RECORDED worktree against the records (it refuses a worktree whose HEAD differs from `--code-commit`, `_require_worktree_at`, and selects records by that commit). That proves the old code is deterministic against itself. The K re-measure writes only `feature_ic_scores` and `provenance_batch`, never `research_run`, so it creates no records to recheck either.

## Two arms

### Arm 1: replay the existing records at the K head (no capture needed)

The counted sweep records in the database are already a capture: `research_run` blobs (panels digest, feature names, spec hash) and `research_run_series` (per cell, the exact bytes). They were written under a pre-K commit with the bars held, so any K edit that moves a value shows up as a difference.

- Tool: `ic_sweep_recheck.py` with one new flag, `--replay-head`. With it, `--worktree` may be at a commit other than `--code-commit`, provided `--code-commit` is an ancestor of the worktree HEAD (`git merge-base --is-ancestor`), the tree is clean, and the module-inside-worktree check still passes. The report records both commits. Without the flag nothing changes: 3c keeps its exact refusal. Everything else is the existing recheck: panels digest equality (grid and target panels), cells recomputed over sampled fetch blocks, byte comparison of sessions (int64) and values (float64).
- Pass: panels equal, all sampled cells equal, spec hash equal where the spec-hash tier runs, for each of 1d, 1h, 15m, 5m. Failure shape: exit 1 with `report["mismatches"]` listing (feature, horizon, direction, verdict); a panels difference stops before cell compute and names the first differing panel. The existing fixture tests (one ulp in one stored value fails that cell only) already pin the failure shape; the new flag needs its own contract test (ancestor accepted, non-ancestor refused, dirty tree refused).
- Mismatch handling: a difference is a finding. If a K mover explains it (and the ledger names it), the entry says so and the cells are re-recorded under their own entry; otherwise K is reverted. Nothing is regenerated to make it pass.
- Cost, measured: the 1d recheck on 2026-12-08 took panel build 1,074 s plus compute 2,732 s, about 1.1 h of heavy slot for 648 cells (`logs/lead/post_ic/recheck.json`). Intraday is NOT measured here: the draft for step 3c says the 5m panel build alone takes hours. Plan 1d about 1.1 h; 1h, 15m and 5m to be measured by the first 3c run in the chain and added to this note. Memory: the recorder's floor (APR `infra.run_guarded.mem_floor_gib.ic_sweep_recorder`, 34 GiB). Heavy job: guarded, one at a time, after `host_gate`.
- When: after K lands, before the K ic_measure re-measure (the re-measure replaces units with K-keyed ones; the records stay, but run Arm 1 while the bars are the recorded bars, inside the hold).

### Arm 2: a capture for code paths no record covers

The records cover panel build, feature measurement and the IC statistic. They do not cover the runner paths (747 segments in `runner.py`; the S8 book test) or the null battery. For those, capture once on the pre-K tree, replay at the K head.

- What is captured: one fixed small workload per path, declared before the capture: the runner on a fixture spec over a fixed-seed synthetic panel plus one 50-name real-panel block (the smoke pattern used before every record). Inputs: spec hash, APR snapshot digest, seed, input-array digests. Outputs: digests of the result arrays and the small sampled artifacts. The exact workloads are open (below).
- Where stored: `research/captures/<code-key>/` with `manifest.json` (commit, workload, date, digests), small arrays beside it, under version control, written once, never regenerated. Size: megabytes (digests plus sampled blocks).
- Replay command at the K head: `python -m scripts.research.determinism.replay research/captures/<code-key>/manifest.json`, which recomputes every workload with the current tree and compares digests and arrays exactly. Failure shape: exit 1 and a per-output verdict (equal, differs at first index, missing); a capture that cannot be reproduced on its own commit is itself a finding.
- Ordering constraint (lead, 2026-12-05): the capture is taken from the PRE-K tree, so it must exist before slot K lands. Arm 1 alone can run right after K; Arm 2 cannot, unless the capture is taken from the current main head (`a6c5149cf` or later, pre-K) first. Cost: minutes of one worker, off the heavy slot, on a quiet tree.

## How `tools/gate.py` stops failing loudly

Today `build_steps` adds the `repro_frozen` step (`expect="bit-identical"`, locked) whenever the diff touches `src/intelligence/research/`, `src/intelligence/statistics/` or the determinism scripts. With the frozen artifacts deleted it fails loudly, the correct posture until a replacement exists. When the owner rules:

1. `build_steps` replaces `repro_frozen` with a `replay` step: `python -m scripts.research.determinism.replay <manifest>` (locked, `expect="bit-identical"`), against the newest manifest in `research/captures/`. No manifest means a loud failure naming the missing path, so a research edit can never pass vacuously.
2. Arm 1 is not a per-commit gate step (about 1.1 h of heavy slot for 1d alone). It is the named proof for a key-moving or panel-touching landing: the gate prints a reminder when the diff touches `panel.py`, `snapshot.py` or `feature_inputs.py`, and the landing's commit body must cite the Arm 1 report path.
3. `docs/foundation` and the CLAUDE.md "Determinism proof" line change only after the owner rules (the line stays until then), and a methodology-change ledger entry (lead writes it after owner confirmation) declares the mechanism.
4. `tests/unit` gets a contract test pinning the gate's step list (replay present, repro_frozen absent) and the replay tool's comparison on a fixture capture.

## Cost summary (heavy-slot hours)

| piece | heavy slot | measured |
|---|---|---|
| Arm 1, 1d | about 1.1 h | yes, 2026-12-08 |
| Arm 1, 1h, 15m, 5m | hours each | no: measure in the 3c runs |
| Arm 2 capture and each replay | minutes, off the heavy slot | no |
| build: `--replay-head` flag, `replay` tool, gate step, tests | none (unit tests only) | n/a |

## Open questions for the lead

1. Is Arm 2's pre-K capture wanted before slot K (it must be, to protect runner.py and the battery paths), and which workloads: the 747 segments path through `run_spec` on a fixture, and which battery cell?
2. Arm 1 sample: keep 3 fetch blocks per tf (the 3c default) or enlarge for the K head, since K moves more code than 3c's original sweep?
3. Should `--replay-head` live in `ic_sweep_recheck.py` (one flag, keeps one tool) or in a separate thin wrapper? Recommendation: the flag.
4. The determinism scripts are inside the gate's `needs_repro` trigger; editing them to build this lands under the same gate (loud failure) until the replacement exists: the build needs the lead's ruling to land it with a documented gate waiver.
