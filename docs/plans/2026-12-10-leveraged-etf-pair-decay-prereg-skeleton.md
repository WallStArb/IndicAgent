# Leveraged and inverse ETF pair decay: preregistration skeleton

Status: skeleton, 2026-12-10 (landed on main 2026-12-19; counts and facts not rechecked since) (worker 0f for the lead). Not a preregistration and not a spec on disk: `research/specs/` is untouched, no look is charged, no target is read. Every field marked OPEN is the owner's rule and is filled before any real-data read; a field with a value is a fact from the idea doc, todo 766 or the drafted tag migration and is stated with its source. Idea: `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md ("Leveraged and inverse ETF pair decay")`. Data checks and tags: `.planning/todos/deferred/766-leveraged-etf-pairs-membership-gap-and-leverage-tag.md`.

## Hypothesis

A daily-reset fund with signed multiple L loses log growth of about `(L^2 - L) / 2 * sigma^2` per unit time to variance drag, so a short position in both a bull and a bear fund on one index earns the drag. The registration states which of the sources of return in the queue section's "first question" the rule is meant to capture; equal-dollar daily reset at the funds' own close cancels the drag to first order, so a rule that does that is a null by construction and is registered as the control arm, not the claim.

OPEN: the claim (which source of return) and its sign.

## Pair list and members

Source of membership: the `leveraged` and `inverse` human tags of the drafted tag migration (a draft held on branch wip/0f-etf-direxion until a migration lands; the tags are not on main) (read by tag, never a ticker list), partner from the row evidence. Candidate pairs from the draft: TQQQ/SQQQ, UPRO/SPXU, UPRO/SPXS, SSO/SDS, SOXL/SOXS, FAS/FAZ, TNA/TZA, LABU/LABD, TMF/TMV, UVXY/SVXY (UVXY 1.5 and SVXY -0.5 are not mirrors).

| Field | Value |
|---|---|
| Pair list | OPEN (all tagged pairs, or a named subset) |
| Multiple mismatch pairs (3x against 2x, UVXY against SVXY) | OPEN (in or out) |
| Instrument lineage | a fund is several instruments (`SYM~key` successors, todo 766 part 1); the test reads the fund through its full lineage with the month hole disclosed, never one instrument |
| Eligibility by date | tag `valid_from` per instrument (the drafted tag migration) |

## Rule fields (all OPEN, the owner has not given them)

| Field | Value |
|---|---|
| Rebalance time | OPEN (a bar time on the 5m clock, or the close) |
| Leg ratio | OPEN (equal dollar, equal share, multiple-weighted, other) |
| Holding rule | OPEN (reset every rebalance, or fixed shares between rebalances) |
| Rebalance cadence | OPEN; include daily, weekly and monthly variants of the same pair as separate counted members (the standing preference for a longer holding horizon) |
| Entry and exit prices | from the declared bar time through the research kernel; the market-on-open default does not apply to an intraday rule |
| Dividends | `panel.total_return`, since the legs hold across sessions; outside `dividend_event_coverage` unknown, never zero |

## Statistic and counting

| Field | Value |
|---|---|
| Test statistic | OPEN (mean daily pair return, pooled over pairs, HAC rule per E17); costs never enter it |
| Control arm | the equal-dollar, same-close daily reset (expected zero before tracking error) |
| Family and budget | OPEN: register under `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md` once filled; every variant counts against the look budget |
| Selection | StepM across the registered variants |
| Forward confirmation | once, on the book's own unsearched span, per the evidence framework |

## Data gates and disclosures (stated now, none depends on the rule)

- Membership gap: SQQQ and others stop at 2021-12 in the stage 2 membership table; SDS and TZA ETF rows missing (todo 766 part 1). The test is scope C for 1d and scope B for 5m under the materiality rule; the gate is decided by that rule, not by completeness.
- Key-change month holes (data adjacency register; not rechecked 2026-12-19): about one month per lineage join, disclosed with the count of joins in the pair list.
- Reverse splits: SOXS six, TZA five, FAZ four, SPXS two (fact-check log not found on main 2026-12-19; not rechecked); a split-adjusted series is required and the join scale breaks are checked against the split rows before a break is called uncovered.
- Multiple history: UVXY 2x to 1.5x and SVXY -1x to -0.5x at the close of 2018-02-27 (SEC 8-K); the rule uses the factor in force on each date, not the current one.
- Verified flag: rows with `verified: false` in the drafted tag migration are not claims about the fund; the pair list excludes a leg until its row is verified.

## Not available, so not claimed

Borrow cost, borrow availability and rebate are not held by the system. The result is a gross spread. Promotion needs positive net expectation, which cannot be judged until a borrow source exists; the registration says so and a pass is a pass of the gross test only.

## Failure shapes to show

A sustained one-way move with unreset shorts, a reverse split inside a holding window, a fund liquidation (terminal event), the legs' different session coverage, and a pair whose mirror leg is missing on a date (the pair is dropped for that date, never filled).

## Checks before the first run (none reads a target)

1. Every leg resolves through the tag read and the lineage, with the count of instruments per fund.
2. The split table covers each fund's known reverse splits.
3. The membership gap is sized by the materiality rule and written down.
4. The OPEN fields above are filled and the spec hash is recorded.
