# Pre-registration draft: special situations, biotech net cash and runway (event study)

Status: DRAFT 2026-12-05, unapplied; in docs/plans since 2026-12-05 (lead indicagent-e2's ruling). Written by indicagent-61 for lead indicagent-e2. Nothing is filed or counted from this document. Every number that is not a data fact is a design choice declared before any return is read. No price or return has been joined to a setup, a control or a catalyst, and none will be until the owner adopts the lane and the lead files the registration. Form: `docs/plans/2026-12-04-family1-short-interest-prereg-draft.md` (family 1). Charter with the data facts and the no-look counts: `docs/ideas/biotech-net-cash-runway.md` (sections cited as C1 to C8). Fundamentals data layer: `docs/ideas/2026-12-05-fundamentals-lane-charter.md`.

## 1. Scope

One lane, one thesis: a clinical-stage biotech with runway of at least R quarters is an option on catalysts inside the runway, and the market pays too little for it. The unit is the setup (a name entering the state), not a cross-sectional rank. The test is an event study of setups against matched controls on payoff-shape outcomes. It is outside the IC machine and outside the vintage_1 selection universe unless the ledger entry says otherwise (an open question for the lead, section 9). Left out: any scheduled-catalyst variable (a PDUFA calendar is not held), any share-count market-cap leg beyond variant M, short interest and every other family.

## 2. Hypothesis and sign, stated before any run

Setups have a higher frequency of large forward jumps, a fatter right tail, and a bounded left tail, than matched controls over the window; the mean excess return is secondary and may be near zero. Sign: jump frequency and tail size greater for setups (one-sided); loss when no catalyst fires and drawdown are reported against controls two-sided and are not decision statistics. Published prior, not evidence: none specific to runway; the framing follows option-like payoffs of distressed or cash-rich small caps. Against, stated now: biotech returns are dominated by the 2020 to 2021 boom (half the setups arrive in 2020 to 2024), thin names carry costs the past span cannot price (C7), restated-key dropout removes distressed names in a way that cannot be signed, and a null or opposite-sign result is a counted result, never reframed into a different thesis.

## 3. Definitions fixed before any look

- Net cash, burn, runway: C1 verbatim (mean of the latest four quarterly operating cash flows; positive operating cash flow is "no burn", never divided). The cash-flow per-quarter probe (four quarterly values against the annual key) must pass before any look.
- Entry rule R = 8 quarters of runway. W = 126 sessions. M absent in the primary (no market cap). Catalyst definition (section 5) fixed by the audit. Setup start: the first session after availability (the forward date for keys first seen after 2026-11-10, filing date plus one session for the first capture's keys, with the restatement lookahead disclosed) at which runway is at least R, the close is at least $0.50, and the activity floor holds (at least 60 of the trailing 126 sessions with volume above zero in `market_data_ohlcv_tradeable`). End: the earliest of W sessions, the next report at which runway falls below R, or the name's last trade. One episode is one setup; a name re-enters only after the condition failed.
- Population: the biotech set by SIC 2834, 2836, 8731 common stock and ADR names (the SCH stand-in, C3), dead and delisted names kept with `listing_end`; no screen on returns. Setups whose window would run past `alpha.validation.oos_start` are excluded from the past span (their forward windows belong to the forward confirmation, section 8).
- Entry price: the open of the session after the start (`panel.forward_returns` convention, open to open); a setup that stops trading in the window takes the terminal return to its last traded price, with the sensitivity run at -100 percent for names whose last bar precedes a delisting and a distress 8-K (C7).

## 4. Controls and matching

For each setup, up to 3 controls on the setup date, without replacement within a date, excluding any name in a setup that date, matched on: (a) size bucket (terciles of the log of trailing median dollar volume over 126 sessions; market-cap terciles are not used because shares are unstable), (b) SIC group (2834, 2836, 8731), (c) trailing 126-session return tercile. Tie order: the lowest absolute distance in the log of trailing median dollar volume, then the lexicographic ticker. A control uses the same window and the same price floor and activity floor as its setup; a control's own terminal rule is the setup's. A setup with no control that date is kept for the setup-only outcomes and dropped from comparisons; the share dropped is reported and is a kill criterion (section 7).

## 5. Catalyst definition M and the extraction rule

Realized events only, dated from the 8-K `filing_date`, known at the end of that date and used from the next open. Classes: financing, partnership, result, regulatory, restructuring (the first-pass classes of C6a). The rule: only 8-Ks carrying items 8.01, 7.01, 1.01, 3.01 or 3.02; the cautionary forward-looking-statement section stripped before matching; a fixed keyword and phrase list per class, frozen in the registration with its hash. The rule is audited on a hand-labelled sample of 200 filings drawn at random from the held years (2010 to 2012 and 2020 to 2026; 2005 to 2009 and 2013 to 2019 are vendor-empty, C6a) before any look, and the audit's per-class precision and recall are recorded in the ledger entry. A class enters the decision statistics only if its audited precision is at least 0.8; otherwise it is reported and not used. "No catalyst fired" is the defined subset of windows with no realized event of an admitted class; it is a defined subset, not a judgement. A catalyst classifier tuned on returns is forbidden; a changed rule after a look is a counted attempt.

Audit of rule version 1 (2026-12-05, evidence in `docs/plans/archive/2026-12-05-catalyst-rule-v1-audit.md`, result in the charter's section 6b): precision 1.00 for financing, 0.92 for scheduled, 0.72 for restructuring, 0.68 for result, 0.64 for partnership and 0.56 for regulatory, recall about 0.75, from 200 hand-labelled filings with one labeller who also wrote the rule. Under the gate above, financing and scheduled are the classes admitted at version 1; the other four wait for a revised rule audited on a fresh sample. The rule as audited has a sixth class, scheduled (a dated expectation such as a PDUFA target action date or a guided readout quarter), which section 1 leaves out; whether it belongs in the catalyst set is a design choice the registration states, not a consequence of the audit.

Catalyst-dependent outcomes (outcome 3) can only be measured on the datable setups: 808 of the 1,177 at R = 8 (C6a). Outcomes 1, 2, 4 and 5 use all setups with bars.

## 6. Outcomes, statistic and the looks it costs

Payoff outcomes on the setup window against the matched controls (C4): (1) jump frequency, share of windows with a return of at least J = +50 percent; (2) right tail, the mean of the top decile of window returns and the 95th percentile; (3) loss with no catalyst, the median and the 25th percentile among windows with no admitted catalyst; (4) the share ending below -50 percent and the mean maximum drawdown; (5) excess mean return over controls, secondary.

Decision statistics, one-sided in the stated direction: outcome 1 (the difference in jump frequency) and outcome 2's two statistics. Outcomes 3 to 5 are reported, with the same correction applied for transparency but never promoted alone. The test: difference of setup and control statistics per calendar quarter, clustered by quarter, studentized by a block bootstrap over quarters (block 4 quarters, 2,000 resamples, seed fixed in the registration).

Looks and correction, counted before the first look:

| Axis | Count |
|---|---|
| Variants (cells) | 3: the primary (R 8, W 126, runway only), M 0.5 (names whose shares are stable), W 63 |
| Statistics per cell | 8: jump frequency; top-decile mean and p95; no-catalyst median and p25; share below -50 percent and mean drawdown; excess mean |
| n_looks | 24 |

The R = 4 and R = 12, W = 252 and M = 1.0 variants of the charter are not run in this registration; running one later is a new counted attempt with an amended n_looks. The lane's correction is a one-sided Bonferroni at 0.05 over 24 looks (z 2.87), declared before the first look; it does not use the vintage_1 bar of 4.26 because the lane is outside that selection universe (a ledger question, section 9). Cluster-effective sample: 40 to 66 quarterly clusters at best (C5), design effect at least 2.

Minimum detectable effect at z 2.87 (assumptions labelled as such, re-estimated from the matched design before filing): jump frequency about 0.021 (5.0 against 7.1 percent) with independent windows and about 0.030 (5.0 against 8.0 percent) with the design effect, from the C5 figures scaled by 2.87/4.26; excess mean return about 4.8 percent on a 35 percent window return sd. A mean-return edge below that cannot be called; the tail frequency is the better-powered statistic.

## 7. Data gate and kill criteria

No-look gate, in order, none reads a return:
1. Per-quarter cash-flow probe passes; the stable-key rule is applied by the as-of capture named in the registration (`statement_fact_pit`, draft, or the file-based equivalent).
2. Setup count at R = 8 and the activity floor and price floor: at least 600 (the charter's 1,177 before floors); fewer closes the lane before any look.
3. At least 90 percent of setups receive at least 1 control; fewer closes the comparisons (the setup-only outcomes remain reportable).
4. The catalyst audit (section 5): at least one class with precision of at least 0.8 and recall of at least 0.5 on the audit sample, or outcome 3 is dropped and the lane continues on outcomes 1, 2, 4 and 5.
5. Dead-name handling checked: at least 95 percent of setups whose name has a `listing_end` in the window carry a terminal return from the daily bars.

Counted: none of the three decision statistics clears z 2.87 in the stated direction closes the lane. A result in the opposite direction is recorded as counted and is not promoted or flipped. Promotion: net expectation at or below zero after measured spreads for the names in the setups (todo 553 spreads exist only for the Alpaca era, so the past span cannot support a net result, and promotion needs the forward span); a capacity cap per name is part of any promotion.

## 8. Forward confirmation

One confirmation: every setup starting on or after `alpha.validation.oos_start` and in the data the forward archive collects, read once, with the same code and the same classes. Setup arrivals are about 20 to 60 per quarter in the boom years and fewer in quiet ones, so the confirmation needs a stated minimum before it can be read: at least 150 forward setups, whichever calendar time that takes. The Massive feed lapses about 2026-12-10, so the forward statements and 8-Ks need a source that is not held (EDGAR is closed by the owner); until one exists a detection waits.

## 9. What the interim read forbids

Until the owner adopts the lane and the registration is filed with its ledger entry:
- No price, return, drawdown or jump statistic is joined to a setup, a control or a catalyst class, including by the build (tests use synthetic data).
- No R, W, M, J, class, keyword, matching variable or tolerance is chosen or changed from anything read on this data; the only probes allowed are the no-look gate (section 7, items 1 to 5), which read no return.
- The catalyst audit reads filing text only; its labels are written before the keyword rule's outputs are shown to the labeller and are not revised after.
- A look taken early is a counted attempt with its disclosure, never a quiet one.

## 10. Ledger entry and adoption (drafts, not filed)

Draft entry, written before any result: "Registration of the biotech net cash and runway special situations lane. Counted design choices: R 8, W 126, runway-only primary plus M 0.5 and W 63 variants, three controls matched on dollar-volume tercile, SIC group and trailing return tercile, J +50 percent, the catalyst rule (items 8.01, 7.01, 1.01, 3.01, 3.02, cautionary section stripped) with its audited precision and recall, 24 looks at a one-sided Bonferroni of 0.05 (z 2.87). Outside the vintage_1 selection universe. Looks: none taken. Lookahead guard: no statement key is used before its availability under the named as-of capture, no 8-K before the end of its filing date."

Open for the lead: whether the lane adds series to the vintage_1 selection universe (this draft says no and pays its own 24 looks); the SCH population from SIC (a classification-writer job); the owner's adoption line.

Ruled by lead indicagent-45 on 2026-12-05: not as drafted. A charter look runs inside the vintage_1 selection universe or the runner's declared point-in-time universe machinery; a separate universe is a methodology change that needs an owner ruling before this preregistration freezes. With that ruling the draft entry's sentence "Outside the vintage_1 selection universe" and its own 24-look Bonferroni no longer stand as written. The ledger entry waits for the owner's confirmation in the lead's session.

## 11. Not registered here

A scheduled-catalyst variable; a share-count source; a spread history; any second thesis; the R 4 and R 12, W 252 and M 1.0 variants; events outside the held years.
