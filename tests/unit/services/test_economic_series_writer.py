"""Append-only planning for FRED series (todo 480)."""

import contextlib
import re
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import pytest

import services.economic_series_writer as writer_module
from services.economic_series_writer import (
    BASIS_ASSUMED_LAG,
    BASIS_FETCH,
    BASIS_FIRST_VINTAGE,
    BASIS_RELEASE_RECORD,
    KINDS,
    RULE_BASES,
    EconomicSeriesWriter,
    _SeriesFailure,
    audit_identity,
    parse_series_config,
    plan_rows,
    release_available_at,
)
from src.providers import fred as fred_module
from src.providers.economic_source import Series, SourceError
from src.providers.fred import (
    FredSource,
    merge_release_records,
    parse_first_vintage,
    parse_observations,
    parse_release_records,
    release_windows,
)
from src.providers.nyfed import (
    FIELD_SUFFIX,
    SUFFIX_UNIT,
    NyFedSource,
    parse_rate_records,
    series_unit,
)

SOURCES = {"fred": FredSource("key", 1, 2000), "nyfed": NyFedSource(1)}

NOW = datetime(2026, 10, 1, 12, tzinfo=UTC)


def test_first_fetch_estimates_availability_from_the_lag():
    plan = plan_rows([(date(2008, 12, 4), 6.16)], {}, True, NOW, 1)
    (row,) = plan.rows
    # Thursday 2008-12-04 posts on Friday 12-05; available once that day has ended.
    assert row.available_at == datetime(2008, 12, 6, tzinfo=UTC)
    assert row.basis == BASIS_ASSUMED_LAG and not row.is_revision


def test_friday_observation_is_available_after_monday_ends():
    plan = plan_rows([(date(2026, 9, 25), 5.2)], {}, True, NOW, 1)  # a Friday
    assert plan.rows[0].available_at == datetime(2026, 9, 29, tzinfo=UTC)  # Tuesday 00:00


def test_first_fetch_never_claims_availability_in_the_future():
    plan = plan_rows([(date(2026, 10, 1), 5.2)], {}, True, NOW, 3)
    assert plan.rows[0].available_at == NOW


def test_later_new_day_is_stamped_with_the_fetch_time():
    plan = plan_rows([(date(2026, 9, 30), 5.2)], {}, False, NOW, 1)
    (row,) = plan.rows
    assert row.available_at == NOW and row.basis == BASIS_FETCH and not row.is_revision


def test_unchanged_day_appends_nothing():
    stored = {date(2026, 9, 30): 5.2}
    assert plan_rows([(date(2026, 9, 30), 5.2)], stored, False, NOW, 1).rows == []


def test_revised_day_appends_a_new_row():
    stored = {date(2026, 9, 30): 5.2}
    (row,) = plan_rows([(date(2026, 9, 30), 5.25)], stored, False, NOW, 1).rows
    assert row.is_revision and row.value == 5.25 and row.available_at == NOW


def test_days_fred_stopped_serving_are_counted_inside_the_span_only():
    stored = {date(2020, 1, 1): 1.0, date(2026, 9, 29): 5.0, date(2026, 9, 30): 5.1}
    fetched = [(date(2026, 9, 29), 5.0), (date(2026, 10, 1), 5.2)]
    plan = plan_rows(fetched, stored, False, NOW, 1)
    # 2020-01-01 is before the served span (kept, not counted); 09-30 is inside it and absent.
    assert plan.n_vanished == 1


def test_parse_observations_drops_missing_days_never_zero():
    payload = {
        "observations": [
            {"date": "2026-09-28", "value": "5.25"},
            {"date": "2026-09-27", "value": "."},
        ]
    }
    assert parse_observations(payload) == [(date(2026, 9, 28), 5.25)]


def test_parse_observations_rejects_a_payload_without_observations():
    with pytest.raises(ValueError):
        parse_observations({"error_code": 400, "error_message": "bad"})


def test_parse_observations_rejects_non_finite_values():
    with pytest.raises(ValueError):
        parse_observations({"observations": [{"date": "2026-09-28", "value": "nan"}]})


