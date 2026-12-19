Status (landing note 2026-12-19): design record of todo 746 (`.planning/todos/pending/746-determinism-proof-for-research-edits-after-the-frozen-verdict-void.md`, still pending). Slot K has since landed on main (ledger 2026-12-15c names the K changes, d5e6c087c), and `research/captures/` and `scripts/research/determinism/` (capture, replay, `ic_sweep_recheck.py`) exist on main. The CLAUDE.md "Determinism proof" paragraph is unchanged; the paragraph proposed below was not applied by this landing and the owner rules on it. Whether each recommendation below was built as written was not rechecked 2026-12-19; the todo's rulings (2026-12-13 onward) govern where they differ. The slot K runbook it cites is archived as `docs/plans/archive/2026-12-10-slot-k-runbook.md`.

# The K-head determinism proof: design for todo 746

Status: design draft by indicagent-0f for the lead, 2026-12-10. Nothing is built, no ledger entry is drafted, and the owner rules on the mechanism before it lands. It makes the recommendation of `docs/plans/2026-12-05-determinism-proof-after-the-frozen-verdict-void.md` ("capture first, rebuild to verify") concrete for the slot K landing (T9b S0 streaming, 442 plan 2, short interest, 747 tasks 5 and 6; `docs/plans/archive/2026-12-10-slot-k-runbook.md`).

## What has to be proved

Slot K edits code the recorded counted results were produced under: `src/intelligence/research/panel.py` and `snapshot.py` (streaming), dividends, the short interest modules, `feature_inputs.py` and `runner.py`. The ic_measure job keys and the battery code keys move; `rebuild_code_key` does not (13a8247b3f76). The claim to prove: on the data the records were produced from, the K-head code reproduces every recorded output bit for bit, except where the ledger entry names an intended change (new short interest columns, segment disclosure tables; no statistic changes).

Step 3c of the scope-all chain does not prove this: `ic_sweep_recheck.py` replays the RECORDED worktree against the records (it refuses a worktree whose HEAD differs from `--code-commit`, `_require_worktree_at`, and selects records by that commit). That proves the old code is deterministic against itself. The K re-measure writes only `feature_ic_scores` and `provenance_batch`, never `research_run`, so it creates no records to recheck either.

## Two arms

### Arm 1: replay the scope-all run's records at pre-K main, then at the K head (lead ruling 2026-12-10)

The records replayed are the NEW run's: the 1d, 1h, 15m and 5m sweep records that chain steps 3b and 3c produce after the pilot. They are written under the pilot's pinned code with the bars held, so intraday records exist (no 1d-only limit) and the pilot's `feature_vectors` rewrite is already behind them. The old 1,624 records at `7b66cfecd` are not replayed: the pilot's stage_1d rewrites `feature_vectors`, so replaying them would false-fail on rewritten inputs. Order: the chain finishes step 3c; Arm 1 runs before any further `feature_vectors` rewrite; first at pre-K main (must pass; heavy slot, one tf at a time, about 1.1 h for 1d, intraday estimated from the 3c timings), then at the K head. Sample: 3 fetch blocks per tf, the same blocks at both heads (K's moved paths are covered by Arm 2, which targets them directly); not enlarged. The tooling is `ic_sweep_recheck.py --replay-head` (flag in the existing tool, no wrapper).

What the recheck reads. From the record: the panels digest, the cells, `oos_start` (2025-12-24) and `min_names`. From the live database: bars bounded to [start, `oos_start`), `universe_membership`, `feature_vectors`, `concept_registry` and APR (block width, `time_chunk_rows`). The bound on the bars is why nightly captures (from 2026-11-16) and the SITM fix (through 2026-12-01) cannot move it. A rewrite of `feature_vectors` (runbook section 6, the 723 rebuild), a universe change, a pre-oos_start bar rewrite or an APR block-width change gives a loud false failure indistinguishable from a code change, so Arm 1 runs before any of those, and the report records the digests of those live inputs.

What it covers and what it does not. `panels_digest` hashes open, close, volume, the grid and the valid mask only; dividends are left out on purpose (`services/ic_measure.py` `panels_digest` docstring), the sweep targets are price-only, and `runner.py` is not imported. So Arm 1 proves the price path of `panel.py`, `snapshot.py`, the measure kernels and the feature columns of the record. It does not exercise K's dividend or short-interest paths, nor the runner. The recheck also has no spec-hash tier: it never recomputes the record's `features` digest (`services/ic_sweep_recorder.py:159`). Cheap at 1d, that recompute would separate input drift from code drift and belongs in the new flag.

Tool change: `ic_sweep_recheck.py --replay-head`. With it, `--worktree` may be at a commit other than `--code-commit` provided `--code-commit` is an ancestor of HEAD, the tree is clean, and every `src.*` and `services.*` module in `sys.modules` (not only the five now checked) resolves inside the worktree. Two further changes are required, both found by review:

- Exclusions. The new run's records already hold the 26 anchored columns (commit `1f3291c71` is in the pilot's code). At the K head, columns K adds (short interest, 442 plan 2) make `_sampled` refuse ("N admitted columns were not recorded"); `--admitted-columns` cannot fix it. Built: `--exclude-columns FILE` and `--exclude-anchored` drop admitted columns the newer code adds (each must be admitted now and absent from the record; the kept set then passes the recorded-layout test); the report lists them, and they are measured under their own entry.
- Two-step ladder. Pre-K main first (must pass), then the K head, so a failure only at the K head is K's, not the pilot-to-K drift of main's other commits.

