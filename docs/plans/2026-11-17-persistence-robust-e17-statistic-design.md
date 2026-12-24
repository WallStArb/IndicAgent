# Persistence-robust E17 statistic (todo 586)

Status: proposed 2026-11-17, rule pre-registered here before any simulation of it ran. Not adopted; nothing recorded moves. The statistic is opt-in and lives in new modules (`statistics/hac_persistence.py`, `research/timing_persistence.py`, `research/null_battery_persistent_adjusted.py`); no existing file is edited, so every existing spec hash, verdict, certificate fingerprint and battery code key is unchanged until a ledger entry adopts it.

Note 2026-12-24: the status above is the 11-17 state. The statistic is opt-in (`scoring.timing_statistic: e17_persistent`) and no ledger entry makes it the default. The runner admits it only under a certificate (the book's own for a `ridge_multi` book, route certificates for a family of input members). The 442 combined-feature book declares it. That book's StepM attestation was declared in ledger 2026-12-17c, passed (2026-12-21a), was voided by the key-move landing (2026-12-21b) and is re-declared at `d89af426a` (2026-12-24b), whose run has not yet passed.

## Problem

The persistent-predictor battery (report bf33599a6, admission commit 69679ea4a) leaves ten gating cells oversize, plus `f1d_s5_tau200`. Oversize grows with the predictor's time constant tau: the sd of t in the book arm is 0.9 to 1.0 at tau 1 to 20, 1.06 at tau 60 and 1.15 at tau 200. The member arm (daily statistic with the influence series, todo 547) is near 1.0 except at 5m tau 200 and the hourly book.

## Diagnosis

D_s = sum_j w_sj (r_sj - fbar_L,sj). Under H0 returns are independent of the weights, so the first term w r has no autocorrelation however persistent w is: it is a martingale difference in r. The persistence enters through the fbar term. Each return r_tj is subtracted, with weight w_sj / count_sj, from every later session's D_s; when w is persistent that weight is a slowly varying sum over hundreds of sessions, so the influence of r_tj on sum D has long memory. Two defects follow:

1. The book arm (`book_timing`, daily book) still runs `hac_mean_test` on D_s, which cannot see this term at all. The influence series fixes it for members (todo 547) but books never got it (the open follow-up in todo 547).
2. Even the influence series psi_t carries the later-weight sum c_tj (a sum over sessions of persistent weights), so psi_t itself is autocorrelated out to about tau sessions, while the lag is `newey_west_lag(n)` (8 at n = 3,700) plus the target overlap. The lag does not scale with tau.

## Rule (pre-registered)

Persistence lags P, estimated from the weights actually tested, no declared tau needed:

- w_s is the book's per-session weight vector: weights where `has_position`, else 0; for an intraday book the mean over the session's bars. Restrict to the tested sessions (D_s finite), S of them.
- Demean each name's column over those sessions; pool names. rho_k = sum_j sum_t d_tj d_{t+k,j} / sum_j sum_t d_tj^2, for k = 1..K, K = floor(S / 10).
- tau_hat = sum_{k=1..k*-1} rho_k where k* is the first k with rho_k <= 0 (initial positive sequence), or K+1 if none. For AR(1) weights with time constant tau this is about tau.
- P = ceil(tau_hat), 0 when no positive rho_1.

Statistic with `persistence_adjusted=True`:

- Daily series (bars_per_session = 1): `hac_total_test` on the influence series (any book or member, overlap q = horizon - 1 or 0), Bartlett taper bandwidth L + P + 1 beyond the flat q lags, with L = `newey_west_lag(n)`. Total lags q + L + P.
- Intraday series: the influence construction is daily only, so `hac_mean_test` on D_s with lag L + P.

P = 0 reproduces the current statistic bit for bit.

Constants (statistic definition, APR-exempt like `MIN_HISTORY_SESSIONS`; changing one is a methodology change): the K divisor 10 (at least ten independent blocks at the longest lag), the initial positive sequence truncation, rounding up. They were fixed here from the Andrews and Geyer conventions before any run; none is tuned.

## Why it is right

The long-run variance of a series with autocorrelation out to P needs a bandwidth of order P; a bandwidth of 8 against P of 200 is the textbook source of a t sd above 1 and rises with persistence, exactly the observed pattern. Estimating P from the tested weights ties the bandwidth to the quantity that creates the dependence, is a function of the inputs only (deterministic, temporal-integrity safe: it reads weights, not outcomes), and falls to 0 for non-persistent books so those keep their power. The Bartlett taper keeps the variance estimate positive. Cost is power: a P of 200 on 3,700 sessions cuts effective degrees of freedom, which is the honest price of testing a slow signal; the power battery (todo 547 style) must confirm a planted IC still detects.

## Invariants

- Opt-in; defaults reproduce every recorded statistic. `repro_frozen` bit-identical; no spec hash moves (no spec field added).
- Mean, Sharpe and the tested series are unchanged; only the standard error and p move.
- Costs never enter the statistic. No new APR key (constants are definition constants above).

## Falsifiers (synthetic tests, unit and battery)

1. P = 0 gives bit-identical `HacTestResult` to the current functions (unit).
2. White weights give P = 0; AR(1) weights with tau 50 give P within 25% of 50 (unit).
3. Reduced battery (100 sims per cell, one core), the same panels scored by both statistics: the new statistic's sd of t at tau 200 must fall toward 1 and the rejection rate at 0.05 must fall relative to the old on the failing cells; if the sd of t at tau 200 is still above 1.10 in the book arm, or the tau 1 to 20 cells lose size to below nominal by more than sampling error, the rule is wrong and is not adopted.
4. Full battery (1,000 sims, after Part F ends) is the adoption gate: every gating cell inside the 99% binomial bounds, then a power check at a planted IC.

## Proposed ledger entry (E23 draft, not applied)

E23: 2026-11-17 (persistence-robust standard error, optional). Observed: ten persistent-battery gating cells oversize, sd of t rising with tau to 1.15 (todo 586). Change: an opt-in standard error that adds the estimated weight persistence P to the HAC bandwidth and applies the influence series to books on daily series; default off. Cost: power on slow signals falls with P. Pre-registered: yes, rule fixed in this note before any run; adoption waits for the full battery.

## Reduced battery result (2026-11-17, 100 sims per cell, one core, seeds 7,000,000+, old and new on the same panels)

sd of t, old to new (book arm unless noted): f1d_tau5 0.95 to 0.95 (P is 0, unchanged); f1d_tau60 1.08 to 1.04; f1d_tau200 1.14 to 1.07; f1d_s5_tau200 1.17 to 1.07; f1d_s63_tau60 1.12 to 0.98; f1d_static_tau200 1.19 to 1.12. Rejections at 0.05 in the book arm fall from 8, 7, 12 and 10 of 100 to 7 of 100 on the tau 200, s63 and static cells. Direction confirmed for daily books: the book arm now matches the member arm. Not fixed: the hourly book (book1h_f1d_tau200 sd 1.24 old, 1.23 new), the intraday route has no influence series, so by falsifier 3 the rule does not yet cover it; the hourly book needs an intraday influence series (next item). The daily member arm, already on the influence series, moves from about 1.00 to 1.04 to 1.07 at tau 200 (within the roughly 0.07 sampling error at 100 sims; the 1,000-sim run decides whether the wider bandwidth costs size through a noisier standard error). f1h_tau200 reads 1.10 in both arms, at the falsifier line. Sampling error at 100 sims means this shows direction only.

## Scope decision and full-battery protocol (2026-11-17, coordinator ruling)

The first counted families are daily, so the daily fix lands first. The hourly book (`book1h_f1d_tau200`, sd 1.23) is deferred to its own todo: an intraday influence series. Full battery: every daily-book gating cell of `null_battery_persistent` (36, all with book tf 1d) at 1,000 sims and 4,000 sessions, the standard driver seeding (`scripts/research/e17_null_battery.py` seeds by position in the full cell list), new statistic on all, old statistic on the eleven cells of todo 586 that are daily-book. Judged by falsifier 3 and the driver's own 99% binomial bound at 0.05 and 0.01, unchanged.

Power check (levels fixed before running): the cell's null panel plus a planted IC on the member's alpha, target += ic * sd(target) * z(alpha), ic in {0.002, 0.005, 0.01}, cells f1d_tau5, f1d_tau60, f1d_tau200, 200 sims, seeds 8,000,000+, old and new on the same panels; the price of the rule is the fall in the rejection rate at 0.05.

## Certificate impact

`certificate.py` `CERTIFIED_CODE` fingerprints `hac.py:hac_mean_test` and `timing.py:timing_test`, and the stored-pass-record gate (todo 635) hashes whole closure files, so editing either file would void `research/certificates/e17_fitted_books.json` and every battery pass record. The implementation therefore adds new files only: `hac.py`, `timing.py`, `book.py` and `null_battery_persistent.py` are byte-identical to origin/main, so every fingerprint and key is unchanged by this work. (At the time of writing the committed certificate already differs from origin/main in `combiner.py`, `null_battery.py` and `timing_test`; that is other work and is not caused here.) Equivalence: with P forced to 0 the new tests equal `hac_mean_test`, `hac_total_test` and `timing_test` exactly (unit tests), and on 18 real battery panels (six cells, three seeds, daily, hourly-source and hourly-book) the refactored path is byte-identical to the first implementation that produced the reduced-battery numbers.

## Full battery result (2026-11-17, 1,000 sims, 4,000 sessions, standard seeds, one core)

Records: `<scratchpad>/out586/new.json`, `old.json`, logs and exit files beside them (driver exit 1 on both: size failures). New statistic, all 36 daily-book cells, judged at the gated levels 0.05 and 0.01 (`certificate.GATED_LEVELS`; 0.00167 is disclosed, not gated):

- Fail at a gated level: `f1d_tau200` (0.01: 20 > 18, both arms; 0.05 holds at 59), `f5m_tau200` (77 > 67 at 0.05, 24 > 18 at 0.01, both arms; unchanged from old), `f1h_slot1x_tau200` (68 > 67 at 0.05, 20 > 18 at 0.01, both arms; a cell that held under the old statistic, so the wider lag cost size here).
- Hold at both gated levels in both arms: the other 33 cells, including every old failure of todo 586 except `f1d_tau200` and `f5m_tau200`: `f1d_tau60` 69 to 56, `f1d_static_tau200` 74 to 52, `f1d_s5_tau200` 70 to 56, `f1d_s21_tau5` 71 to 67, `f1d_s63_tau5` 71 to 60, `f1d_s63_tau60` 90 to 52, `f1h_s21_tau5` 73 to 64, `rk_price_percentile_w126_1d` 68 to 57 (book arm rejections at 0.05, old to new). Disclosed levels: `f1h_s21_tau5` 8 > 5 and `f5m_tau20` 6 > 5 at 0.00167.
- sd of t, new: 0.95 to 1.08 in every cell; old book arm 1.06 to 1.18 on the failing cells.

By the adoption gate ("every gating cell inside the bounds") the rule does not pass in full: three cells fail. It is not retuned. Routes that would earn certificates if the gate is read per route: feature 1d with smoothing 5, 21 and 63; feature 1h with smoothing 21; feature 15m; rk_price_percentile 126; rk_high_dist 126 and rk_vwap_dev 20 (1d, as before). Routes that stay refused: feature 1d unsmoothed (tau 200, 0.01), feature 5m (tau 200), feature 1h unsmoothed (the slot 1x stress cell). The 0.01 miss at `f1d_tau200` is 2 over the bound and the slot cell 1 over at 0.05; a full-battery rerun on other seeds is the only fair second look, not a rule change. Hourly book: out of scope (deferred).

## Power result (200 sims, planted IC, `<scratchpad>/out586/power.json`)

Rejection rate at 0.05, old (daily book statistic) to new; mean lag in sessions:

| Cell | IC 0.002 | IC 0.005 | IC 0.01 | new mean lag |
|---|---|---|---|---|
| f1d_tau5 | 0.265 to 0.265 | 0.665 to 0.665 | 0.995 to 0.995 | 13 |
| f1d_tau60 | 0.245 to 0.225 | 0.695 to 0.645 | 0.985 to 0.985 | 57 |
| f1d_tau200 | 0.235 to 0.200 | 0.685 to 0.595 | 0.955 to 0.940 | 134 |

The price of P about 134 to 200 is about 9 points of power at IC 0.005 and 3 to 4 points at IC 0.002, small at IC 0.01. Fast signals lose nothing.

## Amendment 2026-11-27 (todo 669 build)

Opt-in wiring edits three existing files, none of them a certified fingerprint or a battery-pass hashed function: `null_battery_persistent.py` (the `BatteryCertificate` and `CertificateRequest` gain a defaulted `statistic` field, `_feature_cert` takes a horizon and statistic, `_daily_scenario` reads the cell's certificate horizon, and `simulate_detail` dispatches a cell certified on `e17_persistent` to the adjusted scorer; every recorded cell has horizon 1 and statistic `e17`, so its panel, seed and result are unchanged), `spec.py` (the `timing_statistic` literal and `TIMING_STATISTICS`; an unset field is still omitted from the hash) and `runner.py` (`run_family` scores with the persistent test when the spec names it, the certificate request carries the statistic, the admitted horizons come from the passing certificates, a book test or a family without input members refuses it). "No existing file is edited" and the byte-identity statements above describe the 2026-11-17 state. The selection caveat is real: StepM re-tests the stored series with the plain `hac_mean_test` (see the correction in `docs/plans/archive/2026-11-27-first-corpus-family-minimum-slice.md`).
