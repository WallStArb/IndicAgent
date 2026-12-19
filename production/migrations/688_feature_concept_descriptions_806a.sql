-- Migration 688: one-line definitions for 73 feature concepts whose description restated the name (todo 806a)
--
-- The 73 `concept_registry` rows (domain 'feature') had a description under 25 characters: a restated name or a bare
-- formula (docs/plans/2026-12-19-data-dictionary-plan.md; list in logs/lead/data-dictionary-gap-report-1219.md).
-- Each description below was drafted from the kernel code and checked against it by an independent opus pass
-- (logs/lead/data-dictionary-drafts-checked-1219.md). Only `description` changes: names, statuses, metadata, groups and
-- every other column are asserted untouched; no code reads the description (a DB row no key closure hashes). The two
-- public label outputs without a row (regime, regime_volatility) are deliberately NOT inserted: a feature row would
-- change the IC sweep's admitted set (tools/check_data_dictionary.py LABEL_OUTPUTS_WITHOUT_ROW). No schema change, so
-- no VACUUM. Not re-appliable on a populated database: a second run finds no thin description in this list and the thin-description guard fails; on a database with no feature rows it is a no-op
-- loudly, so do not re-apply.

BEGIN;

CREATE TEMP TABLE _ucr_feature_before ON COMMIT DROP AS
    SELECT * FROM concept_registry WHERE domain = 'feature';

