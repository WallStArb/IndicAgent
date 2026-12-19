# Pre-registration draft: the cross-timeframe family (ctf_momentum, ctf_vwap_align) on the 1d full membership

Status: DRAFT 2026-12-19, unapplied; nothing counted, nothing filed, no spec on disk, no return read for this family. Every number is sourced from a file named here or marked TO FILL. Form: `docs/plans/2026-12-19-auction-to-auction-hold-prereg-draft.md`. Governing rules: E17, E18, `.claude/rules/research.md` (executable returns only, controls never members, costs never enter a test statistic; promotion needs positive net expectation). Research notes behind this draft: `logs/lead/ctf-coverage-1219.md` (local); each line reused below was checked against the file named beside it.

## 1. Scope: two columns, not three

The brief names three columns. The code holds two. `src/intelligence/features/kernels/cross_tf.py:43-46` says `ctf_regime_align`, a fixed-constant pseudo-HMM, was deleted in R2 item 4; the stored payload is `ctf_momentum`, `ctf_vwap_align` and `htf_last_log_ret` (lines 53-55), and `src/intelligence/features/feature_vector.py:407-408` declares only the first two as the cross-timeframe columns. The 1d re-record list (`logs/lead/rerecord-features.txt`, 237 names, local) holds `ctf_momentum` and `ctf_vwap_align` and no `ctf_regime_align`. The glossary line (`docs/foundation/glossary.md:1042`) and the memory note still name three; both are stale on this point and the glossary needs a fix in the lane that files this draft. This family therefore has 2 members. `htf_last_log_ret` is a divergence input (`ret_div_5m_1h`, `ret_div_1h_1d`), not a member here. Status of `ctf_regime_align`: deleted, no member, nothing to count.

## 2. Hypothesis and sign (declared before any return of this family is read)

Hypothesis: at 1d, a name whose `ctf_momentum` (14-period RSI scaled to [-1, +1]) is high earns a lower residual return over the next sessions than a name where it is low, and a name above its 20-bar VWAP (`ctf_vwap_align` positive) earns less than one below it: a short-term reversal on each member. Sign -1 on both members; the -1 on `ctf_vwap_align` is by analogy with the RSI screen, which never read it. Horizon below.

This is not a fresh prior. The per-symbol screen of 2026-09-13, corrected 2026-09-24 (`docs/research/construction-verdict-ledger.md`, TSMOM per-symbol screen entry, lines 203-210), read `ctf_momentum` against a 2-session `return_mid`: pooled IC -0.0261 (single-name -0.0280, ETF -0.0239), negative in every split. The correction says it measured a two-week RSI against a two-day return, a reversal hint seen in-sample, and that any reversal preregistration must disclose it and exclude that screen's symbols and window. The sign -1 here is chosen with that look in view, so the result carries an `informed_by` disclosure and the in-sample detection can promote nothing without the forward span. An opposite-sign result is counted and never promoted or flipped. The lead may change the sign before filing; never after any return of the family is read.

## 3. What each column is

- `ctf_momentum`: Wilder RSI on higher-timeframe bars, scaled by (RSI - 50) / 50 and clipped to [-1, +1]; the recursion restarts `ctf_momentum_horizon` bars back at every bar (`cross_tf.py:58-66`; `feature_factory_config.py:475`, config default 252, key `feature.ctf.momentum_horizon`).
- `ctf_vwap_align`: sign(close - rolling VWAP of typical price over the last `ctf_vwap_window` higher-timeframe bars), values in {-1, 0, +1}, NaN until a full window exists and on a window with no volume (`cross_tf.py:71-111`; `feature_factory_config.py:472`, default 20). A three-valued column has heavy ties in a cross-sectional rank; the construction's tie handling is TO FILL from the construction rule's code at filing.
- Mapping: 5m to 1h, 15m to 1h, 1h to 1d, 1d to 1d (`feature_factory_config.py:468-470`). At 1d the column reads its own timeframe, so `ctf_momentum` is a same-timeframe RSI oscillator there and `ctf_vwap_align` a same-timeframe VWAP side; the config comment (lines 460-467) says the 1d case is kept for batch and live parity, not because it is a good statistic. The 1d family is therefore not a cross-timeframe test; it is an RSI and VWAP-side reversal test carrying the ctf name.
- Causality: a row reads only higher-timeframe bars closed by its own bar start (`src/intelligence/features/contract/registry.py:228`, `HTF_ASOF_CLOSE`).

## 4. Spec fields

Machine form, none on disk. Field names follow `research/specs/short_interest_h21.yaml` and `src/intelligence/research/spec.py`.

