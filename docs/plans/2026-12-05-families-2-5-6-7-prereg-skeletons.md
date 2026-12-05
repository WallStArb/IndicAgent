# Pre-registration skeletons: queue families 2, 5, 6, 7

Status: DRAFT 2026-12-05, unapplied; in docs/plans since 2026-12-05 (lead indicagent-e2's ruling); written by indicagent-61 for lead indicagent-e2 (queue item 2). Nothing is filed or counted. Every number that is not a data fact is a design choice declared before any return is read; no value of any member below has been joined to a return. Form: `docs/plans/2026-12-04-family1-short-interest-prereg-draft.md` (family 1). Queue entries and the minimum detectable effects: `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`.

Machine form and spec hashes: none of the four can be hashed honestly today, and a hash of a placeholder would be worse than none. The hash covers every field, so it exists only once the fields it names exist:

| Family | What the machine form still needs | Hash |
|---|---|---|
| 2 | an event-table panel field (item 2.02 filing dates) and its window kernel; neither exists | not computable |
| 5 | a divergence kernel in the kernel registry, and `config_projection_hash` of the source tf's provenance config (a live value from the sweep's APR snapshot) | not computable |
| 6 | the semivariance kernels in the registry and the same provenance hash | not computable |
| 7 | the grammar's registered configuration and the fixed in-fold selection rule (todo 440) | not computable |

Each skeleton lists what to write the day the dependency exists. Family 1's draft specs (`research/specs/short_interest_h21*.yaml` on `wip/short-interest-pit`) are the only hashed ones because their members need no new registry entry.

## Family 2: earnings announcement premium

1. Scope: one member. Names earn a premium in the announcement window (Frazzini and Lamont 2007; Bernard and Thomas 1989 for the retired drift). The EPS-surprise drift member is out (restated statements, owner ruling). Opposite-sign finding: counted, never promoted.
2. Event and dating: an event is an 8-K carrying item 2.02, dated by its `filing_date`, available at the end of that date (a date, not an acceptance time; the time of day is unknown, so a filing after the close and one before the open are the same event). The window is the 3 sessions from the event's next open (day 0 is the first session whose open follows the filing date). Window length 3 is a design choice, pinned, never swept.
3. Statistic: per name-quarter, the indicator of being inside the window at each session d; the member is the cross-sectional rank of that indicator at decision time (construction R1), sign +1, horizon 1 session, so the target is the open-to-open return of the window sessions. A name with no event in the last 63 sessions carries 0.
4. Held data and span: `filings_8k_text` is empty for 2005 to 2009 and 2013 to 2019 (vendor depth, confirmed by re-query 2026-12-05). Scored sessions are 2010 to 2012 and 2020-01 to the vintage end. About 36 quarterly clusters (12 + 24), not the 84 the queue table first stated.
5. Minimum detectable effect: z 4.26 x 1.5 percent cluster-mean sd / sqrt(36) is about 1.06 percent excess over the window; the published prior is about 0.7 percent. The family cannot clear the bar on held years if the prior holds, so p is 0.10 (down from 0.15), and the registration states it.
6. Looks: 1 member x 2 panels = 2 series on vintage_1 (about +2 on the 4,902 of family 1; the bound stays about z 4.26).
7. Data gate: item 2.02 found for at least 80 percent of universe name-quarters in the held years; the share by year is reported; no item 2.02 in a held year for a name that reported (checked on 20 names against the filing index by hand) closes the parser.
8. Kill: no-look gate fails; not in the StepM rejection set; net expectation at or below zero after measured spreads. Forward: none held after the Massive lapse and EDGAR is closed, so a detection waits.
9. Interim forbids: no event date joined to a return before the registration is filed; no window length, sign or member chosen from a result.
10. Build before the machine form: the item 2.02 parser over `items_text` (event dates only, no values), an `earnings_events` table (single writer, insert-only), and the window kernel. The parser's precision and recall are audited on a hand-labelled sample of 200 filings before any look.

## Family 5: cross-timeframe divergence

