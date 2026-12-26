---
objective: O2
status: pending
priority: P2
filed: 2026-10-08
source: plan 185-51 (todo 515 option 1; 185-47 admission sweep note on ELE, IESC, MSM, TIGO)
owner: one data-layer plan (schema, d2-v2 rule, research kernel), then release CTVA's hold
---

# Spin-offs as a recorded distribution, not a split

## What

`corporate_action` admits only split, reverse_split and void, so a spin-off reads as a loss in every target, the 442 one
included. CTVA is held since 185-51 (`bar_hold_current` `72cc2b5e-8af7-4ade-b3da-0a869dc53b41`, reason
`unclassified_rescale`, factor 39/7): one Vylor share per CTVA share, distributed 2026-10-01; its wrong split row
(`90c2dc47`) is voided and it has no canonical 1d bars or membership. The share count did not change, so the raw closes
are the right series. HON (2026-06-29) is a real 1-for-2 reverse split (`f7cd5683`, do not void) on the same morning as
an unadjusted HONA distribution, one per two HON shares; the stored series steps -51% where the holder lost 3.5%.
Examples of other distributions: ATRO, ABT 2013, DELL 2021, HPQ 2015, POST 2022, XPO 2021.

## Decision and order

Whether this is done before the dividend rebuild and the Part C pin is decided when the spin-off count among members
(`logs/lead/516-spinoff-count-1224.md`, in progress) arrives. The mapping, ELE/IESC/MSM/TIGO and effective-date items are
closed (fe47d2f0a).

1. Read the count: how many member-months, how large.
2. `spin_off` action type on `corporate_action` (CHECK, append-only) with the distribution ratio, ex date and, when
   known, the distributed value. The split rule never applies it as a split; dates before the ex date keep the
   observations fetched before the vendor restated them. Volume is never rescaled.
3. Research layer: a return spanning the ex date takes the distribution as a total-return event
   (`panel.total_return`); with no value recorded the return is unknown, never zero. Kernel edits run `tools/gate.py`.
4. Release CTVA (`ops_split_detect.py --release-hold`, daily dry run, apply, D7 checks).
5. Keep HON, and SCCO's hold, out of any forward or confirmation read that crosses them until recorded.

- [ ] XLF 2016-09-19 (real estate shares, 4.44 a share, Massive only) reads as a -20% day in `total_return`; found 2026-12-26 by the todo 858 design.
- [ ] Lead ruling 2026-12-23: the distribution mask comes from the spin_off action type on `corporate_action`, not a second
      `distribution_event` table; `sweep_dispositions.csv` is not a source (it mixes real moves, reversals and coverage
      holes with distributions).

## Done when

The action type is applied and read by the research layer, or the count shows it is immaterial and that is recorded.

## Count and lead ruling, 2026-12-24

Count (`logs/lead/516-spinoff-count-1224.md`, 2004 to 2025): 94 spin-off events on 84 member names found, a lower bound
(filing route recall about 40%, rough true count about 350). Median step -17%, 27 at -30% or worse. Share of member
name-sessions: targets 0.002%, longest feature window 0.33% (about 1% allowing for misses). Ruling: disclose in the 442
registration entry, no fix and no pin move before 442. Also found: 87 unadjusted Massive stock dividends (34 names,
median -4.7%), and HPQ has no bars before 2015-10-19 (identity hole; other names unchecked). Any feature fix lands
before the dividend rebuild (846 step 6, now after the 442 read).
