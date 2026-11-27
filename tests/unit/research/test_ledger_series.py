"""S6 attempt series and headline numbers (phase 187 plan 02, migration 515, E18)."""

import numpy as np

from src.intelligence.research.ledger import AttemptSeries, _headline

SESSIONS = np.array(["2020-01-02", "2020-01-03", "2020-01-06", "2020-01-07"], dtype="datetime64[D]")


def test_series_keeps_tested_sessions_only():
    series = AttemptSeries.from_timing(SESSIONS, np.array([np.nan, 0.1, np.nan, -0.2]))
    assert series.sessions.tolist() == SESSIONS[[1, 3]].tolist()
    assert series.values.tolist() == [0.1, -0.2]
    assert [d.isoformat() for d in series.sessions_as_dates()] == ["2020-01-03", "2020-01-07"]


def test_no_tested_session_means_no_series():
    assert AttemptSeries.from_timing(SESSIONS, np.full(4, np.nan)) is None


def test_headline_from_decision_and_series():
    series = AttemptSeries.from_timing(SESSIONS, np.array([0.1, 0.2, 0.3, 0.4]))
    payload = {
        "decision": {
            "t": 2.5,
            "p": 0.006,
            "annualized_sharpe": 0.9,
            "mean_session_pnl": 0.001,
            "n_sessions": 4,
        },
        "turnover_per_session": 2.0,
    }
    t, p, sharpe, mean, turnover, n, start, end = _headline(payload, series)
    assert (t, p, sharpe, mean, turnover, n) == (2.5, 0.006, 0.9, 0.001, 2.0, 4)
    assert (start.isoformat(), end.isoformat()) == ("2020-01-02", "2020-01-07")


def test_refusal_evidence_has_no_headline():
    assert _headline({"stage": "S3", "error": "x"}, None) == (None,) * 8


# --- todo 669: the influence series of an e17_persistent attempt ---------------------------------


def _persistent_timing():
    from src.intelligence.research import null_battery_persistent_h5_stepm as cell

    return cell, cell.persistent_attempts(1600, 9)


def test_the_stored_influence_series_is_the_one_the_statistic_used_bit_for_bit():
    """The series the ledger stores round-trips to the same float64 bits, and equals the influence
    series timing_influence recomputes from the same inputs."""
    import dataclasses as dc

    from src.intelligence.research import null_battery_persistent as base
    from src.intelligence.research.ledger import series_from_row
    from src.intelligence.research.null_battery_persistent_h5 import HORIZON, candidate_certificate
    from src.intelligence.research.portfolio import rank_vol_neutral_weights, trailing_vol
    from src.intelligence.research.timing import timing_influence
    from src.intelligence.research.timing_persistence import persistent_timing_test

    sc = dc.replace(
        base.PersistentScenario("t", candidate_certificate(), 60), sessions=1600, names=40
    )
    resid, target = base.null_returns(sc, 3)
    vol = trailing_vol(resid, window_rows=60, min_finite=30)
    trade = np.zeros(len(resid), dtype=bool)
    trade[base._WARMUP_SESSIONS :] = True
    weights, has = rank_vol_neutral_weights(
        base.member_alpha(sc, 3, resid, 0), vol=vol, direction=1.0, coverage_floor=20
    )
    kw = dict(warmup_sessions=base._WARMUP_SESSIONS, memory_sessions=base.cell_memory_sessions(sc))
    result = persistent_timing_test(
        weights, target, has, trade, bars_per_session=1, overlap_sessions=HORIZON - 1, **kw
    )
    recomputed, _, _ = timing_influence(weights, target, has, trade, **kw)
    dates = np.arange(np.datetime64("2005-01-03"), np.datetime64("2005-01-03") + len(target))
    series = AttemptSeries.from_timing(
        dates, result.series, result.influence, (HORIZON - 1, result.persistence_lags)
    )
    assert np.array_equal(series.influence, recomputed)
    assert series.influence_sessions.tolist() == dates[trade].tolist()
    row = {
        "sessions": series.sessions_as_dates(),
        "d_s": series.values.tolist(),
        "influence_sessions": series.influence_dates(),
        "influence": series.influence_values(),
        "influence_overlap_lags": series.overlap_lags,
        "influence_persistence_lags": series.persistence_lags,
    }
    back = series_from_row(row)
    assert (back.overlap_lags, back.persistence_lags) == (4, result.persistence_lags)
    assert back.influence.tobytes() == series.influence.tobytes()
    assert back.values.tobytes() == series.values.tobytes()
    assert back.influence_sessions.tolist() == series.influence_sessions.tolist()


