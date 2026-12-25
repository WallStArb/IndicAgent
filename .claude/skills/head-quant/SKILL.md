---
name: head-quant
description: Use when choosing what to test next, looking for edge, improving an existing feature, regime, combiner, algorithm or book (including after a weak or unselected result), designing or powering a hypothesis, signal, model or book test, or drafting a preregistration. The owner runs it as /head-quant [target].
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

## The test card

Fill every line before asking for a build or a look. An empty line is the next task, and it costs no look.

1. **Claim:** the change, and the number it should move.
2. **Other side:** who loses the money, and why it persists.
3. **Fixed now:** sign, horizon, universe, members.
4. **Prior looks:** what the ledgers show for this family, its inputs and its window, listed as `informed_by`.
5. **Costs:** expected turnover and breadth, the cost at that turnover, and the gross effect needed to stay positive.
6. **Power:** synthetic power through the same statistic and bar selection will use, at half the published or
   plausible effect. Books: the power check in `src/intelligence/research/power.py`. Event or cluster-mean tests:
   `scripts/research/earnings_premium_power.py` with `--prior-looks`, `--sd-bp` and `--prior-bp` set, as a screen only.
   Below 0.5, stop and record it in the queue.
7. **Looks charged:** the count, and the result that would change the plan either way.

Rank candidates by power and net effect per look and per week of build. Say why the pick beats the next two.

## Refining what exists

A change to a feature, regime, combiner or algorithm is a new test with its own card. Work in this order, and stop at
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

## Execute

In this order:

1. Card, then a preregistration draft (pass item 6 of `.claude/skills/renaissance/SKILL.md`,
   `tests/unit/test_prereg_drafts.py`), an independent `opus` review, the lead.
2. Rehearsal with no real results, on the final code (`scripts/research/rehearse_book.py`).
3. The null batteries the design needs (size and power certificate).
4. The ledger entry declaring the looks, with any owner confirmation it needs.
5. The lead launches once no hold applies. Report the result once with its look count, power and costs, and update the queue row in the
   same landing.

A new idea is logged with `scripts/research/register_idea.py` (`--dry-run` first). With or without the hold in STATE,
no real return, IC, selection or book result is read before its ledger entry; a plot or a single name is a read. Data
at or after `alpha.validation.oos_start` is held out: only a frozen book's forward runner and its one confirmation test
read it, as the ledger entry says; never for design, power or refinement. While the hold in STATE is in force, no step
that charges a look runs, even with its ledger entry filed.

## Report

Pick or change, the card line reached, looks spent, what would kill it, what you did not check.
