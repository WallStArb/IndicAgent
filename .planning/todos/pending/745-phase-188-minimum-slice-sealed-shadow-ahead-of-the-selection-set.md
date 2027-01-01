---
objective: O4
status: pending
priority: P1
filed: 2026-12-05
source: indicagent-3b near- and medium-term review at the owner's request, 2026-12-05; design `docs/plans/2026-12-05-path-to-first-frozen-book.md` (future state, owner 2026-12-05)
claimable: false
---

# Phase 188 minimum slice: plan and build the sealed shadow ahead of the selection set

Absorbs 509, 536. Takes the two date-planning boxes of 839.

## What it gets us

A forward span only accrues for frozen books (unified design section 16), and every book in the selection set runs forward in
sealed shadow (section 7.3.6). Calendar time is the one resource no compute can compress, so the forward test must be ready on the
day a book is selected. Owner 2026-12-23, relayed by the chief: "yes 1-7, no 8" (decision 1): build the sealed forward test now,
separate from the capital phase. Freeze record and input capture first, runner ready by the first selection. No order, no money.

## The owner's own step: install the forward-span read guard

**Only the owner can do this. No session edits its own hooks or settings.** It is needed before any forward-span read and
before this todo's first freeze. `.claude/settings.json` has no such hook on 2026-12-31.

- [ ] The owner installs the PreToolUse hook (`docs/operations/owner-action-sheet.md` section 10) and runs its two checks.
- [ ] The hook is installed and the verify step passes.

What it stops is under "From 536".

## State and gates

- Plans 188-01 to 188-07 and `188-CONTEXT.md` are on main (2e732184f), reviewed. No tracker or writer code is on main (checked
  2026-12-31: only a placeholder line in `src/api/routes/pipeline.py`).
- Code and tests proceed on branches now; landing follows the window rule in `PRIORITIES.md`. `188-CONTEXT.md` still words this
  as "nothing lands before the 442 read"; the window rule is the newer lead ruling. After the read, 188-07 and 188-02 land first.
- Not claimable: the lead assigns the lane, in a detached worktree off `origin/main`. The modules are new and outside every pinned
  closure except `snapshot.py`'s forward mode (188-05).
- Every landing passes the Done-Coding SOP with an independent review. Positions are computed once per 21-session refit block in
  the heavy slot (lead ruling 2026-12-23; inputs are captured nightly), and the slice reads no counted table before a book is
  frozen.
- No forward span can start until the identity excusals are resolved (todos 857 and 851; lead 2026-12-31): the month-end membership
  build refuses, as it should. Its checks on 2026-12-31 for month-end 2026-11-30: 142 candidates excused for an unresolved load
  (limit 60), 30 for a split doubt (limit 0), 14 held for identity doubt, 79 with no resolved identity, 15 with a raw bar and no
  canonical bar. Detail: 188-07, "First task".
- Lead rulings 2026-12-31: a full 1d feature rerun comes before the first forward capture and after the 442 read, inside the
  landing window rule, because nothing rewrites stored features while 442 is open; coverage floors are one per input, over members
  past warm-up, as APR keys fixed from row counts before the first capture; the pure parts of 188-02 and 188-01 are built now, on
  branch `wip/059cd5-745`, and land with their first callers.