Pass: panels equal, features digest equal (new), all sampled cells equal. Failure shape: exit 1 with `report["mismatches"]` (feature, horizon, direction, verdict); a panels difference stops before cell compute. Exit 2 (refusal before compute) and exit 3 (an internal signature changed: the tool calls recorder internals such as `_inadmissible`, `_parse_args`, `apr_keys_read`, `measure_chunked`) are both FAILURES of the proof, not passes; the doc of the tool says so. A mismatch is a finding: if a K mover explains it and the ledger names it, those cells are re-recorded under their own entry; otherwise K is reverted. The sample is blocks 7, 8, 10 of 15 (fixed by `run_group`), so a per-column `feature_inputs` change outside those blocks is missed; open question 2 decides whether to enlarge it for the K head.

Cost, measured: the 1d recheck took panel build 1,074 s plus compute 2,732 s, about 1.1 h of heavy slot for 648 cells (`logs/lead/post_ic/recheck.json`, written 2026-12-08), twice (pre-K head, K head) about 2.2 h. Intraday is not measured. Memory: the recorder's floor (APR `infra.run_guarded.mem_floor_gib.ic_sweep_recorder`, 34 GiB). Heavy job: guarded, one at a time, after `host_gate`. Contract tests for the flag: ancestor accepted, non-ancestor refused, dirty tree refused, module outside the worktree refused, admitted-set mode on a fixture with an added anchored column.

### Arm 2: a capture for code paths no record covers

The records cover panel build, feature measurement and the IC statistic. They do not cover the runner paths (747 segments in `runner.py`; the S8 book test) or the null battery. For those, capture once on the pre-K tree, replay at the K head.

