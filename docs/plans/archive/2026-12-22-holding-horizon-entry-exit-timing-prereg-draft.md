# Pre-registration draft: entry time, exit time and names per side for family 1 (and the horizon grid for slower books)

Status: DRAFT 2026-12-22, amended 2026-12-23 (09:31 and 09:35 entries, owner), unapplied; nothing counted, nothing filed, no spec on disk, no return of this grid read. Every number is sourced from a file named here. Form: `docs/plans/archive/2026-12-19-auction-to-auction-hold-prereg-draft.md`. Governing rules: E17, E18, `.claude/rules/research.md` (executable returns only, controls never members, costs never enter a test statistic; promotion needs positive net expectation). Origin: owner words 2026-12-22 via the chief, "maybe it needs to optimize entry times, exit times, number of stocks to buy or sell etc", and `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md` ("Holding horizon and entry and exit timing study"). Earlier iteration text is read at git 708f3fe09 (`docs/plans/2026-09-29-family1-iteration-{2,3,4}-*.md`, archived).

## 1. Question

Family 1 buys the top and sells the bottom of the slot alpha. Three choices were never searched on a counted basis: when to enter, when to exit, and how many names to hold per side. This draft declares one grid over the three, run through the research runner, so every cell is a counted look on the search data before 2025-12-24 and the selection is made by StepM over the whole grid, never by reading the best cell.

This is not a free screen. A cell reads returns on the search data; its look is charged whether it is read, refused or dropped.

## 2. Already measured (disclosed; nothing here is re-derived)

All of it ran outside the runner on the 233-name panel (and the 201-name replication where stated), in sample, with raw or residual returns as each source says. The research rows are void (owner reset 2026-10-30; ledger 2026-12-03b), but the exposure is real: this hypothesis is not fresh.

Exit times, opening slot, entry at the 09:30 open (iteration 4, lines 65-79): E per unit traded at keep 0.1, mean of the two members, 1.42 at the 10:00 exit, 1.17 at 10:15, 1.09 at 10:30, 1.01 at 11:00. The 09:35 value is 101 to 109 percent of the 10:00 value in every member and keep (lines 66-67): the path is flat to 10:00 and gives back about a fifth just after it. The same table pairs each exit with half of the median 5m half-spread (1.93, 1.51, 1.51, 1.21 bp) and nets to -0.51, -0.35, -0.42, -0.20.

Closing slot entries (iteration 4, lines 81-86): 15:30, 15:40, 15:45, 15:50 to the close, E 0.61, 0.52, 0.48, 0.39; 59 to 69 percent of the 15:30-to-close P&L arrives after 15:50 (line 69-70). Closing-slot timing is outside this draft.

Names per side (keep), horizon 2, every slot traded (iteration 2, lines 51-59): E at keep 0.5, 0.3, 0.2, 0.1, 0.05 for `same_slot_mean5` is 0.100, 0.129, 0.159, 0.210, 0.253, turnover 25.9 a session, Sharpe 5.2 down to 2.9. By slot (iteration 3, lines 19-24): opening slot E 0.72 at keep 0.5 and 1.52 at keep 0.1; closing slot 0.28 and 0.63. Replication on 201 other names (iteration 3, lines 114-125): opening slot E 1.17 and 0.98 at keep 0.5 (mean5, mean20), 1.79 and 1.90 at keep 0.1; closing slot 0.62 and 0.55, 1.28 and 1.13; E rises from keep 0.5 to keep 0.1 in both members for both slots. The 30-cell conviction grid also crossed a slot-dispersion gate (iteration 2, lines 21-24, 64-66), which this draft does not use. Book sizes: about 95 names a side at keep 0.5 on the 233 names (iteration 3, line 221), so keep 0.1 is about 19 and keep 0.05 about 10; iteration 2 line 70 gives about 11 at keep 0.05.

Holding horizon: iteration 1 read the full-session hold across all slots (E about 0.02 at horizon 26, per the hold prereg section 4 disclosure and iteration 2 lines 12-14); corpus IC was flat per square root of horizon at 10 sessions and horizons of 20 to 60 sessions were never measured (idea doc, "What is known"). The 442 book is a daily h = 5 book whose horizon came from the path to the first book, not a sweep.