CREATE TEMP TABLE _ucr_feature_new_description (name text PRIMARY KEY, description text NOT NULL) ON COMMIT DROP;
INSERT INTO _ucr_feature_new_description (name, description) VALUES
    ('atr_z', 'Wilder ATR z-scored against the trailing feature.momentum.zscore_window ATR values (expanding until full), unitless'),
    ('body_ratio', 'Signed candle body as a share of the bar range, (close - open)/(high - low), in -1 to 1, NaN on a zero-range bar'),
    ('canary_constant', 'Control with no signal by design: the constant 1.0 on every row, used to check the pipeline reports no edge'),
    ('canary_noise_gaussian', 'Control with no signal by design: standard normal draw seeded per (symbol, bar time, alpha.ic.canary_rng_seed)'),
    ('canary_noise_uniform', 'Control with no signal by design: uniform draw on [0,1) seeded per (symbol, bar time, alpha.ic.canary_rng_seed)'),
    ('cci_fast', 'Commodity Channel Index of typical price (H+L+C)/3 over feature.period.cci.fast bars, (TP - SMA)/(0.015 x mean abs dev)'),
    ('cci_mid', 'Commodity Channel Index of typical price (H+L+C)/3 over feature.period.cci.mid bars, (TP - SMA)/(0.015 x mean abs dev)'),
    ('cci_slow', 'Commodity Channel Index of typical price (H+L+C)/3 over feature.period.cci.slow bars, (TP - SMA)/(0.015 x mean abs dev)'),
    ('close_vs_open_direction', 'Bar color: +1 if close is above open, -1 if below, 0 if equal'),
    ('cmf', 'Chaikin money flow over feature.cmf.period bars: volume-weighted close location in the range, -1 to 1, 0.0 when history is short'),
    ('day_of_month_cos', 'Cosine of the bar calendar day of month on a 31-day circle, timestamp only, no price input, -1 to 1'),
    ('day_of_month_sin', 'Sine of the bar calendar day of month on a 31-day circle, timestamp only, no price input, -1 to 1'),
    ('dist_from_low_fast', 'Close minus the lowest low of the last feature.breakout.dist_window_fast bars, in ATR units, 0.0 when ATR is invalid'),
    ('dist_from_low_slow', 'Close minus the lowest low of the last feature.breakout.dist_window_slow bars, in ATR units, 0.0 when ATR is invalid'),
    ('distance_to_vah_atr', 'Value area high of the current session profile minus close, in ATR units, positive when close is below it, not on 1d'),
    ('distance_to_val_atr', 'Close minus value area low of the current session profile, in ATR units, positive when close is above it, not on 1d'),
    ('dollar_vol_z', 'Dollar volume (volume x close) z-scored over the trailing feature.dollar_vol.window bars, NaN until the window is full'),
    ('gap_z', 'Open minus prior close over the prior bar ATR (divided by 1.0 if that ATR is invalid), z-scored over feature.momentum.zscore_window bars expanding, NaN rows 0-1'),
    ('high_low_corr', 'Pearson correlation of bar highs and lows over the trailing feature.high_low_corr.window bars, expanding until full, -1 to 1, NaN on a flat window'),
    ('hurst', 'Rescaled-range Hurst estimate, log(R/S)/log(n), clipped to 0 to 1, on the last feature.hurst.window + 1 daily closes, NaN until full'),
    ('intraday_ret', 'Log return of the bar from its own open to its close, log(close/open), NaN on the first row'),
    ('lower_wick_ratio', 'Share of the bar range below the body, (min(open, close) - low)/(high - low), in 0 to 1, NaN on a zero-range bar'),
    ('mfi_fast', 'Money Flow Index over feature.mfi.fast bars: share of typical-price x volume on rising-typical-price bars, 0 to 100'),
    ('mfi_slow', 'Money Flow Index over feature.mfi.slow bars: share of typical-price x volume on rising-typical-price bars, 0 to 100'),
    ('minute_of_hour_cos', 'Cosine of the bar minute on a 60-minute circle, timestamp only, NaN (not applicable) on 1h and 1d bars'),
    ('minute_of_hour_sin', 'Sine of the bar minute on a 60-minute circle, timestamp only, NaN (not applicable) on 1h and 1d bars'),
    ('momentum_z_mid', 'Log return over feature.momentum.window_mid bars, z-scored against the trailing feature.momentum.zscore_window values of that return'),
    ('month_cos', 'Cosine of the bar calendar month on a 12-month circle, timestamp only, no price input, -1 to 1'),
    ('month_sin', 'Sine of the bar calendar month on a 12-month circle, timestamp only, no price input, -1 to 1'),
    ('obv_z', 'On-balance volume (cumulative volume signed by close-to-close direction) z-scored over feature.obv.window bars, 0.0 on row 0, NaN until the window fills'),
    ('ofi_z_velocity', 'First difference of ofi_z, z-scored over feature.ofi_velocity.window bars, ofi_z is a z-scored close-location x volume proxy'),
    ('open_ret', 'Overnight log return, log(open/prior close), 0.0 if the prior close is near zero, NaN on the first row'),
    ('open_vs_intraday', 'Overnight log return minus the same bar open-to-close log return (open_ret - intraday_ret), NaN on the first row'),
    ('overnight_gap', 'Simple return from the prior close to this bar open, (open - prior close)/prior close, NaN on the first row'),
    ('overnight_gap_z', 'overnight_gap z-scored over the trailing feature.overnight_gap.window bars, NaN until the window is full'),
    ('power_hour', '1.0 if the bar UTC hour is in [feature.session.power_hour_start_utc_hour, feature.session.power_hour_end_utc_hour), else 0.0, not on 1d'),
    ('range_efficiency', 'Net close-to-close move as a share of the bar range, abs(close - prior close)/(high - low), capped at 1.0, 0.0 on a zero-range bar'),
    ('range_to_close', 'Bar range as a fraction of its close, (high - low)/close, 0.0 if close is near zero'),
    ('range_vol_product', 'Interaction of bar range in ATR units with volume surprise: range_vs_atr x volume_z'),
    ('range_vs_atr', 'Bar range divided by Wilder ATR (period feature.adx.period), (high - low)/ATR, 0.0 when ATR is invalid'),
    ('ret_lag_1', 'One-bar log return, log(close_t/close_t-1), 0.0 when history is too short'),
    ('ret_lag_2', 'Two-bar log return, log(close_t/close_t-2), 0.0 when history is too short'),
    ('ret_lag_3', 'Three-bar log return, log(close_t/close_t-3), 0.0 when history is too short'),
    ('ret_lag_fast', 'Log return of close over the last feature.ret_lag.fast bars, 0.0 when history is too short'),
    ('ret_lag_mid', 'Log return of close over the last feature.ret_lag.mid bars, 0.0 when history is too short'),
    ('ret_lag_slow', 'Log return of close over the last feature.ret_lag.slow bars, 0.0 when history is too short'),
    ('ret_vol_product_fast', 'ret_lag_fast x volume_z, positive for a rise on above-average volume or a fall on below-average volume'),
    ('ret_vol_ratio_fast', 'ret_lag_fast divided by atr_z (signed ATR z-score, not ATR), so sign flips when ATR is below its mean, 0.0 when abs(atr_z) is near zero, unbounded'),
    ('rsi_fast', 'Wilder RSI of close over feature.period.rsi.fast bars, 0 to 100, NaN until period + 1 closes'),
    ('rsi_mid', 'Wilder RSI of close over feature.period.rsi.mid bars, 0 to 100, NaN until period + 1 closes'),
    ('rsi_slow', 'Wilder RSI of close over feature.period.rsi.slow bars, 0 to 100, NaN until period + 1 closes'),
    ('rsi_velocity_fast', 'First difference of rsi_fast, z-scored over feature.rsi_velocity.window bars, positive when RSI is rising faster than usual'),
    ('rsi_velocity_mid', 'First difference of rsi_mid, z-scored over feature.rsi_velocity.window bars, positive when RSI is rising faster than usual'),
    ('rsi_velocity_slow', 'First difference of rsi_slow, z-scored over feature.rsi_velocity.window bars, positive when RSI is rising faster than usual'),
    ('sb_corr_z', 'Daily SPY/TLT return correlation (sb_corr_fast) z-scored against its last feature.sb_corr.zscore_window values'),
    ('stoch_k_fast', 'Close within the highest-high to lowest-low range of the last feature.breakout.stoch_window_fast bars, 0 to 1, NaN on a flat range'),
    ('stoch_k_slow', 'Close within the highest-high to lowest-low range of the last feature.breakout.stoch_window_slow bars, 0 to 1, NaN on a flat range'),
    ('true_range_pct', 'True range max(H-L, abs(H-prior C), abs(L-prior C)) as a fraction of close, 0.0 on row 0'),
    ('up_vol_ratio_fast', 'Share of volume over the last feature.up_vol_ratio.fast bars that traded on bars closing above their open, 0 to 1, 0.5 if no volume'),
    ('up_vol_ratio_slow', 'Share of volume over the last feature.up_vol_ratio.slow bars that traded on bars closing above their open, 0 to 1, 0.5 if no volume'),
    ('upper_wick_ratio', 'Share of the bar range above the body, (high - max(open, close))/(high - low), in 0 to 1, NaN on a zero-range bar'),
    ('va_width_atr', 'Width of the current session profile value area, (VAH - VAL)/ATR, with the value area share set by feature.session_vp.value_area_pct, not on 1d'),
    ('vix_z', 'Z-score of SPY realized volatility (std of daily log returns over feature.cross_asset.rv_window), a VIX proxy, over feature.vix.zscore_window'),
    ('vol_acceleration', 'Volume growth ratio, volume_t/volume_t-1, NaN on row 0 or when the prior bar volume is near zero'),
    ('vol_body_product', 'body_ratio x volume_z, positive for an up bar on above-average volume or a down bar on below-average volume'),
    ('vol_skew_product', 'Interaction of return skewness with volume surprise: ret_skew_z (z-scored rolling skew of log returns) x volume_z'),
    ('vol_trend_ratio', 'Mean volume of the last feature.vol_trend.fast bars over mean volume of the last feature.vol_trend.slow bars, 1.0 until slow window is full'),
    ('volume_z', 'Volume z-scored over the trailing feature.volume.zscore_window bars, NaN until the window is full'),
    ('volume_z_velocity', 'First difference of volume_z, z-scored over feature.volume_velocity.window bars, positive when volume surprise is rising'),
    ('week_of_month_cos', 'Cosine of the week of month, (day - 1)//7 + 1, on a 5-week circle, timestamp only, no price input, -1 to 1'),
    ('week_of_month_sin', 'Sine of the week of month, (day - 1)//7 + 1, on a 5-week circle, timestamp only, no price input, -1 to 1'),
    ('week_of_year_cos', 'Cosine of the ISO week number on a 52-week circle, timestamp only, no price input, -1 to 1'),
    ('week_of_year_sin', 'Sine of the ISO week number on a 52-week circle, timestamp only, no price input, -1 to 1');