- What is captured: one fixed small workload per path, declared before the capture: the runner on a fixture spec over a fixed-seed synthetic panel plus one 50-name real-panel block (the smoke pattern used before every record); a `panel.total_return` (dividend grid) build and the short-interest panel path, which Arm 1 cannot see; one battery cell. Inputs: spec hash, APR snapshot digest, seed, input-array digests. Outputs: digests of the result arrays and the small sampled artifacts. The exact workloads are open (below).
- Where stored: `research/captures/<code-key>/` with `manifest.json` (commit, workload, date, digests), small arrays beside it, under version control, written once, never regenerated. Size: megabytes (digests plus sampled blocks).
- Replay command at the K head: `python -m scripts.research.determinism.replay research/captures/<code-key>/manifest.json`, which recomputes every workload with the current tree and compares digests and arrays exactly. Failure shape: exit 1 and a per-output verdict (equal, differs at first index, missing); a capture that cannot be reproduced on its own commit is itself a finding.
- Ordering constraint (lead, 2026-12-05): the capture is taken from the PRE-K tree, so it must exist before slot K lands, and the capture and replay tooling must itself land on main first (under the gate waiver of open question 4); the capture is then taken at that head, and K is rebased onto it (K's keys and runbook triple are re-measured on the rebased head). Take a self-replay at capture time: a capture that does not reproduce on its own commit is a finding. Arm 1 alone can run right after K; Arm 2 cannot. Store under `research/captures/<code-key>/` (the 2026-12-05 doc said `logs/research/captures/`; logs are untracked, so this doc supersedes it). Cost: minutes of one worker, off the heavy slot, on a quiet tree.

## How `tools/gate.py` stops failing loudly

Today `build_steps` adds the `repro_frozen` step (`expect="bit-identical"`, locked) whenever the diff touches `src/intelligence/research/`, `src/intelligence/statistics/` or the determinism scripts. With the frozen artifacts deleted it fails loudly, the correct posture until a replacement exists. When the owner rules:

1. `build_steps` replaces `repro_frozen` with a `replay` step: `python -m scripts.research.determinism.replay <manifest>` (locked, `expect="bit-identical"`), against the newest manifest in `research/captures/`. No manifest means a loud failure naming the missing path, so a research edit can never pass vacuously.
2. Replay every committed manifest whose commit is an ancestor of the merge-base, not only the newest (a capture taken at or after the edit would replay against itself), add `research/captures/` to `REPRO_PREFIXES` so deleting or replacing a capture triggers the gate, and add a test that forbids changing a committed manifest (captures are append-only).
2b. Arm 1 is not a per-commit step (about 1.1 h of heavy slot). When the diff touches `panel.py`, `snapshot.py` or `feature_inputs.py` the gate adds a step that requires an Arm 1 report with `ok: true` whose recorded worktree commit equals HEAD (or whose tree hash does); a printed reminder alone is not a check.
2c. Circularity: an edit to `replay.py` or to the recheck's comparison runs under the gate it triggers with the edited comparator. The gate runs the comparator from the merge-base checkout (or the comparator's contract tests are pinned and the diff may not touch them).
3. `docs/foundation` and the CLAUDE.md "Determinism proof" line change only after the owner rules (the line stays until then), and a methodology-change ledger entry (lead writes it after owner confirmation) declares the mechanism.
4. `tests/unit` gets a contract test pinning the gate's step list (replay present, repro_frozen absent) and the replay tool's comparison on a fixture capture.

## Cost summary (heavy-slot hours)

| piece | heavy slot | measured |
|---|---|---|
| Arm 1, 1d, pre-K head then K head | about 1.1 h each, 2.2 h | yes, 2026-12-08 |
| Arm 1, intraday | no record exists; n/a until recorded | no |
| Arm 2 capture and each replay | minutes, off the heavy slot | no |
| build: `--replay-head` flag, `replay` tool, gate step, tests | none (unit tests only) | n/a |

## Proposed CLAUDE.md text (for the owner; no session edits that file)

Replace the "Determinism proof" paragraph with: "**Determinism proof:** after any edit under `src/intelligence/research/` or `src/intelligence/statistics/`, `tools/gate.py` replays every committed capture in `research/captures/` (`scripts.research.determinism.replay`) and must report bit-identical; an edit to `panel.py`, `snapshot.py` or `feature_inputs.py` also needs an `ic_sweep_recheck.py --replay-head` report with `ok: true` at HEAD against the scope-all run's records. Captures are append-only; a capture that cannot reproduce on its own commit is a finding. New optional spec fields go in `spec.py`'s `_OPTIONAL_*_FIELDS` or every recorded spec hash moves."

## Ruled 2026-12-10 (lead)

Arm 2 is wanted before K (workloads: the 747 segments path through run_spec on a fixture, plus the single cheapest battery cell exercising a K-moved path, named with its measured cost for approval); sample stays 3 blocks per tf; the flag lives in `ic_sweep_recheck.py`; the capture and replay tooling and the gate changes land as one reviewed batch with a documented waiver in the commit body and the ledger, after the freeze, and the waiver covers no other research or statistics edit.

## Open questions for the lead

1. Is Arm 2's pre-K capture wanted before slot K (it must be, to protect runner.py and the battery paths), and which workloads: the 747 segments path through `run_spec` on a fixture, and which battery cell?
2. Arm 1 sample: keep 3 fetch blocks per tf (the 3c default) or enlarge for the K head, since K moves more code than 3c's original sweep?
3. Should `--replay-head` live in `ic_sweep_recheck.py` (one flag, keeps one tool) or in a separate thin wrapper? Recommendation: the flag.
4. The determinism scripts are inside the gate's `needs_repro` trigger; editing them to build this lands under the same gate (loud failure) until the replacement exists: the build needs the lead's ruling to land it with a documented gate waiver.