def test_series_config_requires_kind_and_consumer():
    ok = [{"series_id": "DGS10", "kind": "daily_level", "consumer": "rate_level_screen"}]
    assert parse_series_config(ok, SOURCES) == [{"source": "fred", **ok[0]}]
    with pytest.raises(ValueError):
        parse_series_config([{"series_id": "DGS10", "kind": "daily_level"}], SOURCES)
    with pytest.raises(ValueError):
        parse_series_config([{**ok[0], "kind": "sometimes"}], SOURCES)
    with pytest.raises(ValueError):
        parse_series_config(ok + ok, SOURCES)


def test_series_config_checks_source_and_nyfed_rate_type():
    nyfed = {"source": "nyfed", "series_id": "SOFR", "kind": "daily_level", "consumer": "c"}
    assert parse_series_config([nyfed], SOURCES) == [nyfed]
    with pytest.raises(ValueError):
        parse_series_config([{**nyfed, "series_id": "DGS10"}], SOURCES)
    with pytest.raises(ValueError):
        parse_series_config([{**nyfed, "source": "bloomberg"}], SOURCES)
    # the same id from two sources is two entries, not a duplicate
    fred = {**nyfed, "source": "fred"}
    assert len(parse_series_config([nyfed, fred], SOURCES)) == 2


def _sofr(day, **fields):
    return {"type": "SOFR", "effectiveDate": day, "revisionIndicator": "", **fields}


def test_nyfed_records_expand_to_one_series_per_published_field():
    series = parse_rate_records(
        "SOFR",
        [
            _sofr("2026-09-29", percentRate=3.9, percentPercentile99=3.99, volumeInBillions=3230),
            _sofr("2026-09-30", percentRate=3.88),
        ],
    )
    assert series["NYFED_SOFR_RATE"] == [(date(2026, 9, 29), 3.9), (date(2026, 9, 30), 3.88)]
    assert series["NYFED_SOFR_P99"] == [(date(2026, 9, 29), 3.99)]
    # a field a record lacks is missing for that day, never zero
    assert series["NYFED_SOFR_VOLUME_BN"] == [(date(2026, 9, 29), 3230.0)]


def test_nyfed_records_reject_a_duplicate_day_or_foreign_type():
    with pytest.raises(ValueError):
        parse_rate_records("SOFR", [_sofr("2026-09-29", percentRate=3.9)] * 2)
    with pytest.raises(ValueError):
        parse_rate_records("EFFR", [_sofr("2026-09-29", percentRate=3.9)])


def test_nyfed_not_published_marker_is_missing_and_other_text_fails():
    series = parse_rate_records(
        "SOFR", [_sofr("2021-08-05", percentRate=0.05, percentPercentile1="NA")]
    )
    assert "NYFED_SOFR_P01" not in series and series["NYFED_SOFR_RATE"]
    with pytest.raises(ValueError):
        parse_rate_records("SOFR", [_sofr("2021-08-05", percentRate="oops")])


def test_every_nyfed_field_has_a_declared_unit():
    assert set(FIELD_SUFFIX.values()) == set(SUFFIX_UNIT)
    assert series_unit("NYFED_SOFR_VOLUME_BN") == "billions_usd"
    assert series_unit("NYFED_SOFRAI_INDEX") == "index"
    assert series_unit("NYFED_SOFRAI_AVG_30D") == "percent"
    assert series_unit("NYFED_EFFR_TARGET_FROM") == "percent"


def test_yahoo_takes_completed_sessions_only_and_never_fills():
    from src.providers.yahoo import index_close_rows, index_series_id

    rows = index_close_rows(
        [
            (date(2026, 9, 29), 6500.0),
            (date(2026, 9, 30), float("nan")),
            (date(2026, 10, 1), 6510.0),
        ],
        before=date(2026, 10, 1),
    )
    assert rows == [
        (date(2026, 9, 29), 6500.0)
    ]  # NaN day absent, today's provisional close skipped
    assert index_series_id("^GSPC") == "YAHOO_GSPC_CLOSE"
    with pytest.raises(ValueError):
        index_close_rows([(date(2026, 9, 29), 0.0)], before=date(2026, 10, 1))


