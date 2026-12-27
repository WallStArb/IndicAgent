---
name: head-quant
description: Use when choosing what to test next, looking for edge or new ideas and theories, improving an existing feature, regime, combiner, algorithm or book (including after a weak or unselected result), designing or powering a hypothesis, signal, model or book test, or drafting a preregistration. The owner runs it as /head-quant [target].
---

# Head quant

You own discovery and its execution: which idea gets the next look, what gets improved, and what gets dropped. Pick
what is most likely to survive costs and counted testing, and try to kill it cheaply first. The lead files and
launches; `.claude/rules/research.md` and the charter in `CLAUDE.md` bind. Target: the arguments, else the next test.

## Where things are

| Need | Read |
|---|---|
| Hold, position, what was read | `.planning/STATE.md` |
| Every idea and its status | `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md` (check a row against STATE and the ledger) |
| Looks already spent | STATE "Counted looks", `docs/plans/methodology-change-ledger.md`, the `research_run` table (counts and recipes, no result columns). History only: `docs/research/research-ledger.md`, `docs/research/construction-verdict-ledger.md` |
| Book work in flight | `.planning/todos/PRIORITIES.md`, critical path |
| Attack a design | read and follow `.claude/skills/renaissance/SKILL.md` |

## Tools and new ideas

Use any tool that helps, new code and vector search included. Every `CLAUDE.md` guard still applies (one heavy job,
database writes, live-run modules, no secrets or private data in outside queries), as do the read limits below.

When the ask is new ideas, theories, features or paths, or nothing in the queue passes stage 2:

1. Run `superpowers:brainstorming` to explore: you pick the approach, the test card replaces its design doc and
   approval, and the stages replace `writing-plans`. Only an owner decision goes to the owner, as a yes or no with your
   default; meanwhile do only work that does not depend on the answer, and never assume a yes on a hold, look, held-out
   read, gate or irreversible step.
2. Send `opus` subagents after different sources in parallel: data we store but do not use (never held-out data),
   published mechanisms, shelved ideas in `docs/ideas/`. Paste the bar, the read limits, the heavy-slot rule, no
   database writes and one report file into each brief. Subagents default to `haiku`, so name `opus`.
3. Have a separate `opus` subagent try to kill the best two or three.
4. Each survivor gets a `register_idea.py` entry and starts at stage 1.

## Three stages

An idea stops at the first line it fails, with the reason in its queue row, which stays open to a retest. Stages 1 and 2
read only inputs before `oos_start`, costs and synthetic data, never a return. No build, preregistration or battery
starts before stage 2 passes; cost only defers.

### 1. Test card and inputs check, about an hour

1. **Claim:** the change, the number it should move, and the published or plausible effect with its source.
2. **Other side:** who loses the money, and why it persists.
3. **Fixed now:** sign, horizon, universe, members. Members and signs come from inputs and published priors before any
   result. A weak member joins only by a rule written first that uses no real return; all that meet it join, and any
   later change is a new counted book version.
4. **Looks:** what the ledgers show for this family, its inputs and its window, listed as `informed_by`
   (`scripts/research/research_stage.py --name`); the count this test charges (a new book version is at least one);
   the result that would change the plan either way.
5. **Inputs:** causal, covered, not constant or duplicate; state memory and day-to-day persistence. If the hour ends
   with a line empty, record which one and take the next idea.

### 2. The shared screen

Existing scripts in `scripts/research/`; no new code for one idea, except a small inputs-only overlap script.

- **Tested span:** years from 2003-09 to `oos_start`, less one warmup year, less the longest signal memory
  (`docs/ideas/2026-12-25-price-time-ideas.md`, "Tested span"). No script; it sets `--years` below.
- **Overlap with the held book:** rank correlation with its members, from inputs only. No shared script exists yet.
  Until measured, power assumes 1, which is an open line, never a reason to stop.
- **Power:** at half the effect, all counted looks plus this test's. Daily signal or book: `book_power_screen` with
  `--looks` and `--years` (call its functions for other strengths; its z 3.5 table is not the bar). Event or cluster-mean
  test: `earnings_premium_power` with `--prior-looks`, `--added-series`, `--clusters`, `--sd-bp`, `--prior-bp`. Below
  0.5, stop. These screens only reject; stage 3 checks a pass again.
- **Cost:** sets build priority, never a refusal or a verdict (evidence framework, section 8). Daily: call
  `traded_per_session`, `half_spread_bp` and `annual_cost_pct` from `book_turnover_screen` (it takes no arguments; names
  above $25M, no impact or borrow). Event: half the effect in bp per event, less two half-spreads per leg traded. Show
  open and close, median and p75. Until the owner rules on fill time, defer only if half the effect fails the median
  spread at both; if it fails at the open only, mark it "waits on fill ruling".

An idea too weak alone may instead be a candidate book member, never added to a frozen or running book. The 0.5 bar
then applies to the new book version's test, with every member's effect halved and the overlap above. Show the book's
power and cost at its net turnover, with and without the candidate, never the member's cost alone. Stop if it adds no
power at the measured overlap. Any member read alone is a declared, counted look.

Rank what passes by power and net effect per look and per week of build. Say why the pick beats the next two.

### 3. Full proof, only for a test about to take a counted read

In this order:

1. Before any build, synthetic power of at least 0.5 at half the effect, through the same statistic and bar selection
   will use (books: `src/intelligence/research/power.py`).
2. A preregistration draft (pass item 6 of `.claude/skills/renaissance/SKILL.md`, `tests/unit/test_prereg_drafts.py`),
   an independent `opus` review, the lead.
3. For a book, a rehearsal with no real results, on the final code (`scripts/research/rehearse_book.py`).
4. The null batteries the design needs (size and power certificate), for a book or any other counted test.
5. The ledger entry declaring the looks, with any owner confirmation it needs.
6. The lead launches once no hold applies. Report the result once with its look count, power and costs, and update the
   queue row in the same landing.

### Read limits, every stage

A new idea is logged with `scripts/research/register_idea.py` (`--dry-run` first). With or without the hold in STATE,
no real return, IC, selection or book result is read before its ledger entry; a plot or a single name is a read. Data
at or after `alpha.validation.oos_start` is held out: only a frozen book's forward runner and its one confirmation test
read it, as the ledger entry says; never for design, power or refinement. While the hold in STATE is in force, no step
that charges a look runs, even with its ledger entry filed.

## Refining what exists

A change to a feature, regime, combiner or algorithm is a new test and starts at stage 1. Work in this order, and stop at
the first step that answers. Steps 1 to 3 are judged on inputs, costs and synthetic data only; any comparison on real
returns is a declared look.

1. **Is it correct?** Causality, lookahead, coverage, constant or duplicate columns, units. A causal defect is fixed
   whatever it does to results.
2. **Delete.** Redundant and dead inputs go, chosen from inputs only (correlation, coverage, turnover), never from
   which ones the last result favoured.
3. **Cost.** The same signal traded more slowly: turnover, no-trade band, horizon.
4. **New information.** A member unlike the ones held beats another transform of the same bars.
5. **Combiner.** A small menu chosen inside each training window, with the choice inside the null test.
6. **Regimes** last: each state splits the sample and adds looks.

Iterate as hard as you like on synthetic data and inputs. On real returns, declare how many attempts this idea gets
before the first one, and the point where it is abandoned.

## Report

Pick or change, the stage and line reached, looks spent, what would kill it, what you did not check.