def test_a_row_written_before_migration_624_reads_as_no_influence():
    from src.intelligence.research.ledger import series_from_row

    row = {
        "sessions": [d.astype(object) for d in SESSIONS],
        "d_s": [0.1, 0.2, 0.3, 0.4],
        "influence_sessions": None,
        "influence": None,
        "influence_overlap_lags": None,
        "influence_persistence_lags": None,
    }
    series = series_from_row(row)
    assert series.influence is None and series.influence_sessions is None
    assert series.influence_values() is None and series.influence_dates() is None


def test_a_persistent_attempt_without_its_influence_series_is_refused():
    import pytest

    from src.intelligence.research.ledger import PERSISTENT_STATISTIC, check_persistent_series

    plain = AttemptSeries.from_timing(SESSIONS, np.array([0.1, 0.2, 0.3, 0.4]))
    payload = {"decision": {"statistic": PERSISTENT_STATISTIC}}
    with pytest.raises(ValueError, match="needs its influence series"):
        check_persistent_series(payload, "completed", plain)
    with pytest.raises(ValueError, match="needs its influence series"):
        check_persistent_series(payload, "completed", None)
    check_persistent_series({"decision": {"statistic": "hac_timing_t_e17"}}, "completed", plain)
    check_persistent_series(payload, "failed", None)  # a failed attempt has no statistic to select
    with_influence = AttemptSeries.from_timing(
        SESSIONS, np.array([0.1, 0.2, 0.3, 0.4]), np.array([0.1, 0.0, 0.2, 0.4]), (4, 7)
    )
    with pytest.raises(ValueError, match="come together"):
        AttemptSeries.from_timing(SESSIONS, np.array([0.1, 0.2, 0.3, 0.4]), np.ones(4))
    check_persistent_series(payload, "completed", with_influence)


def test_a_plain_attempt_keeps_its_series_when_only_its_evidence_cannot_be_serialized(monkeypatch):
    """The series is dropped only for the persistent refusal, never for a plain recording error."""
    import asyncio

    from src.intelligence.research import ledger as ledger_mod

    written = {}

    class Conn:
        def transaction(self):
            class T:
                async def __aenter__(self_inner):
                    return None

                async def __aexit__(self_inner, *a):
                    return False

            return T()

        async def close(self):
            return None

    async def fake_connect(dsn):
        return Conn()

    async def fake_write(conn, run_id, status, snapshot_hash, payload, series, universe):
        written.update(status=status, series=series)
        return "UPDATE 1"

    monkeypatch.setattr(ledger_mod, "connect_with_codecs", fake_connect)
    monkeypatch.setattr(ledger_mod.PostgresLedger, "_write_terminal", staticmethod(fake_write))
    plain = AttemptSeries.from_timing(SESSIONS, np.array([0.1, 0.2, 0.3, 0.4]))
    ledger = ledger_mod.PostgresLedger("postgresql://unused")
    try:
        asyncio.run(
            ledger.finish_run(
                "x",
                status="completed",
                snapshot_hash=None,
                evidence={"decision": {"t": object()}},
                series=plain,
            )
        )
    except (TypeError, ValueError):
        pass
    assert written["status"] == "failed" and written["series"] is plain


def test_an_influence_series_too_short_or_without_lags_is_refused_before_the_write():
    import pytest

    from src.intelligence.research.ledger import check_persistent_series

    short = AttemptSeries(SESSIONS, np.ones(4), SESSIONS[:1], np.ones(1), 4, 7)
    no_lags = AttemptSeries(SESSIONS, np.ones(4), SESSIONS[:2], np.ones(2), None, 7)
    for series in (short, no_lags):
        with pytest.raises(ValueError, match="at least 2 scored sessions"):
            check_persistent_series({}, "failed", series)