Never measured, verified by reading the three iteration documents:
- Any entry later than the 09:30 open for the opening-slot weights. Iteration 4 measured the opening slot only as the cumulative return from the 09:30 open to each 5m bar through 11:00 (lines 22-26); it never started a position at 09:45, 10:00, 10:30 or 11:00. By its path (flat after 09:35, a fifth given back after 10:00) the cells that enter at 09:45 or later and exit by 11:00 sit where the opening-slot path is flat or negative; that reading is a prior from seen data, not a result of this grid.
- Any exit later than 11:00 for the opening slot, other than the full-session hold at horizon 26 (the auction hold, a separate prereg).
- A 15:45 exit as against the close.
- Fixed names per side (a count instead of a fraction), at any keep.
- Keep 0.25, and any keep crossed with a later entry or exit.
- Any holding horizon of 10 sessions or more for a book (queue study section).

## 3. Hypothesis, sign, members, target (declared before any return of this grid is read)

- Hypothesis: the opening-slot alpha (the family's `same_slot_mean5` and `same_slot_mean20`, weights fixed before the open from prior sessions) earns a positive residual return from entry to exit, and the entry, exit and keep that maximise it differ from the 09:30 open, the 10:00 exit and keep 0.5.
- Sign: positive on every series. An opposite sign is counted and never promoted or flipped.
- Members: `same_slot_mean5` and `same_slot_mean20`, both in every cell.
- S1 target: the runner's residual return (factor_spec on the search data), entry at the open of the entry row, exit at the open of the exit row, or at the session's final close for the close exit (executable returns only, no close to close). The weights are the opening slot's, placed on the previous session's row 25 as the family does, and do not change with the entry time. Only the entry row and the exit row move. This is the clean test of timing; the other reading, entering at 10:00 on the 10:00 slot's own alpha, is a different series (the slot 1 book) and is not declared.
- Panel: the 233 compute-eligible names on the 15m grid, scored span 2010-01-04 to 2025-12-23, the same coverage floor of 20 names and the same E17 timing statistic and HAC t as the other family 1 series. Search data before 2025-12-24 only; the 33 tape sessions (2026-03-11 to 2026-12-03) are confirmation data and no cell reads them (design `docs/plans/archive/2026-12-22-family1-slot-subset-construction-design.md` section 7).

## 4. The grid

Entry grid: 09:30 (the open, 15m row 0), 09:31 (1m bar), 09:35 (5m bar), 09:45 (15m row 1), 10:00 (row 2), 10:30 (row 4), 11:00 (row 6). Exit grid: 10:00, 10:15, 10:30, 11:00, 15:45 (open of the last 15m row, a continuous-market exit) and the close (the auction print). The exit must come after the entry. No other 1m or 5m entry or exit is declared: iteration 4's 5m path says the entry-side action is in the first five minutes, and a finer path is a separate entry if a later read wants it.

The 09:31 and 09:35 entries (owner, relayed by the chief about 00:00Z and 00:08Z 2026-12-23: entry may be later than the open, about 5 minutes after, use the 1-minute data, and recheck on more than the 33 tape days) price the entry at the open of the bar starting at that minute and exit on the same 15m opens as the rest of the grid, so they differ from the 09:30 cells only in entry. The 5m bars are canonical; 1m is not (`.claude/rules/market-data.md`), so the 09:31 cells read a source that no counted test has read: its load (todo 831: loader and migration 694 on main, neither applied nor run; heavy slot), its coverage of the 233 and the 201 names over the scored span, and its adjustment basis against the 15m exit prices are all unchecked and are conditions of filing those 12 series. Stored 5m coverage of the same names is not checked either. 2026 minutes stay unseen. `scripts/ops/bars/ops_minute_cache_load.py` defaults to a start of 2025-09-29 and to compute-eligible names, so the scored span needs `--start`, and the 201-name replication needs `--symbols`.

Conditions on the 09:31 and 09:35 series before any of them is counted:
- Entry prices are needed for the whole panel the S1 fit reads, including its trailing window before 2010-01-04, not only the scored span: the factors and loadings come from the panel's own returns.
- A missing entry price is not neutral. `timing.timing_series` scores a non-finite target as 0 while the weight stays, so a name with no 09:31 trade or no 09:35 bar would be silently flat. The rule (drop the name before weighting, or another) and a coverage threshold are declared before filing.
- On every name-session used, the 09:30 open from the finer bars equals the stored 15m open, so a 09:31 or 09:35 cell differs from the 09:30 cell only in entry. The cache checks compare sampled closes at 1 percent and no opens, which does not show this.

Block A, entry by exit at keep 0.1 (the keep of the auction hold and of iteration 4's timing rule): 09:30, 09:31, 09:35 and 09:45 entries with six exits each, 10:00 with five (10:15 to the close), 10:30 with three (11:00, 15:45, close), 11:00 with two (15:45, close). 34 cells.

Block B, names per side at the two anchors (09:30 entry with the 10:00 exit, and 09:30 entry with the close exit): five gate levels, keep 0.5 (no gate), 0.25, 0.05, and a fixed count of 5 and of 20 names per side (keep 0.1 is in block A). 10 cells.

Fixed counts: each side takes its top-ranked names by the same rank-over-volatility weights as the keep gate, up to the count, each side scaled to 0.5; a session with fewer valid names than the count on a side has no position. Counts 5 and 20 only. A count of 10 is dropped as a near-duplicate of keep 0.05 on the 233 names (about 10 a side, iteration 3 line 221 and iteration 2 line 70), and 20 is close to keep 0.1 (about 19) but is kept because on the 201-name replication keep 0.1 is about 15 a side and a count removes the panel-breadth change from the replication.

Block C, holding horizon in sessions for slower books (the 442 combined-feature book first, then any later book): 1, 2, 5, 10, 20, 40, 60. The 442 book is already h = 5, so six new horizons a book. Not charged by this draft: each new horizon needs its own attested null battery (about 35 hours a horizon, idea doc item 4) and the heavy slot is held until after the 442 counted read, so block C is filed as its own entry per book. The first step is the cheap one in the idea doc: extend the IC measure's term structure to 20 to 60 sessions as a screen, a read and not a test. Entry and exit offsets inside a session (blocks A and B) apply to a slower book as entry on the rebalance session at a declared time and exit by the same rule; they need the book's own forward runner and are not declared here.

Entry and exit are timing of the same weights. Costs differ across cells and are not in the statistic: later entry pays a continuous half-spread where the open pays none, and measured half-spreads fall through the morning (233 names: 4.8 bp at 09:45, 3.9 at 10:00, 3.0 at 10:30, 1.9 midday, iteration 3 lines 148-156; 2026 quotes, a quote snapshot). Net expectation enters at promotion only.

## 5. Looks declared

Cells: block A 34 plus block B 10 = 44 cells, two members each, one sign: 88 series. Three cells are already declared by the construction work (`docs/plans/archive/2026-12-22-family1-slot-subset-construction-design.md` section 1, line 9, and the auction hold prereg section 4): the 09:30 entry with the 10:00 exit at keep 0.1 and at keep 0.5, and the 09:30 entry with the close exit at keep 0.1. Those 6 series are charged once, in whichever entry is filed first. New here beyond those six: 82 series; this entry charges 82, plus any of the six that no earlier entry has charged (88 if it is the first).

Where they enter: each series joins the shared StepM universe (the search data before 2025-12-24, `vintage_1` in the older text), is added to `n_looks` and to the StepM rejection set, and a dropped or refused cell is still a counted attempt (ledger form 2026-12-15d, count measured on the pinned head). Count at filing: the measured count on the pinned head, plus this entry's charge. The kill test (`docs/plans/archive/2026-12-22-timing-kill-test-prereg-draft.md`) gates this grid and adds 2 looks first, so from 1,897 (1,896 in the 2026-12-16a sweep plus the 442 book) the earliest filing is 1,899 plus 88 = 1,987. If another entry has charged the six by then, it is that count plus 82. The cells are strongly dependent (same weights, nested return paths, overlapping names), so StepM can price them below the Bonferroni bar of about 4.1 at 1,987 looks, but the draft charges the full count and claims no credit for dependence.

Replication: cells that StepM selects on the 233 names are replicated once on the 201-name list the hold prereg fixes (section 5, list file `logs/lead/replication-names-20261220.txt`, drawn with seed 20261220). Each replication read is a look charged when it is read, at most one a selected series, and its pass rule is the hold prereg's: E at least 0.40 of the 233 result, HAC t at least 3 and above the E17 critical value, a positive sign in each sub-period with at least 20 names. They are not counted in advance because the number selected is not known.

Forward span: E18 rule 4 and UD-20, price-only family 1 keeps the 2025-12-24 start; a selected cell is frozen and confirmed once on data after its freeze date. No look at that span before the freeze.

## 6. Control and null

- The 09:31 and 09:35 cells price entries inside a 15m bar, which a 15m null simulation does not contain, so a sub-bar null design comes before their pass records.
- E17 H0 battery: every distinct configuration (entry row, exit row, keep or count) needs a pass record before it is charged (todo 442 item 2). The slot-subset battery of the 457 design scores configurations inside one simulation sharing the panel draw and the S1 fit, so adding configurations is cheap next to panel generation. Recommendation: widen the 457 battery's configuration list to this grid at step 3 of the 457 build, declared now, so one battery run covers it.
- Placebo control, never a member: at three anchors (09:30 to close at keep 0.1, 09:30 to 10:00 at keep 0.1, 10:00 to close at keep 0.1) the same weights with names permuted across the cross-section within each session, seeded, 1,000 permutations. It shows how large a cell's E17 statistic gets with no name information and checks that the timing and the keep gate alone do not produce edge (a concentrated book on 5 names is noisy, not biased, but the permuted null shows its spread). A placebo series never enters the StepM universe or `n_looks`.
- Overlap: horizon 26 entries stay within a session. The rows share the existing overlap rule; the StepM attestation covers h = 5 and the family 1 session-level cells were attested at horizon 2, so the battery's per-configuration pass record is the attestation for these.

## 7. Power note

A synthetic power script is owed and not written: a script named holding_horizon_timing_power under scripts/research, built on the pattern of `scripts/research/earnings_premium_power.py` (no database, no return, tested against a seeded simulation). It states, at 1,987 counted looks, the critical value with a known and with an estimated spread, and the detectable E at 80 percent power for each cell class: sessions 3,767 tested (1,006, 1,258, 1,503 by sub-period), the hold prereg's per-session spread of 13.6 bp (opening slot, keep 0.5) and 27.4 bp (keep 0.1) for slot returns and 39 to 50 bp for the close-exit hold (hold prereg 3b), and a spread for a 5-name book scaled by the square root of names per side. The hold prereg 3b already shows the close-exit hold at keep 0.1 reaches t = 3 only at E of at least 1.10 per unit traded and has 80 percent power only at 1.41, the 10:00 level; later entries earn less of the opening move by the iteration 4 path, so most of block A is underpowered by construction and the draft says so before the count is spent. By the same path the 09:35 entries should be among the weakest: the cumulative return at 09:35 is already 101 to 109 percent of the 10:00 value, so a 09:35 entry starts after the move (a prior from seen data). Nothing before 09:35 was measured on 1m bars, so the 09:31 cells have no prior beyond that path. The script's output decides whether block A is declared in full or cut to the cells the power can resolve; that decision is the lead's, before filing.

## 8. Order

1. No-look work: the 1m load and the 1m and 5m coverage check of section 4; the power script and its test; the grid's spec list; the entry-row mechanism design (open list item 1).
2. The kill test (`docs/plans/archive/2026-12-22-timing-kill-test-prereg-draft.md`), which gates this grid (lead ruling 2026-12-22); then the auction hold's step 1 verdict (`docs/plans/archive/2026-12-19-auction-to-auction-hold-prereg-draft.md` section 6). If the hold parks on the auction gap, every cell that enters at 09:30 or exits at the close prices an auction print the hold prereg judged untradable and is parked with it; later-entry cells exit on a continuous quote and are judged on their own.
3. The E17 battery for the 442 book (about 47 hours from 09:40Z 2026-12-22) and then the Part C rerun (about 35 hours), per `logs/lead/family-queue-1222.md` "Heavy-slot horizon". Nothing here edits a module their closures hash; family code goes on a `wip/` branch.
4. Todo 457 lands (slot-subset mask and keep gate in the runner) with the entry-row field (15m, 5m and 1m entries) and the fixed-count gate added, and the battery widened to this grid.
5. Ledger entry declaring the looks of section 5; then one run on the 233 names; replication of selected cells once; forward span once. Block C is a later entry per book, after the 442 counted read and its term-structure screen.

## 9. What is not claimed

- No edge, no sign, no cell is expected to pass; the section 2 path is a reason to expect the early-entry cells to be flat, not a result.
- No selection by cost. A cell that wins on E and loses net at the measured half-spreads is a finding about the edge, not a book.
- Nothing about the closing slot's own timing, 1m or 5m timing beyond the 09:31 and 09:35 entries, the slot dispersion gate, name liquidity cuts or any slot other than the opening one.
- Nothing about 2026: the 33 tape sessions and every date from 2025-12-24 on are confirmation data and are not read.
- The earlier outside-the-runner iterations are not evidence for any cell; their own conclusion, that no standalone slot book clears measured cost, stands as recorded.
- Block C's horizons for a slower book are a declaration of a grid, not a look; none is charged by this entry.

## 10. Open list

| # | Item | Decides |
|---|---|---|
| 1 | The entry-row mechanism. The 457 design places weights on the slot's own row (`trade_slots`, design section 3), so entry at 09:45 or 10:00 on the opening alpha needs an `entry_row` offset spec field and a target from that row; without it only slot-aligned entries exist and the cells would be the slot 1 and later books, a different series. The 09:31 and 09:35 entries also need a target priced from a 1m or 5m bar on the 15m panel. | lead (design, before the 457 build step 1) |
| 2 | The fixed-count gate (count 5 and 20) as a second gate type beside `keep`, with its validator. | lead (design) |
| 3 | Widen the 457 battery configuration list to this grid, or run a second battery. Recommendation: widen at step 3. | lead |
| 4 | The power script result: declare block A in full or cut cells the power cannot resolve. Recommendation: cut to the cells whose detectable E is within twice the 10:00 level. | lead, after the script |
| 5 | Filing order against the auction hold, short interest and the other pending drafts, which fixes the `n_looks` baseline (1,987 at the earliest, section 5). | lead |
| 6 | Whether a wider 1m or 5m grid and the closing slot's timing get their own entry later. | lead |
| 7 | Whether a family 1 grid that charges 82 to 88 looks against a bar near 4.1 is worth the slot, given the iteration 4 path. Recommendation: file only after the power script and the hold's step 1 verdict; if the hold parks, file later-entry cells alone or park the draft. | owner (spend of the search budget on a seen hypothesis) |
| 8 | Block C: the slower book's horizon grid, one entry per book, after the 442 counted read; the term-structure screen to 60 sessions first. | owner rules the first step; lead sequences |
| 9 | Ledger entry text and the owner's registration. | owner confirms; lead drafts |

## 11. Draft ledger line (not filed)

Draft ledger entry, written before any real-data result: "Registration of family 1 timing and breadth grid on the shared StepM universe (the search data before 2025-12-24). Counted design choices: opening-slot weights fixed, entry in {09:30, 09:31, 09:35, 09:45, 10:00, 10:30, 11:00}, exit in {10:00, 10:15, 10:30, 11:00, 15:45, close}, keep 0.1 (34 cells); at 09:30 entry with exits 10:00 and close, keep in {0.5, 0.25, 0.05} and a fixed count in {5, 20} per side (10 cells); two members, sign positive, S1 target, E17 statistic. Adds 88 series, less any of the 6 shared with todo 457 and the auction hold that an earlier entry has charged, to the selection universe, whose ledger count at filing is [read at pinning, 1,897 if first] and becomes that plus the number added; a dropped or refused cell is still a counted attempt. Placebo controls (permuted names) at three anchors are not members. Replication on the 201-name list is charged when read. Earlier outside-the-runner looks (family 1 iterations 1 to 4, the conviction grid, the opening slot path to 11:00, the closing entries) are disclosed as in section 2. The 33 tape sessions and every date from 2025-12-24 are not read. Not claimed: any edge, cost clearance, the closing slot, any other 1m or 5m timing, or the horizon grid of block C."