- `kind: family`; `family:` TO FILL. The name `ctf_momentum` is taken as a concept in two domains (`src/intelligence/research/ledger.py:81-85`: a family and a feature; the feature lookup is qualified by domain via `_FEATURE_DOMAINS`, lines 81-85). Use a family name that is not a column name so the two never share a lookup; the name is TO FILL.
- `factor_spec: vintage_1`; target: the S1 residual forward return (no raw fallback).
- `members`: two entries, `ctf_momentum` and `ctf_vwap_align`, each read as a stored `feature_vectors` column at 1d (member `input` and `panel_source` fields are `_OPTIONAL_MEMBER_FIELDS`; whether a stored-column member needs `panel_source` is TO FILL from `spec.py` at filing). Sign -1 each.
- `horizon`: one value from the sweep grid of horizons 1, 5, 21 and 63 (`docs/plans/methodology-change-ledger.md`, 2026-12-15d). Recommended 5, matching the daily residual family specs; TO FILL by the lead before filing, never swept. The screen's 2-session return sits between 1 and 5.
- `construction`: `rank_vol_neutral` as in the other family specs, with `keep` TO FILL; parameters read from APR, none hard-coded.
- `panel`: `universe: universe_membership` (full membership, 1d); the core panel is not declared here (TO FILL: whether a second panel is added and counted, per the panel convention of the daily residual prereg). `start` and `end_exclusive` TO FILL; `end_exclusive` is `alpha.validation.oos_start` (2025-12-24), so the forward span is never read.
- `scoring.timing_statistic: e17`, with the block and bootstrap values copied from the daily residual spec at filing (TO FILL). New optional spec fields go in `spec.py`'s `_OPTIONAL_*_FIELDS` or every recorded spec hash moves.

## 5. Look count

- This family: 2 columns x 1 horizon x 1 panel (1d full membership) = 2 series. These are new attempts (n_looks +2): the family reads the S1 residual return through the construction rule and E17 D_s, while the 16 cells already recorded on 2026-12-15 rank-IC each column against the raw open-to-open forward return (`services/ic_sweep_recorder.py:173`). The 16 cells are earlier looks at the same columns, carried as `informed_by` disclosure (last bullet). Counted once as one family of two members, never per timeframe. A second panel would add 2 more.
- The 5m-tier read is a separate later look with its own count, not run now and not declared in this entry. It needs its own declaration, member list and look count (5m columns read the 1h mapping, section 7) before any 5m return is read.
- Earlier looks at the same columns on the same data (measured 2026-12-19 by a read-only count of `research_run`, `vintage_1`, `kind` evidence, started 2026-12-15, the 1d re-record of ledger 2026-12-15d): 16 completed cells exist, each with a stored decision statistic and p; per column, 4 horizons (1, 5, 21, 63) x 2 signs (long, short), timeframe 1d, one row each. The statistics were not read for this draft. Each cell is one attempt and sits in the selection universe, so 16 looks are spent on these two columns before this family is declared, and the family is not zero-based. Sign -1 and horizon 5 were already in those cells: the `short` cells (the negated IC series, sign -1) at horizon 5 exist for both columns, so the sign and horizon are not a fresh prior. Counting rule (unified design 7.1 and 7.3, E18): there is no bar per attempt; every attempt joins the StepM selection universe at family-wise 0.05 and counts, even a near-repeat, and correlated series are priced about one trial per correlated group (7.3 item 2). So the two family series add 2 to `n_looks`, and because they are correlated with the recorded cells they raise the StepM critical value only a little. Matching the sweep construction exactly would not remove them from the count; it would only make them a repeat. The 16 cells were looked at before this sign and horizon were chosen, so both carry `informed_by` disclosure. Earlier still: run 0380ad27 (203 columns) did not include them; run 8432096a (ledger 2026-12-12a) recorded 16 cells for these two columns on unadjusted bars, inside its 272 looks over 34 columns; ledger 2026-12-14c archived and deleted them with the rest of the 272 and states those values inform no declaration. They are disclosed as seen looks all the same.
- TO FILL at pinning: the then-current `n_looks` and the E18 bound (1d was 1896 on 2026-12-15d, before this family).

## 6. Disclosure of earlier looks (this block goes into the ledger entry unchanged)