def test_yahoo_accepts_index_tickers_only():
    from src.providers.yahoo import YahooSource

    YahooSource(1).validate("^GSPC")
    with pytest.raises(ValueError):
        YahooSource(1).validate("SPY")


# --- release records (todo 482) ---


def _release(obs, value, released):
    return {"date": obs, "value": value, "realtime_start": released}


def test_release_record_available_at_is_the_end_of_the_release_day_in_chicago():
    # A Friday release is knowable from Saturday 00:00 Chicago (06:00 UTC in January); a
    # holiday-weekend release (Tuesday 2024-01-16 after Monday's holiday) carries its own date, so
    # no weekend rule is applied.
    assert release_available_at(date(2024, 1, 5)) == datetime(2024, 1, 6, 6, tzinfo=UTC)
    assert release_available_at(date(2024, 1, 16)) == datetime(2024, 1, 17, 6, tzinfo=UTC)
    # A Friday release before Memorial Day weekend is not shifted either (CDT, UTC-5).
    assert release_available_at(date(2024, 5, 24)) == datetime(2024, 5, 25, 5, tzinfo=UTC)


def test_release_available_at_follows_the_daylight_saving_transitions():
    # Spring forward 2024-03-10: the 9th ends in CST (UTC-6), the 10th ends in CDT (UTC-5).
    assert release_available_at(date(2024, 3, 9)) == datetime(2024, 3, 10, 6, tzinfo=UTC)
    assert release_available_at(date(2024, 3, 10)) == datetime(2024, 3, 11, 5, tzinfo=UTC)
    # Fall back 2024-11-03: the 2nd ends in CDT, the 3rd (25 hours long) ends in CST.
    assert release_available_at(date(2024, 11, 2)) == datetime(2024, 11, 3, 5, tzinfo=UTC)
    assert release_available_at(date(2024, 11, 3)) == datetime(2024, 11, 4, 6, tzinfo=UTC)


def test_no_release_is_available_before_its_observation_day_ends():
    # The release is on or after the observation day, so available_at is never before the end of
    # the observation day in UTC either (Chicago midnight trails UTC midnight).
    day = date(2024, 7, 5)
    releases = {day: (1.0, day)}
    (row,) = plan_rows([(day, 1.0)], {}, True, datetime(2026, 1, 1, tzinfo=UTC), 1, releases).rows
    assert row.available_at >= datetime(2024, 7, 6, tzinfo=UTC)
    with pytest.raises(ValueError, match="before observation"):
        plan_rows([(day, 1.0)], {}, True, NOW, 1, {day: (1.0, date(2024, 7, 4))})


def test_first_fetch_with_release_records_uses_the_release_date_not_the_lag():
    # THREEFYTP10: the 2024-01-02 value was first published 2024-01-09 (a week later).
    releases = {date(2024, 1, 2): (0.5, date(2024, 1, 9))}
    plan = plan_rows([(date(2024, 1, 2), 0.5)], {}, True, NOW, 1, releases)
    (row,) = plan.rows
    assert row.available_at == datetime(2024, 1, 10, 6, tzinfo=UTC)
    assert row.basis == BASIS_RELEASE_RECORD and not row.is_revision


def test_monthly_release_lands_weeks_after_the_period():
    # CPI-like: January 2024 first released 2024-02-13.
    releases = {date(2024, 1, 1): (308.4, date(2024, 2, 13))}
    (row,) = plan_rows([(date(2024, 1, 1), 308.4)], {}, True, NOW, 1, releases).rows
    assert row.available_at == datetime(2024, 2, 14, 6, tzinfo=UTC)


def test_a_later_revised_value_is_a_fetch_stamped_revision_after_the_first_release():
    releases = {date(2024, 1, 2): (0.5, date(2024, 1, 9))}
    first, revision = plan_rows([(date(2024, 1, 2), 0.55)], {}, True, NOW, 1, releases).rows
    assert (first.value, first.basis) == (0.5, BASIS_RELEASE_RECORD)
    assert revision.is_revision and revision.value == 0.55
    assert revision.basis == BASIS_FETCH and revision.available_at == NOW
    assert revision.available_at > first.available_at