DO $$
DECLARE
    n_before integer;
    n_after integer;
    n_updated integer;
    n_rich integer;
    n_changed_other integer;
BEGIN
    SELECT count(*) INTO n_before FROM _ucr_feature_before;
    IF n_before = 0 THEN
        -- A database with no feature rows (the CI replay of the schema baseline) has nothing to describe.
        RAISE NOTICE 'migration 688: no feature rows in concept_registry, nothing to update';
        RETURN;
    END IF;
    -- Every row to update exists and still holds a thin description (never overwrite a richer one).
    SELECT count(*) INTO n_rich
      FROM _ucr_feature_new_description d
      LEFT JOIN _ucr_feature_before b ON b.name = d.name
     WHERE b.concept_id IS NULL OR char_length(btrim(b.description)) >= 25;
    IF n_rich <> 0 THEN
        RAISE EXCEPTION 'migration 688: % target rows are missing or already hold a description of 25 characters or more', n_rich;
    END IF;

    UPDATE concept_registry r
       SET description = d.description
      FROM _ucr_feature_new_description d
     WHERE r.domain = 'feature' AND r.name = d.name;
    GET DIAGNOSTICS n_updated = ROW_COUNT;
    IF n_updated <> 73 THEN
        RAISE EXCEPTION 'migration 688: expected to update 73 rows, updated %', n_updated;
    END IF;

    SELECT count(*) INTO n_after FROM concept_registry WHERE domain = 'feature';
    IF n_after <> n_before THEN
        RAISE EXCEPTION 'migration 688: feature row count changed from % to %', n_before, n_after;
    END IF;

    SELECT count(*) INTO n_changed_other
      FROM concept_registry r
      JOIN _ucr_feature_before b USING (concept_id)
     WHERE (r.domain, r.name, r.status, r.enabled, r.parent_concept_id, r.redundancy_group, r.metadata,
            r.added_phase, r.sensitivity, r.created_at, r.is_control, r.control_expectation, r.group_name)
           IS DISTINCT FROM
           (b.domain, b.name, b.status, b.enabled, b.parent_concept_id, b.redundancy_group, b.metadata,
            b.added_phase, b.sensitivity, b.created_at, b.is_control, b.control_expectation, b.group_name);
    IF n_changed_other <> 0 THEN
        RAISE EXCEPTION 'migration 688: % rows changed a column other than description', n_changed_other;
    END IF;
END $$;

COMMIT;