- Legacy decile long-short. Summary card `docs/research/summary-cards/legacy-ctf-momentum-decile-ls.md`: the 2026-08-04 gate 1 pass ran on the pre-recompute corpus and was voided by the todo 243 join fix; the v2 gates failed on 2026-08-07 (fast ci_lower -0.000141, slow -0.000486 at 10 bp; null_p 0.649 and 0.986). It ran on an 80-symbol ETF universe outside the research runner and is not a counted result in the current runner (verified by absence from the card; no `research_run` row was read). The card records the span 2025-12-24 to 2026-08-07 read as forward span with 3 forward-span looks, so that window is spent for any `ctf_momentum`-like member (ledger forward-span disclosure, `docs/research/construction-verdict-ledger.md:149-157`).
- TSMOM per-symbol screen: section 2.
- The 2026-12-15d 1d record: 16 completed cells for the two columns (4 horizons x 2 signs, 1d, `vintage_1`), statistics not read for this draft; the family's sign -1 and horizon 5 repeat two of them, and the family test is a new count of 2 on the residual-return construction (section 5).
- Intraday bootstrap notes: `docs/plans/methodology-change-ledger.md` lines 164, 509 and 617-649 mention `ctf_momentum` in SUSPECT block-bootstrap patterns (as the coverage notes read them; not re-read line by line here) for `ctf_momentum` on ETFs at 5m and 15m. They bear on the later 5m read, not on this 1d entry.
- Overlap with RSI-type 1d momentum: at 1d these columns duplicate stored RSI-type features, so the family adds little independent information to the sweep it joins. The overlap is measured, not assumed, by a no-look probe (section 8) before the family is filed.
- Overlap across timeframes (memory file `project_cross_tf_signal_correlation_2026_09_13.md`): `ctf_*` are higher-timeframe broadcasts; 5m and 15m rows read 1h and 1h rows read 1d, so the same higher-timeframe value repeats across many lower-timeframe bars. The memory file's figures are for the timeframe-native `momentum_z_fast`, not for `ctf_*`: Spearman rho 1d vs 15m -0.004, 1d vs 5m -0.031 (sign agreement about 0.49), 1h vs 15m 0.45, 15m vs 5m 0.62. No correlation of `ctf_*` itself was measured. Consequence: counting a ctf column per timeframe overstates independence, so the family is counted once per concept, never per timeframe.

## 7. Must exist first: the memory declaration and the key-move batch

The columns are among the 71 columns the combined-feature draft refuses as members (`docs/plans/2026-12-06-combined-feature-book-prereg-draft.md:256`): two need a memory declaration on their builder (`ctf_momentum`, `ctf_vwap_align`), no recompute. Declaring it is a code edit under the feature contract, so it is a closure change. It rides the key-move batch of todos 457 and 442, and this draft cannot run before that batch lands.

Which pin moves: per `logs/lead/closure-freeze-1217.md` (local, measured at 3f380cf7b), `src/intelligence/features/kernels/cross_tf.py` is in the rebuild closure list and in neither the persistent nor, as far as that file's lists show, the e17 pin's own list; `features/contract/registry.py` and `feature_factory_config.py` are in the persistent list and in the rebuild list. So a declaration made only in the kernel moves the rebuild key; one made in the registry or the config also moves the persistent hash, and `closure-freeze-1217.md` already lists `registry.py` and `feature_factory_config.py` in the e17 closure as well, so a declaration there moves the e17 pin too. Where the declaration lives is TO FILL (kernel, registry or config).

## 8. No-look probes (read no return)

Finite share per year of each column on the full membership; the per-session rank correlation of each with the stored RSI-type and VWAP-position columns of the sweep (reports the duplication in section 6); the share of ties of `ctf_vwap_align` per session. A look taken before filing is a counted attempt with `informed_by` disclosure.

## 9. Pass rule, forward span, order

- Detection: a member in the Romano-Wolf StepM rejection set at 0.05 over the `vintage_1` universe; a fail is a counted null and no member, window, sign, horizon or panel is added after a result. Promotion needs a book registration, positive net expectation after measured spreads and one forward confirmation.
- Forward span (E18 rule 4, `docs/plans/2026-09-26-unified-research-to-production-design.md`; ledger `docs/research/construction-verdict-ledger.md:149-157`): members that are `ctf_momentum`-like confirm only on data after their own freeze date and never before 2026-08-08, and the span 2025-12-24 to 2026-08-07 is already read by the legacy decile look. The family's freeze date and forward start are TO FILL; the span is spent once.
- Order: 1. No-look probes. 2. Key-move batch with the memory declaration lands (todos 457, 442). 3. Ledger entry declaring the looks of section 5, the sign and the horizon. 4. One 1d run on the full membership. 5. Forward span once. 6. The 5m-tier read, if ever run, is a new entry with its own count.
- A fail at step 4 ends the 1d family. It does not close the 5m read, which stays a separate declared look.

## 10. Open points for the lead

- Sign -1 and horizon: confirm or change before filing (section 2, 4).
- Family name distinct from the column names (section 4).
- Whether a core panel is added (section 4).
- Settled 2026-12-19 by a read-only count: the 2026-12-15d record holds 16 completed cells for the two columns (section 5). Open for the lead: only whether the family matches the sweep construction; the default is the residual-return construction with a new count of 2.
- Where the memory declaration lives, and so which pins move (section 7).
- Fix the glossary and the memory note, which still name `ctf_regime_align`.