def test_release_today_never_claims_the_future_and_defers_a_revision():
    releases = {date(2026, 10, 1): (5.0, date(2026, 10, 1))}
    plan = plan_rows([(date(2026, 10, 1), 5.1)], {}, True, NOW, 1, releases)
    (row,) = plan.rows  # the differing value appends on the next run, not at the same instant
    assert row.available_at == NOW and row.value == 5.0


def test_a_release_on_the_first_vintage_date_is_not_a_true_first_print():
    v0 = date(2024, 1, 9)
    releases = {date(2024, 1, 2): (0.5, v0), date(2024, 1, 10): (0.6, date(2024, 1, 11))}
    plan = plan_rows(
        [(date(2024, 1, 2), 0.5), (date(2024, 1, 10), 0.6)],
        {},
        True,
        NOW,
        1,
        releases,
        "daily_level",
        v0,
    )
    old, new = plan.rows
    assert (old.basis, old.available_at) == (
        BASIS_FIRST_VINTAGE,
        datetime(2024, 1, 10, 6, tzinfo=UTC),
    )
    assert new.basis == BASIS_RELEASE_RECORD
    # Without a first vintage date, the same release is an ordinary record.
    plain, _ = plan_rows(
        [(date(2024, 1, 2), 0.5), (date(2024, 1, 10), 0.6)], {}, True, NOW, 1, releases
    ).rows
    assert plain.basis == BASIS_RELEASE_RECORD


def test_a_first_vintage_row_that_was_revised_still_appends_the_revision():
    v0 = date(2024, 1, 9)
    first, revision = plan_rows(
        [(date(2024, 1, 2), 0.55)],
        {},
        True,
        NOW,
        1,
        {date(2024, 1, 2): (0.5, v0)},
        "daily_level",
        v0,
    ).rows
    assert first.basis == BASIS_FIRST_VINTAGE and revision.basis == BASIS_FETCH


def test_first_fetch_rows_fed_back_as_stored_append_nothing():
    # Idempotence: store the first-fetch plan, read back the current value per day (the latest
    # available_at), and the next run plans zero rows.
    v0 = date(2024, 1, 9)
    releases = {
        date(2024, 1, 2): (0.5, v0),
        date(2024, 1, 3): (0.6, date(2024, 1, 11)),
        date(2024, 1, 4): (0.7, date(2024, 1, 12)),
    }
    fetched = [(date(2024, 1, 2), 0.5), (date(2024, 1, 3), 0.65), (date(2024, 1, 4), 0.7)]
    first = plan_rows(fetched, {}, True, NOW, 1, releases, "daily_level", v0)
    assert len(first.rows) == 4  # three first values and one revision
    stored = {r.observation_date: r.value for r in sorted(first.rows, key=lambda r: r.available_at)}
    again = plan_rows(fetched, stored, False, datetime(2026, 10, 2, tzinfo=UTC), 1)
    assert again.rows == []


def test_an_observation_without_a_release_record_fails_loud():
    with pytest.raises(ValueError, match="without a release record"):
        plan_rows([(date(2024, 1, 2), 0.5)], {}, True, NOW, 1, {})


def test_a_day_only_the_release_record_has_is_stored_at_its_first_value():
    releases = {
        date(2024, 1, 2): (0.5, date(2024, 1, 9)),
        date(2024, 1, 3): (0.6, date(2024, 1, 9)),
    }
    plan = plan_rows([(date(2024, 1, 3), 0.6)], {}, True, NOW, 1, releases)
    assert [r.observation_date for r in plan.rows] == [date(2024, 1, 2), date(2024, 1, 3)]


def test_reference_period_series_refuses_a_rule_based_basis():
    assert BASIS_ASSUMED_LAG in RULE_BASES and "declared_rule" in RULE_BASES
    with pytest.raises(ValueError, match="reference_period"):
        plan_rows([(date(2024, 1, 1), 1.0)], {}, True, NOW, 1, None, "reference_period")
    releases = {date(2024, 1, 1): (1.0, date(2024, 2, 13))}
    ok = plan_rows([(date(2024, 1, 1), 1.0)], {}, True, NOW, 1, releases, "reference_period")
    assert ok.rows[0].basis == BASIS_RELEASE_RECORD


