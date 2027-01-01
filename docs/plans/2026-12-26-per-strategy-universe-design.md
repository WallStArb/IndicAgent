# Per-strategy universe: design

**Status:** proposed 2026-12-26, nothing built; decision 1 and its predicate adopted (ledger 2026-12-26b), decisions 2 and 3 open. Owning todo: [837](../../.planning/todos/pending/837-5m-tier-floors-to-10m-and-5m-with-a-25m-book-floor.md).
No return was read and no look taken. Counts marked (day files) used closes and volumes to 2026-12-23, after `oos_start`, for dollar volume only; only counts were printed.

Owner 2026-12-26, relayed: "we should have many names in our universe volune as a filter doesnt apply to all strategies especially domething like daily leadlag or relative value pairs etc"; then "if we have all active lusted stocks that shouldcbe like 8000 live nanes".

## The rule

1. One broad monthly table says which securities have usable data. It is the same for every strategy.
2. Each family spec declares which of those names it trades, from facts known at the month-end.
3. The declaration is fixed before any real read, is part of the spec hash, and each one tried is a counted look.
4. A spec that reads one name's price to predict another's must first pass a stale-price null test.
5. Cost and capacity are charged per name at promotion, never in the test statistic.

## What exists today

- `universe_membership` holds one row per member per month-end, dead names included: 1,042,561 rows, 12,857 securities, 278 months. The rule: common stock, ADR or ETF; a bar on the day; close of $1 or more; 60 sessions of history; median daily dollar volume of $1M to enter and $0.5M to stay.
- Each row already stores the dollar volume, close, type and session count it was decided on.
- So the daily research universe is already wide. The daily blend (todo 442) uses all of it, 5,567 names in November 2025. The $25M figure binds in two other places: the 5m tier, and the promotion floor of ledger 2026-12-19a (declared as a `book_eligible` column, not built).
- A spec picks one of seven fixed universe names. It cannot state its own floor, and `spec.py` refuses the $25M tier on a daily panel (todo 847).
- The runner has no pairs construction (idea notes section 9, part B), and neighbour lead-lag was dropped on cost. This design permits such tests; it does not revive one.

## How many names are listed

Source for the first four rows: the Massive active-tickers capture of 2026-12-26, joined to 90 day files ending 2026-12-23. ETF includes the vendor's ETS and ETV types.

| | Common | ADR | ETF | Total |
|---|---|---|---|---|
| Listed | 5,274 | 377 | 5,859 | 11,510 |
| Pass everything except dollar volume | 4,375 | 329 | 5,532 | 10,236 |
| And at least $0.1M a day | 3,900 | 267 | 3,848 | 8,015 |
| And at least $1M a day (entry floor) | 3,268 | 215 | 2,198 | 5,681 |
| `universe_membership`, 2026-10-30 | 3,499 | 155 | 2,359 | 6,013 |

With preferreds, warrants, units, rights and funds the capture lists 13,266. Operating companies alone are 5,651, so 8,000 is not the count of listed stocks; it is close to stocks plus ETFs above $0.1M a day. Dropping the dollar floor adds 4,555 names, 3,334 of them ETFs, many of them near copies of each other.

Why the sources differ:

- Membership (6,013) sits between the entry count (5,677) and the stay count (6,427) recomputed for 2026-10-30, as the two-floor rule should give. ADRs read lower because `security_type` calls 81 of the vendor's ADR members common stock; both types are eligible.
- The table above asks for 60 bars within 90 sessions; the real rule counts all history, so it can admit a thin name the table drops.
- `instruments.is_active` (1,529) is the old Alpaca list, not a count of listed names. The 1,510 names with canonical daily bars in the week of 12-14 follow from it: only active names are derived. Todo 650 fixes this.
- The candidate list closed on 2026-11-09, so a later listing cannot become a member under the current rule. 38 listed common stocks, ADRs or ETFs on the 2026-11-10 capture had no ticker span on 10-30 (todo 848 covers some of them).

