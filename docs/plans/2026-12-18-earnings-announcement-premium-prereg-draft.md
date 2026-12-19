# Pre-registration draft: earnings announcement premium (queue family 2) on the S1 residual

Status: DRAFT 2026-12-18, unapplied; nothing counted, nothing filed, no spec on disk, no event date joined to a return. Every number is sourced from a repo file or marked TO FILL. Form: `docs/plans/2026-12-04-family1-short-interest-prereg-draft.md`. It is the full draft behind `docs/plans/2026-12-05-families-2-5-6-7-prereg-skeletons.md` section "Family 2" and todo 742 (deferred).

Governing rules: E17, E18, E21, `.claude/rules/research.md` (executable returns only, controls never members, costs never enter a test statistic), CLAUDE.md "Research invariants".

## 1. Hypothesis and rationale

Stocks earn a premium in the days after their earnings announcement, because limited attention and announcement-time risk compensation raise expected return in announcement windows. Prior, not evidence: Frazzini and Lamont (2007) on the announcement premium; Bernard and Thomas (1989) on drift, which is out of scope here (it needs an EPS surprise, whose only held source is restated statements; queue doc, dating table). Against: Martineau (2022) reports the effect largely gone in large caps after 2006, which is why the queue carried p 0.15; the skeleton (2026-12-05, family 2 item 5) lowered it to 0.10 because the minimum detectable effect on the held years exceeds the prior. A negative sign is an opposite-sign finding: counted, never promoted or flipped.

## 2. Data source and what exists on main

- Point-in-time basis: Massive statements, float and ratios are not point in time (silently restated; restatement probe in `docs/reference/data-adjacency-register.md` and `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`, "Which held Massive data can be dated honestly"). They are not used here. Only event dates are used, never a value.
- EDGAR is closed as a source (todo 735, owner 2026-12-05; `docs/ideas/2026-12-05-fundamentals-lane-charter.md`). The brief's "EDGAR as-filed 8-K" therefore reads as: the held Massive 8-K filings text, `reference/filings_*` on disk (`filings_8k_text`, 7,526 files, monthly from 2000-01, fields `filing_date` and `items_text`; data-adjacency register, status captured-not-used). `filing_date` is a date, not an acceptance time.
- Loader on main: none. grep of `src/`, `scripts/` and `production/migrations` finds no item 2.02 parser or event table (only `scripts/ops/ops_adjacency_diff.py` mentions the filings). Todo 742 names the three missing pieces: the item 2.02 parser over `items_text`, an `earnings_events` table (single writer, insert-only), the window kernel. Data task, named, not done here.
- Depth gap: the held text covers 2010 to 2012 and 2020 on only (todo 742; queue doc), so the tested span is those years; TO FILL: re-verify against the files at build time.
- Rule: the event is knowable from the end of `filing_date`; a feature may use it from the next session's decision time (filing_date plus one session). The open-to-open targets already enter at T+1.

## 3. Members (new atomic features, none stored today)

| Member | Definition | Sign |
|---|---|---|
| E1 `announcement_window` | indicator: the session is within the 3-session window that starts at the first open after the filing date of an item 2.02 event known by the decision time (todo 742: "3-session window kernel") | +1 |

Registered: one member (queue family 2 and skeleton item 1). Candidate extra features (`days_since_announcement`, event-time position in the quarter) are not registered; each would add its own series and waits for a separate entry. Event times are predicted from nothing: a future announcement is never inferred (the shortlist doc, section on earnings: projected dates are not point in time). Kernel: new (the window kernel); registry entry required, which moves code keys and so waits for the key freeze to end (todo 742 note).

## 4. Panel, horizon, target, spec fields

- Panels: `universe_membership` and `universe_membership_core` (queue "Looks" line: 2 panels). Timeframe 1d.
- Horizon: 1 session, construction R1 (cross-sectional rank of the window indicator), pinned from the skeleton (2026-12-05, family 2 items 2 and 3); the window is 3 sessions from the first open after `filing_date`, a design choice, never swept.
- Target: `panel.forward_returns` residualized by S1 vintage 1, total return with the dividend rule; a name with no event in the last 63 sessions carries 0 (skeleton item 3), so the indicator column is not constant.
- Spec: `kind: family`, `factor_spec: vintage_1`, member E1, construction R1, horizon 1 session; `declared_memory_rows` TO FILL; `config_projection_hash` TO FILL at pinning. New optional spec fields go in `_OPTIONAL_*_FIELDS`. Spec hash cannot be computed before the parser, table and kernel exist (todo 742).