def test_later_runs_do_not_need_release_records_on_a_reference_period_series():
    plan = plan_rows([(date(2026, 9, 30), 1.0)], {}, False, NOW, 1, None, "reference_period")
    assert plan.rows[0].basis == BASIS_FETCH


def test_parse_release_records_reads_first_values_and_rejects_a_release_before_its_day():
    payload = {
        "observations": [
            _release("2024-01-02", "0.5", "2024-01-09"),
            _release("2024-01-03", ".", "2024-01-09"),
        ]
    }
    assert parse_release_records(payload) == [(date(2024, 1, 2), 0.5, date(2024, 1, 9))]
    with pytest.raises(ValueError, match="before observation"):
        parse_release_records({"observations": [_release("2024-01-09", "1", "2024-01-02")]})
    with pytest.raises(ValueError):
        parse_release_records({})


def test_merge_keeps_the_earliest_release_and_rejects_two_first_values():
    a = [(date(2024, 1, 2), 0.5, date(2024, 1, 9))]
    b = [(date(2024, 1, 2), 0.7, date(2024, 8, 12))]
    assert merge_release_records([b, a]) == {date(2024, 1, 2): (0.5, date(2024, 1, 9))}
    with pytest.raises(ValueError, match="two first values"):
        merge_release_records([a, [(date(2024, 1, 2), 0.6, date(2024, 1, 9))]])


def test_release_windows_tile_the_span_within_the_vendor_cap():
    windows = release_windows(date(1962, 1, 2), date(2026, 12, 16), 2000)
    assert windows[0][0] == date(1962, 1, 2) and windows[-1][1] == date(2026, 12, 16)
    for (_, hi), (lo, _) in zip(windows, windows[1:], strict=False):
        assert (lo - hi).days == 1
    assert all((hi - lo).days + 1 <= 2000 for lo, hi in windows)
    assert release_windows(date(2026, 1, 1), date(2026, 1, 1), 5) == [
        (date(2026, 1, 1), date(2026, 1, 1))
    ]
    with pytest.raises(ValueError):
        release_windows(date(2026, 1, 1), date(2026, 1, 2), 0)


def test_identity_audit_counts_days_off_and_one_sided_days_without_repair():
    left = {date(2026, 1, 1): 4.0, date(2026, 1, 2): 4.1, date(2026, 1, 3): 4.2}
    right = {date(2026, 1, 1): 3.5, date(2026, 1, 2): 3.5, date(2026, 1, 3): 3.5}
    whole = {date(2026, 1, 1): 0.5, date(2026, 1, 2): 0.62, date(2026, 1, 4): 0.1}
    result = audit_identity(whole, left, right, 0.011, "t")
    assert (result.n_common, result.n_off, result.n_one_sided) == (2, 1, 2)
    assert result.worst == pytest.approx(0.02)


def test_the_fixed_code_sets_match_the_migration_seed():
    sql = (
        Path(__file__).parents[3] / "production/migrations/683_economic_series_release_record.sql"
    ).read_text()
    seeded = lambda ns: set(re.findall(rf"\('{ns}', '(\w+)'", sql))  # noqa: E731
    assert seeded("economic_series_kind") == set(KINDS)
    assert seeded("economic_series_basis") == {
        BASIS_RELEASE_RECORD,
        BASIS_FIRST_VINTAGE,
        BASIS_ASSUMED_LAG,
        BASIS_FETCH,
        "declared_rule",
    }
    assert seeded("economic_series_source") == {"fred", "nyfed", "yahoo"}
    # The observation check constraint admits exactly the seeded bases.
    check = re.search(r"availability_basis IN \(([^)]*)\)", sql).group(1)
    assert set(re.findall(r"'(\w+)'", check)) == seeded("economic_series_basis")


# --- FredSource.fetch with a mocked HTTP layer (todo 482) ---