## What carrying all of them takes

| Item | State | Added cost |
|---|---|---|
| Raw daily bars | 12,842 names loaded in the week of 12-14 | None: Massive ships one file a day for the whole market |
| Canonical daily bars | 12,990 names to 11-13, then active names only | Todo 650 (T5): about 2.5 h a night at 11,400 names, scaled from 1,500 |
| Daily features | 6,832 names in the week of 11-09; 8,556 eligible-type securities, dead ones included, were never members and have none | About a third more rows (January 2025 bar counts): roughly 10 GB on 29 GB |
| 5m bars and features | `tier_5m` only | Bars for every name (owner 2026-12-31, todo 857); features unchanged, 837 sets those floors |
| Membership rows | 223 MB | Under 1 GB |
| Splits, identity | 650 lists the open defects | More names to rule each month |

650 covers bars, splits and flags for current members. It does not cover features for never-members, listings after 11-09, or the feed after the Massive plan ends on 2027-01-09, which a wide forward universe depends on.

Panel size, derived from the 442 plan's figures: that panel is 12,857 columns, 57 GB of member data on disk (twice that at peak) and about 13 GB of memory a process. At all 21,413 eligible-type securities ever seen it would be about 95 GB, 190 GB at peak, and 19 GB a process, so two processes on this 60 GB host in place of three. A panel holds only names its spec ever admits, so most specs would be smaller than 442.

## Approaches

**A. A predicate in the spec over stored facts (recommended).** One optional `eligibility` block on `PanelSpec`, resolved where `_core` and the 5m tier are resolved today. No new table, writer or service.

**B. A stored flag or table per strategy.** Simple to query, but every new universe is a migration and a rebuild of an insert-only table, and moves the snapshot hash of every earlier book. This is the path `book_eligible` started.

**C. One lower floor for everyone.** The smallest edit, but still one filter for all: it changes what recorded specs mean and gives cost-sensitive books names they cannot trade.

Evidence for A: walking the stored dollar volumes with a $25M entry and $12.5M exit reproduces `tier_5m` exactly, 404,814 rows and no difference. So `book_eligible` needs no column, and a daily $25M universe (847) needs no rebuild.

## Design

**The data gate, one for all.** A row requires a placed identity, a resolved eligible type, a bar on the day, 60 sessions of history, and no unresolved identity or split hold. The materiality rule and quarantine stay as they are. No spec can relax any of this. Dollar volume, price level and trading frequency are strategy choices.

**The predicate.** `eligibility: {types, dollar_volume_enter, dollar_volume_exit, min_close}`. All four are required when the block is present, so its canonical form has no optional part. Values are preregistered constants in the spec, not APR keys. Membership is walked month by month as today: decided at t, effective the next month, state reset when a name leaves the table. A floor below what the table stores is refused, because the missing rows would read as "not eligible". No name lists. No sector or theme until classification has history (it starts 2026-09-25).

**What it gates.** The predicate narrows the panel's member mask, exactly as `_core` does. Signals, targets and positions then cover only eligible names, and S1 fits on names seen as eligible so far, so residuals differ between universes. That is disclosed, and it leaves the certified S1 code untouched. Liquid leaders stay in the panel because a predicate has floors and no ceilings. For pairs, both legs must be eligible.

**Hash and count.** The block joins `_OPTIONAL_PANEL_FIELDS`, so every recorded hash stays; a golden test over all files in `research/specs/` proves it. The recipe and the snapshot match check carry it too. The preregistration gives the reason for the predicate. Choosing it from counts, coverage or cost is free; running it on returns is a look, and a change after a result is a new attempt with `informed_by`. A book's families must share one panel, so mixed universes meet only in a pod. Extra looks barely move the bar (z 4.0434 at 1,898 looks, 4.0437 at 1,901); the protection is that all of them are in the StepM set.