1. Scope: the divergence framing, not a generic combination. When an intraday feature's read disagrees with the same concept's 1d read, the coarse read wins over the next days. Prior: judgment (horizon-specific traders disagree); no published number.
2. Member: divergence = rank(1d read of concept c) minus rank(5m read of the same concept c, daily aggregate at the session close), sign +1 (the coarse read wins), horizon 5. The `ctf_*` columns, which read a higher tf, are excluded.
3. Concepts: two, named in the registration from the concept list before the sweep result is read. The momentum concept is a given (measured cross-tf rank correlation about -0.004 between 1d and 15m, which leaves room); the second is chosen the same day, from the concept list, by this rule: the concept with the most 1d and 5m cells in the sweep's panel, so the choice reads no IC. If either is chosen after the sweep is read, the selection is `informed_by` the sweep and says so.
4. Looks: 2 concepts x 2 panels = 4 series. Minimum detectable IC 0.004 (h 5, T about 4,700), which is below the sweep's own noise floor, so a hit is likely to read the sweep's overlap; no-look item 5 below measures that.
5. Data gate: the all-timeframe sweep's scope-all intraday `feature_vectors` exist and pass the data gate; the per-session rank correlation of the divergence with each of its two legs and with the sweep's selected cells is reported (reads no return); a divergence that is more than 0.8 correlated with its 1d leg closes the family before any look.
6. Kill: no-look gate; not in the StepM rejection set; net expectation at or below zero.
7. Interim forbids: no divergence is joined to a return; the sweep's selected cells never tune the member.
8. Build before the machine form: the divergence kernel over two tfs (small), its registry entry, and the source tf's provenance hash.

## Family 6: realized skewness and semivariances from 5m

1. Scope: two members on the daily clock from 5m log returns over the past 5 sessions: RSkew (sign -1) and the normalized difference of realized up and down semivariance (sign -1). Prior (not evidence): Amaya, Christoffersen, Jacobs and Vasquez (2015), 19 bp a week, t 3.70, and the working haircut halves it (about 9.5 bp). Against: published predictors decay (McLean and Pontiff 2016).
2. Definitions: RSkew over a 5-session window = sqrt(N) x sum r^3 / (sum r^2)^1.5 over all 5m returns, N their count; the semivariance difference = (RS+ minus RS-) / RV with RS+ the sum of squared positive returns and RS- the sum of squared negative returns. Overnight gaps are not in a 5m return (`ret_skew_z` and other seen corpus columns are not read by these members).
3. Looks: 2 members x 2 tier panels (point in time and core) at h 5 = 4 series. Minimum detectable IC 0.007 (h 5, T about 2,000 from 2018).
4. Seen data to disclose in the registration: corpus `ret_skew_z` has seen IC; todo 445's counted 5m look read 240 features at 2 horizons on 233 names; the jump-diffusion decomposition is dead.
5. Data gate: the readiness note's tier-side conditions (`docs/ideas/2026-11-15-item5-realized-semivariance-readiness-note.md`), met by the scope-all corpus; 5m session completeness (`max_missing_session_fraction` 0.01, `min_session_bar_fraction` 0.9) on tier name-years; one price and volume basis over 5m.
6. Cost arithmetic stated in the registration: weekly turnover costs 6 to 20 bp against about 9.5 bp net, so the family is ranked low on S and a detection must beat that after the measured tier half-spreads.
7. Kill: as in the note; not in the StepM rejection set; net expectation at or below zero after the measured spreads.
8. Interim forbids: no kernel output is joined to a return; no window, sign or member is changed from a result.
9. Build before the machine form: the two kernels (small) in the kernel registry and the source tf's provenance hash.

## Family 7: `generated_family` grammar (todo 440)

1. Scope: a registered grammar over daily OHLCV with in-fold selection, to find timing the named families miss. No prior, by design.
2. Registration fixes, before any panel is read: the grammar (terminal set, operator set, maximum depth and size), the enumeration order, the selection rule inside each fold (the criterion, the fold structure, the number selected), the panel set, and the seed. A configuration is one attempt on one panel; looks are about 2 series (one per panel), the cheapest in looks per idea screened because the selection happens inside the fold and only its out-of-fold series is counted.
3. Gate: a failed H0 battery at the grammar size refuses the run, and the in-fold selection must be fixed before the panel is read. No grammar configuration is added after a result.
4. Cost: the largest build (lazy enumeration, per-fold sufficient statistics) and a long heavy slot; one heavy job at a time.
5. Kill: refusal by the battery; not in the StepM rejection set; net expectation at or below zero.
6. Interim forbids: no enumerated expression is evaluated against a return before the registration is filed; the grammar's size is not tuned to a result.
7. Build before the machine form: the grammar module, the registration table, the per-fold selection rule, and the battery cell for the grammar size.

## Ledger entries (drafts, not filed)

Each family takes the next free methodology-change entry when filed, written before any real-data result. Looks added to the vintage_1 selection universe: family 2 two series, family 5 four, family 6 four, family 7 about two. Adoption is the owner's line after the counted all-timeframe answer lands, as for family 1.