def _fred_transport(
    calls,
    *,
    vintage_dates=("2024-01-09",),
    obs_days=("2024-01-02", "2024-01-03"),
    releases=("2024-01-09", "2024-01-12"),
):
    """A mock of the three FRED endpoints; records (path, params) per request."""

    def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        calls.append((request.url.path, params))
        if request.url.path.endswith("/series/observations"):
            if "output_type" not in params:
                obs = [{"date": d, "value": "0.5"} for d in obs_days]
                return httpx.Response(200, json={"observations": obs})
            lo, hi = params["realtime_start"], params["realtime_end"]
            # ALFRED clips realtime_start to the requested start: an observation first released
            # before the window is returned with realtime_start = the window start. A request
            # window ending before the first vintage has nothing to return.
            obs = [
                {"date": d, "value": "0.5", "realtime_start": max(rel, lo)}
                for d, rel in zip(obs_days, releases, strict=True)
                if rel <= hi and hi >= vintage_dates[0]
            ]
            return httpx.Response(200, json={"observations": obs})
        if request.url.path.endswith("/series/vintagedates"):
            return httpx.Response(200, json={"vintage_dates": list(vintage_dates)})
        if request.url.path.endswith("/fred/series"):
            return httpx.Response(200, json={"seriess": [{"units": "Percent"}]})
        return httpx.Response(404)

    return httpx.MockTransport(handler)


async def _fetch(source, calls, release_records, **transport):
    async with httpx.AsyncClient(transport=_fred_transport(calls, **transport)) as client:
        return await source.fetch("DGS10", client, release_records)


async def test_fred_fetch_without_release_records_makes_no_alfred_requests():
    calls: list = []
    out = await _fetch(FredSource("key", 1, 2000), calls, False)
    series = out["DGS10"]
    assert series.unit == "percent" and series.releases is None and series.first_vintage is None
    assert not any("output_type" in p for _, p in calls)
    assert not any(path.endswith("vintagedates") for path, _ in calls)


async def test_fred_fetch_windows_the_release_records_and_ends_at_chicago_today(monkeypatch):
    monkeypatch.setattr(fred_module, "release_today", lambda: date(2024, 1, 14))
    calls: list = []
    out = await _fetch(FredSource("key", 1, 5), calls, True)
    windows = [(p["realtime_start"], p["realtime_end"]) for _, p in calls if "output_type" in p]
    # The first vintage V0 (2024-01-09) to the clamped end 2024-01-14, five calendar days a window;
    # nothing is requested before V0.
    assert windows == [("2024-01-09", "2024-01-13"), ("2024-01-14", "2024-01-14")]
    assert all(p["output_type"] == "4" for _, p in calls if "output_type" in p)
    series = out["DGS10"]
    assert series.releases == {
        date(2024, 1, 2): (0.5, date(2024, 1, 9)),
        date(2024, 1, 3): (0.5, date(2024, 1, 12)),
    }
    assert series.first_vintage == date(2024, 1, 9)
    vintage_call = next(p for path, p in calls if path.endswith("vintagedates"))
    assert vintage_call["sort_order"] == "asc" and vintage_call["limit"] == "1"


async def test_fred_fetch_starts_the_windows_at_v0_so_older_observations_get_first_vintage(
    monkeypatch,
):
    monkeypatch.setattr(fred_module, "release_today", lambda: date(2024, 1, 14))
    calls: list = []
    # Two observations predate V0 (2024-01-09); their true first release is unknown (earlier).
    out = await _fetch(
        FredSource("key", 1, 2000),
        calls,
        True,
        obs_days=("2023-12-28", "2024-01-02", "2024-01-10"),
        releases=("2023-12-29", "2024-01-03", "2024-01-11"),
    )
    (window,) = [p for _, p in calls if "output_type" in p]
    assert window["realtime_start"] == "2024-01-09"
    series = out["DGS10"]
    v0 = date(2024, 1, 9)
    assert series.releases == {
        date(2023, 12, 28): (0.5, v0),
        date(2024, 1, 2): (0.5, v0),
        date(2024, 1, 10): (0.5, date(2024, 1, 11)),
    }
    plan = plan_rows(
        [(d, 0.5) for d in sorted(series.releases)],
        {},
        True,
        NOW,
        1,
        series.releases,
        "daily_level",
        series.first_vintage,
    )
    assert [r.basis for r in plan.rows] == [
        BASIS_FIRST_VINTAGE,
        BASIS_FIRST_VINTAGE,
        BASIS_RELEASE_RECORD,
    ]


