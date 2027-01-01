# Harness improvement SOP

**Version:** 2.1
**Status:** current (owner ruling 2026-11-27: a core SOP)
**Last Updated:** 2026-12-31

The harness is everything that steers the agent sessions: CLAUDE.md, `.claude/rules/`, `.claude/skills/`, `.planning/PLANNING-SYSTEM.md`, the gates, the tests that enforce process, the tools under `tools/`, and memory. It serves the goal (fast, honest hypothesis tests) and is not sacred (owner 2026-11-27: "we are goal oriented not process slaves").

## The loop

1. **Read the signals**, never memory of the day: owner interventions and idle time (`tools/harness_signals.py --summary 7`, log in `logs/harness/`), hotspots, escaped defects and ratchets (`tools/code_health.py`), todo churn (`tools/todo_churn.py`), suite results, and landings on the critical path in `PRIORITIES.md`. Read an activity signal only beside an outcome signal; idle time alone invites busywork.
2. **Retro**, run by the lead weekly with the todo triage, and after an owner intervention (owner 2026-12-31). A failure shape seen twice is a candidate; once is noted only.
3. **Fix by the first that works:** delete the rule or step that caused it; a check that fails loudly; a change to a tool's default; a prose rule last, only when no check can express it. A review-finding class seen in two landings becomes a check the same way.
4. **Predict.** Each change records in its todo or commit body the failure it targets, the signal it should move, the direction and a check date. No prediction, no change; a pure deletion needs none (owner 2026-12-31).
5. **Judge.** At the check date: moved as predicted, keep; not moved, revert or replace, and say why. A change is not kept on argument alone.
6. **Prune.** Every rule carries its origin (owner ruling or retro, with date). A rule not fired or cited for 60 days is a deletion candidate. The root CLAUDE.md has a budget of 19 KB; a new rule pays for its space by deleting or condensing an older one.
7. **Recurse, monthly.** Judge the retro by the share of its changes that were kept and the trend of owner interventions and idle time, and each gate by what it caught: a gate that catches nothing gets cheaper or goes, a defect class that keeps escaping gets a stronger check.

## Code rules the loop relies on

- **Ratchets only shrink** (complexity census, `.mypy-baseline.txt`, vulture whitelist, glossary baseline, duplicate-test allow-list, skipped tests, unit-suite wall time): down in any commit, never up without a written reason in the commit body. A ratchet without a CI check gets one.
- **Escaped defects.** A commit that fixes an earlier landing's defect has a body line that starts `fixes <sha>` and says in one line why the gates missed it and which check now catches it. `tools/code_health.py` counts only that form.
- **Refactors** come from the hotspot report, state what they should improve, and keep the guards: no live-run module, `tools/gate.py`'s capture replay bit-identical, independent review.
- **Terms.** A new process term gets its glossary entry in the same commit; reuse an existing term first. A new class of signal or finding goes on the one list that defines it.
- **Numbers** that only a harness tool under `tools/` uses may stay plain named constants (owner 2026-12-31); a value the pipeline, a guard or a look count keeps in APR is read from APR, never copied. Those in `src/` and `services/` live in APR (`.claude/rules/apr.md`). Pre-registered gate constants stay as registered.
- A migration with its own BEGIN and COMMIT is dry-run with `tools/migration_dry_run.py`, never inside an outer rollback.

## Guards

- The owner keeps the veto on CLAUDE.md and on anything irreversible or outward-facing; such a change goes to the owner once, with the prediction.
- No session changes its own permission settings, hooks or sandbox, or asks a peer to.
- Harness changes pass the same gates as code: Done-Coding SOP, independent review, reversible.
- Process signals never enter a research statistic, and no harness change touches a frozen spec, the ledger or a live run.

Open checks from earlier retros are in todo 827.