## 5. Clustering and seasonality

Announcements cluster by calendar: most names report in the same few weeks after quarter end, so pooled events are not independent. The test unit is the quarterly cluster (queue: "36 quarterly clusters on the held years"), not the name-event; the statistic is a cluster-level mean with a block bootstrap over quarters, and the window indicator is demeaned by calendar quarter-of-year so a fixed seasonal rhythm does not read as premium. `docs/ideas/signal-quarterly-seasonality-opex-risk-off.md` documents the quarterly and opex seasonality in this panel: it is a named control. Control arm: the same window shifted by one quarter-offset placebo (TO FILL: define from the S3 check in the unified design). Effective sample is about 36 clusters, which sets the power: queue estimates 1.06 percent excess detectable at z 4.26 with an assumed 1.5 percent cluster-mean sd; the 0.7 percent prior is below that, so the test is power-limited and says so in the filing.

## 6. Guards

S1 probe and S3 causality probes; no-look data kill: item 2.02 events found for at least 80 percent of universe name-quarters in the held years (queue); parser precision and recall audited on a hand-labelled sample of 200 filings before any look (todo 742); the data gate by materiality (CLAUDE.md), scope 1d. Controls never members: `reversal_21` and the equal-weight book.

## 7. Looks and the family it joins

| Members | Horizons | Panels | Series added |
|---|---|---|---|
| 1 | 1 | 2 | 2 |

Looks declared: 2 series (skeleton file, last section: "family 2 two series"; queue: "1 member x 2 panels = 2 series, on vintage_1"). They join the vintage_1 StepM universe and each enters the n_looks count and the rejection-set bar; a dropped or refused cell still counts. Current universe count: TO FILL from the latest ledger n_looks entry on the day of filing (1d was 1896 on 2026-12-15d, `docs/plans/methodology-change-ledger.md`). Ledger entry: appended before any run, the next free methodology-change entry, written before any real-data result, declaring 2 added series, the item 2.02 rule, the window definition and the pinned hash; it moves no gate.

## 8. Additivity

Not in the 199 members: no event or earnings-timing column exists in the registry (`src/intelligence/features/contract/registry.py`; the 199 is a count, `MEMBERS=199` in `null_battery_combined_features.py`, and no named list file exists). Not in the 184-13/14 economic half: those add `kind: economic` members (macro series on decision time), none issuer filings (idea-lane working notes, "economic half additivity", item 7: grep of the 184 plans and prebuilt branch finds no 2.02 or earnings hit). Overlap is conceptual only: price-based windows partly proxy announcement volatility; disclose the sweep seen IC for volume and range columns, TO FILL from the 1d IC sweep.

## 9. Pass rule and what a fail records

Detection: E1's statistic (sign +1) is in the Romano-Wolf StepM rejection set at 0.05 over the vintage_1 universe. Fail: a counted null closing the family; no window, sign or horizon is added after a result. Promotion needs a book registration, positive net expectation after measured spreads and one forward confirmation. Forward source: none held after the Massive plan ends (2027-01-09) and EDGAR is closed, so a detection waits for an owner decision on a source.

## 10. Compute cost

Unknown, measure on the smoke. No repo doc gives a figure for this family.

## 11. Must exist first and heavy-order position

1. Parser, `earnings_events` table, window kernel, registry entry (todo 742); key freeze ended; family 1 landing batch (todo 736) done.
2. Determinism proof for the kernel and any research-layer edit: `repro_frozen`, vacuous until todo 746 is ruled; `tools/gate.py` fails loudly until then.
3. Synthetic power at the queue's effect size on the real cluster count; below 0.5 the family is not run.

claimable: false until the heavy slot frees; behind the 442 chain, todo 746 and the counted 1d read. Queue rank: 2 in the post-sweep queue.

## 12. Open questions for the lead

- A data task is blocking: confirm the held 8-K text is the source (EDGAR closed) and file the parser as claimable once todo 742 un-defers.
- Is the gap (2013 to 2019 absent from the held text) acceptable for a premium test with 36 clusters, or does the family wait for a wider source?
- Add `days_since_announcement` as a second member (2 more series) or never?