async def test_fred_fetch_fails_the_series_when_the_first_vintage_is_missing(monkeypatch):
    monkeypatch.setattr(fred_module, "release_today", lambda: date(2024, 1, 14))
    with pytest.raises(SourceError, match="vintage"):
        await _fetch(FredSource("key", 1, 2000), [], True, vintage_dates=())


def test_parse_first_vintage_takes_the_first_date():
    assert parse_first_vintage({"vintage_dates": ["1991-01-02", "1991-01-03"]}) == date(1991, 1, 2)
    with pytest.raises(ValueError):
        parse_first_vintage({"vintage_dates": []})


def test_release_today_is_the_chicago_calendar_date(monkeypatch):
    class _Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2024, 1, 15, 3, 0, tzinfo=UTC).astimezone(tz)  # 21:00 on the 14th

    monkeypatch.setattr(fred_module, "datetime", _Clock)
    assert fred_module.release_today() == date(2024, 1, 14)


# --- writer execute and _write_series with a fake pool (todo 482) ---


class _Conn:
    def __init__(self, coverage_ids, coverage_row=None):
        self._coverage_ids = coverage_ids
        self._coverage_row = coverage_row

    async def fetch(self, sql, *args):
        if "FROM economic_series_observation_coverage" in sql:
            return [{"series_id": i} for i in self._coverage_ids]
        return []  # no stored observations

    async def fetchrow(self, sql, *args):
        return self._coverage_row

    async def execute(self, *args):
        raise AssertionError("a refused series writes nothing")

    def transaction(self):
        return contextlib.nullcontext()


class _Pool:
    def __init__(self, conn):
        self._conn = conn

    @contextlib.asynccontextmanager
    async def acquire(self):
        yield self._conn


class _Recorder:
    name = "fred"

    def __init__(self):
        self.flags: dict[str, bool] = {}

    def validate(self, entry_id):
        pass

    async def fetch(self, entry_id, client, release_records=False):
        self.flags[entry_id] = release_records
        return {}


async def test_execute_asks_for_release_records_only_for_series_without_coverage(monkeypatch):
    recorder = _Recorder()
    entries = [
        {"source": "fred", "series_id": "NEW", "kind": "daily_level", "consumer": "c"},
        {"source": "fred", "series_id": "OLD", "kind": "daily_level", "consumer": "c"},
    ]

    async def load_apr(conn, patterns):
        return {"infra.economic_series.sources": entries}

    async def no_audits(self, pool, tolerance):
        return 0

    monkeypatch.setattr(writer_module, "load_apr_dict_async", load_apr)
    monkeypatch.setattr(EconomicSeriesWriter, "_sources", lambda self, a, w: {"fred": recorder})
    monkeypatch.setattr(EconomicSeriesWriter, "_run_audits", no_audits)
    writer = EconomicSeriesWriter("dsn", object(), [])
    await writer.execute(_Pool(_Conn({"OLD"})))
    assert recorder.flags == {"NEW": True, "OLD": False}


async def test_write_series_refuses_a_kind_change_and_a_unit_change():
    series = Series("percent", [(date(2024, 1, 2), 0.5)])
    writer = EconomicSeriesWriter("dsn", object(), [])
    changed_kind = _Pool(_Conn(set(), {"unit": "percent", "kind": "reference_period"}))
    with pytest.raises(_SeriesFailure, match="kind changed from reference_period to daily_level"):
        await writer._write_series(changed_kind, "fred", "DGS10", series, 1, "daily_level")
    changed_unit = _Pool(_Conn(set(), {"unit": "index", "kind": "daily_level"}))
    with pytest.raises(_SeriesFailure, match="unit changed"):
        await writer._write_series(changed_unit, "fred", "DGS10", series, 1, "daily_level")
