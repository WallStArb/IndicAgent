---
objective: O1
status: pending
priority: P2
filed: 2026-10-14
source: evidence framework section 7 amendment (forward span reads)
owner: research
---

# Forward-span read guard: the owner installs the hook

## What

A direct SQL read of signal-side tables past `alpha.validation.oos_start` is an unlogged look that can void a one-spend
claim. The guard is built: `tools/forward_span_guard.py` (refuses, or records a `-- forward_look: <reason>` read in
`forward_span_look`), migration 635, APR table list, tests, ledger 2026-11-29a. It acts only on Claude Code Bash calls,
so a script file or a human terminal passes; the pgaudit backstop is in deferred
[654](../deferred/654-database-image-timescaledb-ha-with-pgvector-and-toolkit.md).

## Open

The owner installs the PreToolUse hook (`docs/operations/owner-action-sheet.md` section 10) and runs its two checks.
Needed before any forward-span read and before [745](745-phase-188-minimum-slice-sealed-shadow-ahead-of-the-selection-set.md)'s
first freeze.

## Done when

The hook is installed and the verify step passes.

Design, measurements and options: `git show 940b5d2fa:.planning/todos/pending/536-forward-span-read-guard-for-ad-hoc-queries.md`.