- A real span also needs: the read guard above; the forward feed
  ([650](650-forward-feed-covers-a-quarter-of-the-stage-2-members.md), part C, and its nightly scrub of new 5m bars before the
  first forward read, since the daily blend's window price reads 5m closes); dividend coverage
  ([846](846-dividend-data-fix.md)).
- The capital phase (orders, portfolio, execution, impact, borrow, the capacity curve, sizing, the challenger protocol) stays
  deferred behind a confirmed book.

## Scope

- [ ] The frozen-book record: spec hash, code key, member list, the closed-list disclosure (from todo 644, below) and the
      power-dated test date, written once at the freeze: 80% power at half the measured strength at t 2.50, at most five years out,
      refused below 50% at five years (ledger 2027-01-01b and c). `evidence.resolution_years` still computes at 1.645; change it here.
- [ ] `BookTracker` runs a frozen book forward on the code that tested it; `BookPositionWriter` is its only writer and compute
      never persists its own rows.
- [ ] Positions parity: replay the frozen book's last in-sample sessions through the forward path and match the research positions.
- [ ] Forward window prices, checked before the forward start (442; lead 2026-12-31): every entered name gets 5m bars for
      each forward session and the session window price build runs nightly. Neither holds on 2026-12-31: the Massive
      nightly loads 5m for `tier_5m` names only, and no timer runs `session_window_price_writer`. Whether another feed
      covers the other entered names is not checked.
- [ ] `book_position` readable only for loss-limit monitoring until each book's test date, with the loss-limit alarm.
- [ ] A `production/dag_manifest.yaml` row and the `alert.lag.*` seed for the new service.
- [ ] (644) The freeze record and every confirmation disclose the member count and the excluded newcomers per month-end after L
      (owner-adopted). The newcomer counts need the asset-list witness; dropping it amends the adopted preregistration and needs a
      lead ruling.

## Test dates, from 839

- [ ] Before any confirmation span or test date is planned (phase 188): plan years from `t * sqrt(252 / n_sessions)`, never from `annualized_sharpe` or `resolution_years_80pct_power` (`timing.py`, `timing_persistence.py`, `evidence.py`). The stored Sharpe can be up to about 2.2 times too high at a five-session hold, so years to confirm up to about 5 times too short; the API and dashboard show it.
- [ ] In the same year estimate, use half the measured Sharpe as the evidence framework asks; today the years use the full
      figure.

The overlap-corrected Sharpe and the power bar against the selection bar are in [614](614-refactor-audit-2026-11-14.md).
Old text: `git show fe1ec86f3:.planning/todos/pending/839-sharpe-ignores-hold-overlap-and-power-bar-is-not-the-selection-bar.md`.

## The book card, from 825

The fields not in 188-01 stay in the blueprint; check at the 188-01 landing.

- [ ] For each field below, say where it lives (spec, recipe version, attempt rows or a new column), who writes it and when it is
      fixed: entry timing and holding period; assumed cost and capacity; risk limits and retirement conditions; evidence (attempt
      ids, pass records, forward test date); refit history, so the fitted weights in force on any day can be reproduced.
- [ ] No second store. A readable card is generated from the database, as `research-ledger.md` is.
- [ ] Sharing: say who reads a card and by which route (generated file, dashboard page, export); a recipe is the edge, so nothing
      leaves private stores without the owner's word.
- [ ] State what `book_position` carries per row (at least as-of time, symbol, target weight, book, recipe version).
- [ ] Name the allocation question across books (sizing and netting) and what stays open until a book passes selection. A
      `pod_book` sums member books' P&L as a test; it is not an allocator.
- [ ] Check the terms against the glossary before naming anything ("book card" is a working name).

## Done when

The first book of the selection set can be frozen on the day it is selected, its inputs are captured nightly from then, its
shadow positions are written when each refit block completes, parity holds on an in-sample replay, and positions stay sealed.

Old text: `git show fe1ec86f3:.planning/todos/pending/745-phase-188-minimum-slice-sealed-shadow-ahead-of-the-selection-set.md`.

## From 536: what the read guard stops

A direct SQL read of signal-side tables past `alpha.validation.oos_start` is an unlogged look that can void a one-spend
claim. The guard is built: `tools/forward_span_guard.py` (refuses, or records a `-- forward_look: <reason>` read in
`forward_span_look`), migration 635, APR table list, tests, ledger 2026-11-29a. It acts only on Claude Code Bash calls,
so a script file or a human terminal passes; the pgaudit backstop is in deferred
[654](../deferred/654-database-image-timescaledb-ha-with-pgvector-and-toolkit.md).

Its open work is the owner's step above. Design, measurements and options:
`git show 940b5d2fa:.planning/todos/pending/536-forward-span-read-guard-for-ad-hoc-queries.md`.
Old text: `git show fe1ec86f3:.planning/todos/pending/536-forward-span-read-guard-for-ad-hoc-queries.md`.

## From 509: `shadow_registry`, ruled at the first freeze

The table holds 36 rows of I7 plugin enrollment settings and has no code reader. The lead keeps it until the first book freeze.

- [ ] Owner call at the first freeze: drop it or keep it (owner-action-sheet item 8). Until the call, it stays in `_KEEP_TABLES`
      in `tests/unit/test_table_and_apr_key_readers.py`; dropping it is one migration plus removing that entry.
- [ ] The same migration drops the line `ANALYZE setup_performance` from the stored procedure `weekly_db_maintenance`: that table
      went in migration 521, and the procedure is unscheduled.

`roll_events` is the other `_KEEP_TABLES` entry that cites 509; it waits on the futures decision, not on this call.
Old text: `git show fe1ec86f3:.planning/todos/deferred/509-v2x-remainder-after-185-45-fvp-coupling-dashboard-surface-ml-chain.md`.