**Stale prices.** A thin name's last trade can be hours before the close, so its price catches up later and looks predicted by a liquid one. The open-to-open target removes the simplest case, since entry is a trade after the signal. What remains is a first print that has not caught up, and S1 betas biased low, which leave lagged market return in the residual. Counting traded sessions does not help: of 1,092 members under $2.5M a day, 3 missed any session from August to October 2026. Within the day the median name under $2.5M trades in 76% of 5m slots (ledger 2026-12-19a). So, for any member that reads another name's price:

1. The signal skips one full session before entry.
2. Before registration, a synthetic battery must hold its size: true returns share market and group factors with no lead-lag, prices are sampled at each name's real last and first trade times, and the whole path runs, S1 included. A pass covers only the liquidity range it simulated. A failure means a higher floor or no test.
3. The needed input is each name's first and last regular-session trade minute, from the minute files on disk (every ticker, 2003 on). It is built only when the first such spec is drafted.
4. The run reports the share of targets missing because a name did not trade at entry or exit.

**Cost and capacity, at promotion only.** Each name is charged its own dollar-volume bucket's half-spread for the book's execution window (`docs/research/trading-cost-calibration-2026-12-19.json`), at the book's declared turnover. At the open that is 25.7 bp under $2.5M a day against 7.6 bp above $250M; replacing the book weekly costs about 26% a year against 8%. The sample is three days of 2026, so older thin names are probably undercharged. Capacity is the largest book at which no order exceeds a declared share of the name's median dollar volume: at 1%, $10,000 in a $1M name and $1,000 in a $0.1M name. A book that is selected but fails here is not promoted, and trimming its universe afterwards is a new attempt.

**Breadth and power.** More names help only as far as they move independently; residual breadth was 51 to 83 on 233 names. Narrowing costs power: a $25M floor kept 44% of members in November 2025. If Sharpe falls with the fourth root of the count, a true 0.95 becomes about 0.78 and power falls from 0.38 to about 0.16 (15.5 years). How Sharpe scales here is not measured. Going wider than today adds mostly ETFs and the dearest names, so expect little for the daily blend; the gain is for strategies whose effect lives in small names.

## Migration

Nothing lands before the 442 counted read and every replay of it.

1. **Predicate.** The spec field, the month walk, the refusals and the hash test. No migration and no rebuild. Proof: the $25M walk equals `tier_5m`; `tools/gate.py` is bit-identical; the Arm 1 report, because `snapshot.py` changes. A narrower cross-section also needs battery cells that cover its name count.
2. **Broad table.** Folded into the one reset and rebuild that 837 and 848 already need. The dollar and price floors leave the row condition, and a `stage2_member` flag keeps today's rule. A row now means "member" to the corpus universe, data gate, flags writer, reports and every recorded spec, so all of them move to the flag in the same landing. Proof: under today's inputs the flagged rows equal the current table row for row; only then do the 848 spans and new tier floors apply. Snapshot hashes move, as 2026-12-19a already declares; spec hashes do not.
3. **On demand.** Features for never-members, the trade-time input and the data gate over the added names, each when a registered spec needs it.

Todo 650 is unaffected: its capture set and `tier_5m` activation stay, and step 2 waits for its switch.

## Owner decisions

1. **Ruled yes, ledger 2026-12-26b. May a book trade names under $25M a day if its own cost and capacity clear?** Ledger 2026-12-19a says such names never reach a book, so this loosens a promotion rule. Recommended: yes. Without it the predicate still works for research, but nothing below $25M can be promoted.
2. **Carry every listed common stock, ADR and ETF in the table (about 10,800 today, no dollar or price floor) after the 442 read?** Recommended: yes, with features computed only when a spec asks. The other choice is a $0.1M floor, about 8,000 names.
3. **Admit listings after 2026-11-09?** Recommended: yes, from the daily capture, once a feed after 2027-01-09 is settled.

Dropping the `book_eligible` column needs a dated ledger amendment; it changes no floor, so it is the lead's.

Option only, not proposed: theme groups built from past co-movement (the chief's suggestion, untried, no owner ruling). They would be one more declared input, with their own looks.
