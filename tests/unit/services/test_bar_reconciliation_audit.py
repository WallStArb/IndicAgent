"""D7 nightly reconciliation audit: every check is a pure function tested on fixtures (plan 185-23).

No database, no clock: datetimes and dates arrive as data. The IO layer of
services/bar_reconciliation_audit.py only loads these inputs and reports the results.
"""

from __future__ import annotations

import dataclasses
import math
from datetime import UTC, date, datetime, timedelta

import pytest

from services import bar_integrity_intraday as intraday
from services import bar_reconciliation_audit as audit
from services import bar_reconciliation_checks
from services.bar_integrity_intraday import session_slots
from services.bar_reconciliation_audit import (
    stale_unlisted_members,
    stale_unlisted_result,
)
from services.bar_reconciliation_checks import (
    bucket_fine_volume,
    check_adjusted_vs_trades,
    check_completeness,
    check_dividend_freshness,
    check_late_heads,
    check_listing_venue_coverage,
    check_masked_slots,
    check_nightly_skipped,
    check_partial_daily,
    check_route_disagreement,
    check_stray_sources,
    check_switches,
    check_unconfirmed_empty,
    check_unexplained_seams,
    completeness_cells,
    confirmed_spans_from_requests,
    nightly_run_status,
)
from services.ohlcv_coverage_writer import _LEDGER_LOCK_EXCLUSIVE_SQL
from src.intelligence.bars.daily_rule import RULE_VERSION
from src.intelligence.bars.gap_plan import AnsweredWindows
from src.intelligence.bars.sessions import nyse_sessions
from tests.unit._source_grep_helpers import read_source

D0 = date(2026, 9, 21)
D1 = date(2026, 9, 22)


# ---------------------------------------------------------------------------
# SMART vs venue
# ---------------------------------------------------------------------------


class TestRouteDisagreement:
    def test_venue_close_within_tolerance_passes_beyond_fails(self):
        rows = [
            ("ABC", D0, "SMART", 100.0),
            ("ABC", D0, "NYSE", 100.03),  # 3 bp
            ("ABC", D1, "SMART", 100.0),
            ("ABC", D1, "ARCA", 100.10),  # 10 bp
        ]
        result = check_route_disagreement(rows, 0.0005)
        assert result.n_findings == 1
        assert result.samples == ("ABC|2026-09-22|ARCA",)

    def test_with_listing_only_the_listing_venue_is_judged(self):
        rows = [
            ("ABC", D0, "SMART", 100.0),
            ("ABC", D0, "NYSE", 101.0),  # listing venue: judged, differs
            ("ABC", D0, "ARCA", 101.0),  # non-listing: expected to differ, not judged
            ("XYZ", D0, "SMART", 50.0),
            ("XYZ", D0, "ISLAND", 51.0),  # ISLAND is the NASDAQ listing route
        ]
        result = check_route_disagreement(rows, 0.0005, listing={"ABC": "NYSE", "XYZ": "NASDAQ"})
        assert result.samples == ("ABC|2026-09-21|NYSE", "XYZ|2026-09-21|ISLAND")

    def test_venue_row_without_a_smart_answer_is_not_judged(self):
        assert check_route_disagreement([("ABC", D0, "NYSE", 1.0)], 0.0005).n_findings == 0


# ---------------------------------------------------------------------------
# TRADES vs ADJUSTED_LAST
# ---------------------------------------------------------------------------


class TestAdjustedVsTrades:
    @staticmethod
    def _pairs(step_on: date):
        days = [date(2026, 9, d) for d in (14, 15, 16, 17, 18)]
        # A 3% dividend on step_on: adjusted closes before it are scaled by 0.97.
        return {
            "ABC": [(d, 100.0, 100.0 * (0.97 if d < step_on else 1.0)) for d in days],
        }

    def test_ratio_step_on_a_recorded_dividend_date_passes(self):
        step = date(2026, 9, 16)
        assert check_adjusted_vs_trades(self._pairs(step), {("ABC", step)}, 0.02).n_findings == 0

    def test_unexplained_ratio_step_fails(self):
        step = date(2026, 9, 16)
        result = check_adjusted_vs_trades(self._pairs(step), set(), 0.02)
        assert result.n_findings == 1
        assert result.samples == ("ABC|2026-09-16",)

    def test_split_recorded_on_the_last_old_scale_day_explains_the_next_days_step(self):
        step = date(2026, 9, 16)
        old_scale_last = date(2026, 9, 15)
        pairs = self._pairs(step)
        assert check_adjusted_vs_trades(pairs, {("ABC", old_scale_last)}, 0.02).n_findings == 0

    def test_step_below_the_threshold_is_not_a_finding(self):
        days = [date(2026, 9, 14), date(2026, 9, 15)]
        pairs = {"ABC": [(days[0], 100.0, 99.5), (days[1], 100.0, 100.0)]}
        assert check_adjusted_vs_trades(pairs, set(), 0.02).n_findings == 0


# ---------------------------------------------------------------------------
# Unexplained seams
# ---------------------------------------------------------------------------


class TestUnexplainedSeams:
    @staticmethod
    def _closes(jump_sigmas: float):
        # Alternating +-1% log returns, then one jump of jump_sigmas robust scales. The
        # median absolute deviation of those returns is 0.01, so the scale is 1.4826 * 0.01.
        start = date(2026, 6, 1)
        closes = [100.0]
        for i in range(59):
            closes.append(closes[-1] * math.exp(0.01 if i % 2 == 0 else -0.01))
        closes.append(closes[-1] * math.exp(1.4826 * 0.01 * jump_sigmas))
        days = [start + timedelta(days=i) for i in range(len(closes))]
        return {"ABC": list(zip(days, closes, strict=True))}, days[-1]

    def test_twelve_sigma_jump_without_corporate_action_fails(self):
        closes, jump_day = self._closes(12.0)
        result = check_unexplained_seams(closes, set(), set(), 8.0, judge_from=jump_day)
        assert result.n_findings == 1
        assert result.samples == (f"ABC|{jump_day.isoformat()}",)

    def test_twelve_sigma_jump_with_corporate_action_passes(self):
        closes, jump_day = self._closes(12.0)
        result = check_unexplained_seams(
            closes, {("ABC", jump_day)}, set(), 8.0, judge_from=jump_day
        )
        assert result.n_findings == 0

    def test_twelve_sigma_jump_with_quarantine_flag_passes(self):
        closes, jump_day = self._closes(12.0)
        result = check_unexplained_seams(
            closes, set(), {("ABC", jump_day)}, 8.0, judge_from=jump_day
        )
        assert result.n_findings == 0

    def test_split_effective_date_is_the_last_old_scale_day(self):
        closes, jump_day = self._closes(12.0)
        prev_day = closes["ABC"][-2][0]
        result = check_unexplained_seams(
            closes, {("ABC", prev_day)}, set(), 8.0, judge_from=jump_day
        )
        assert result.n_findings == 0

    def test_quarantined_bar_dropped_between_the_pair_explains_the_jump(self):
        closes, jump_day = self._closes(12.0)
        # The tradeable view drops a quarantined bar, so the pair spans its day.
        gap_day = jump_day - timedelta(days=1)
        series = closes["ABC"][:-2] + [closes["ABC"][-1]]
        result = check_unexplained_seams(
            {"ABC": series}, set(), {("ABC", gap_day)}, 8.0, judge_from=jump_day
        )
        assert result.n_findings == 0

    def test_ordinary_move_passes(self):
        closes, jump_day = self._closes(3.0)
        assert (
            check_unexplained_seams(closes, set(), set(), 8.0, judge_from=jump_day).n_findings == 0
        )

    def test_returns_before_the_judged_window_are_not_judged(self):
        closes, jump_day = self._closes(12.0)
        later = jump_day + timedelta(days=1)
        assert check_unexplained_seams(closes, set(), set(), 8.0, judge_from=later).n_findings == 0


# ---------------------------------------------------------------------------
# Heads and empty history
# ---------------------------------------------------------------------------


class TestLateHeads:
    def test_head_later_than_first_known_trade_fails(self):
        inventory = {"AMD": date(2006, 10, 2), "PEP": date(2006, 10, 2)}
        lineage = {"AMD": date(2015, 1, 2), "PEP": date(2006, 10, 2)}
        result = check_late_heads(inventory, lineage)
        assert result.n_findings == 1
        assert result.samples == ("AMD|first_trade=2006-10-02|head=2015-01-02",)

    def test_inventory_name_without_canonical_rows_fails(self):
        assert check_late_heads({"XYZ": D0}, {}).n_findings == 1


class TestListingVenueCoverage:
    def test_moved_names_without_rows_or_without_a_closed_span_are_findings(self):
        inventory = ["AMD", "CSX", "TLT", "PEP"]
        stored = {
            "AMD": (2, 1),  # closed former span + open current span
            "CSX": (1, 0),  # one open span: the former venue never got recorded
            "PEP": (3, 2),
        }
        result = check_listing_venue_coverage(inventory, stored)
        assert result.n_findings == 2
        assert result.samples == ("CSX|no_closed_span", "TLT|no_rows")

    def test_empty_inventory_is_clean(self):
        assert check_listing_venue_coverage([], {}).n_findings == 0


class TestUnconfirmedEmpty:
    def test_row_covered_by_a_confirmed_span_passes_uncovered_fails(self):
        t = datetime(2010, 1, 1, tzinfo=UTC)
        rows = [("ABC", t, t + timedelta(days=100)), ("XYZ", t, t + timedelta(days=100))]
        confirmed = {"ABC": [(t - timedelta(days=1), t + timedelta(days=100))]}
        result = check_unconfirmed_empty(rows, confirmed, slack=timedelta(days=1))
        assert result.n_findings == 1
        assert result.samples == ("XYZ|2010-01-01",)


class TestConfirmedSpansFromRequests:
    T = datetime(2010, 1, 1, tzinfo=UTC)
    SLACK = timedelta(days=2)

    def _rows(self, routes, primary="NYSE"):
        end = self.T + timedelta(days=100)
        rows = [("run", "SMART", primary, self.T, end)]
        rows += [("run", route, None, self.T, end) for route in routes]
        return rows

    def test_span_confirmed_when_every_non_primary_venue_answered_no_data(self):
        venues = ["NYSE", "ARCA", "ISLAND"]
        (span,) = confirmed_spans_from_requests(
            self._rows(["ARCA", "ISLAND"]), venues, slack=self.SLACK
        )
        assert span == (self.T, self.T + timedelta(days=100))

    def test_span_unconfirmed_when_a_required_venue_is_silent(self):
        venues = ["NYSE", "ARCA", "ISLAND"]
        assert confirmed_spans_from_requests(self._rows(["ARCA"]), venues, slack=self.SLACK) == []

    def test_island_is_the_nasdaq_primary(self):
        venues = ["NYSE", "ISLAND"]
        rows = self._rows(["NYSE"], primary="NASDAQ")
        assert len(confirmed_spans_from_requests(rows, venues, slack=self.SLACK)) == 1


class TestPartialDaily:
    def test_latest_answer_fetched_before_the_close_is_partial(self):
        sessions = nyse_sessions(D0, D1)
        close_d0 = sessions[D0][1]
        latest = [
            ("NVR", D0, close_d0 - timedelta(minutes=51)),  # fetched 19:09 UTC: partial
            ("LLY", D0, close_d0 + timedelta(hours=12)),  # re-fetched next morning: final
        ]
        result = check_partial_daily(latest, sessions)
        assert result.n_findings == 1
        assert result.samples[0].startswith("NVR|2026-09-21|")


# ---------------------------------------------------------------------------
# Dividend freshness, stray sources, switches, nightly
# ---------------------------------------------------------------------------


class TestDividendFreshness:
    def test_coverage_more_than_max_sessions_behind_fails_missing_fails(self):
        sessions = [date(2026, 9, d) for d in (21, 22, 23, 24, 25, 28, 29, 30)]
        coverage = {"FRESH": date(2026, 9, 28), "STALE": date(2026, 9, 22), "NONE": None}
        result = check_dividend_freshness(coverage, date(2026, 9, 30), 3, session_dates=sessions)
        assert result.n_findings == 2
        assert set(result.samples) == {"STALE|covered_to=2026-09-22", "NONE|no_coverage"}

    def test_exactly_max_sessions_behind_passes(self):
        sessions = [date(2026, 9, d) for d in (24, 25, 28, 29)]
        result = check_dividend_freshness(
            {"A": date(2026, 9, 24)}, date(2026, 9, 29), 3, session_dates=sessions
        )
        assert result.n_findings == 0


class TestStraySources:
    def test_pairs_the_derivation_does_not_write_count(self):
        counts = {
            ("1d", ("ibkr", "named")): 10,
            ("1d", ("ibkr", "venue")): 1,
            ("1d", ("ibkr", "fallback")): 4,
            ("1d", ("yahoo", "consolidated")): 2,
            ("15m", ("derived", "5m_grid")): 100,
            ("15m", ("ibkr", "named")): 7,
            ("5m", ("ibkr", "named")): 999,  # 5m is not a derived timeframe: not judged
        }
        result = check_stray_sources(counts)
        assert result.n_findings == 10 + 1 + 4 + 2 + 7
        assert set(result.samples) == {
            "1d:ibkr/named=10",
            "1d:ibkr/venue=1",
            "1d:ibkr/fallback=4",
            "1d:yahoo/consolidated=2",
            "15m:ibkr/named=7",
        }

    def test_the_retired_vendor_is_a_stray_daily_pair(self):
        assert check_stray_sources({("1d", ("tradier", "consolidated")): 5}).n_findings == 5


class TestSwitches:
    def test_venue_switch_true_while_the_verdict_failed_counts(self):
        apr = {
            "venue_bars_1d": True,
            "venue_bars_intraday": False,
            "intraday_recovery_unlocked": False,
        }
        result = check_switches(apr, {"1d": False, "5m": False})
        assert result.n_findings == 1
        assert result.samples == ("venue_bars_1d=true|verdict_passed=false",)

    def test_switches_matching_the_verdict_pass(self):
        apr = {
            "venue_bars_1d": False,
            "venue_bars_intraday": False,
            "intraday_recovery_unlocked": False,
        }
        assert check_switches(apr, {"1d": False, "5m": False}) == audit.CheckResult(0, ())

    def test_recovery_unlocked_is_reported_but_not_counted(self):
        apr = {
            "venue_bars_1d": False,
            "venue_bars_intraday": False,
            "intraday_recovery_unlocked": True,
        }
        result = check_switches(apr, {"1d": False, "5m": False})
        assert result.n_findings == 0
        assert result.samples == ("intraday_recovery_unlocked=true (informational)",)


class TestNightlySkipped:
    NOW = datetime(2026, 10, 3, 6, 0, tzinfo=UTC)

    def _status(self, status, hours_ago=2.0, **extra):
        finished = self.NOW - timedelta(hours=hours_ago)
        return {"status": status, "finished_at": finished.isoformat(), **extra}

    def test_success_within_age_passes(self):
        assert (
            check_nightly_skipped(
                self._status("success"), now=self.NOW, max_age_hours=26
            ).n_findings
            == 0
        )

    def test_lease_timeout_fails(self):
        status = self._status("failed_lease_timeout", lease_timeout_legs=["compute"])
        result = check_nightly_skipped(status, now=self.NOW, max_age_hours=26)
        assert result.n_findings == 1
        assert result.samples == ("status=failed_lease_timeout|legs=compute",)

    def test_missing_status_fails(self):
        assert check_nightly_skipped(None, now=self.NOW, max_age_hours=26).samples == ("no_status",)

    def test_stale_success_is_a_skipped_night(self):
        result = check_nightly_skipped(
            self._status("success", hours_ago=30), now=self.NOW, max_age_hours=26
        )
        assert result.n_findings == 1
        assert result.samples[0].startswith("stale|finished_at=")

    def test_run_that_never_finished_fails(self):
        status = {"status": "started", "started_at": self.NOW.isoformat(), "finished_at": None}
        assert check_nightly_skipped(status, now=self.NOW, max_age_hours=26).n_findings == 1


class TestNightlyRunStatus:
    """Todo 513: D7 reads the Alpaca nightly's request rows, not the deleted IBKR status file."""

    NOW = datetime(2026, 11, 24, 6, 0, tzinfo=UTC)

    def _run(self, hours_ago, n_failed=0, n_requests=3058):
        return {
            "finished_at": self.NOW - timedelta(hours=hours_ago),
            "n_requests": n_requests,
            "n_failed": n_failed,
        }

    def _judge(self, run):
        status = nightly_run_status(run, now=self.NOW, running_minutes=30)
        assert status != "running"
        return check_nightly_skipped(status, now=self.NOW, max_age_hours=26)

    def test_a_clean_recent_run_passes(self):
        assert self._judge(self._run(1.0)).n_findings == 0

    def test_a_failed_request_is_a_finding_with_its_count(self):
        result = self._judge(self._run(1.0, n_failed=2))
        assert result.samples == ("status=failed(2 of 3058)",)

    def test_a_run_older_than_the_window_is_a_skipped_night(self):
        result = self._judge(self._run(30.0))
        assert result.samples[0].startswith("stale|finished_at=")

    def test_no_run_in_the_window_is_a_finding(self):
        assert self._judge(None).samples == ("no_status",)

    def test_the_check_reads_the_run_through_fetchrow_and_leaves_a_running_run_unjudged(self):
        params = audit._Params.from_apr({})

        class _Conn:
            def __init__(self, row):
                self.row, self.args = row, None

            async def fetchrow(self, sql, *args):
                assert "FILTER (WHERE outcome IN ('failed', 'timeout'))" in sql
                self.args = args
                return self.row

        import asyncio

        def judge(row, now=self.NOW):
            return asyncio.run(
                audit.BarReconciliationAudit._nightly_skipped(_Conn(row), params, now)
            )

        running = {"finished_at": self.NOW - timedelta(minutes=5), "n_requests": 9, "n_failed": 1}
        assert judge(running).n_judged == 0 and judge(running).result.n_findings == 0
        assert judge(self._run(1.0)).n_judged == 1
        failing = judge(self._run(1.0, n_failed=1)).result
        assert failing.n_findings == 1

    def test_a_run_still_answering_is_unjudged_not_a_finding(self):
        recent = {
            "finished_at": self.NOW - timedelta(minutes=5),
            "n_requests": 100,
            "n_failed": 3,
        }
        assert nightly_run_status(recent, now=self.NOW, running_minutes=30) == "running"
        just_done = {**recent, "finished_at": self.NOW - timedelta(minutes=31)}
        assert nightly_run_status(just_done, now=self.NOW, running_minutes=30) != "running"


# ---------------------------------------------------------------------------
# Completeness and masked slots (todo 462)
# ---------------------------------------------------------------------------

# 2026-09-21 (Monday) is a full NYSE session: 13:30-20:00 UTC.
OPEN = datetime(2026, 9, 21, 13, 30, tzinfo=UTC)
FIVE = timedelta(minutes=5)


class TestSessionGrid:
    def test_slots_are_session_anchored(self):
        sessions = nyse_sessions(D0, D0)
        hours = session_slots(sessions, 60, OPEN, OPEN + timedelta(hours=8))
        assert hours[0] == OPEN
        assert hours[1] == OPEN + timedelta(hours=1)
        assert len(hours) == 7  # 09:30, 10:30, ... 15:30
        assert len(session_slots(sessions, 5, OPEN, OPEN + timedelta(hours=8))) == 78

    def test_fine_volume_buckets_to_the_session_anchored_slot(self):
        sessions = nyse_sessions(D0, D0)
        fine = [(OPEN + FIVE * i, 10) for i in range(14)]  # 09:30 .. 10:35
        by_hour = bucket_fine_volume(fine, sessions, 60)
        assert by_hour == {OPEN: 120, OPEN + timedelta(hours=1): 20}
        by_15 = bucket_fine_volume(fine, sessions, 15)
        assert by_15[OPEN] == 30 and len(by_15) == 5


class TestCompleteness:
    def test_real_bar_or_answered_window_counts_complete_unanswered_hole_does_not(self):
        slots = [OPEN + FIVE * i for i in range(4)]
        stored = [slots[0]]
        answered = AnsweredWindows.from_rows([(slots[1], slots[2] + FIVE)])
        (cell,) = completeness_cells("ABC", "5m", slots, stored, answered, FIVE)
        assert (cell.year, cell.n_expected, cell.n_complete) == (2026, 4, 3)
        assert cell.share == pytest.approx(0.75)

    def test_last_1h_slot_ends_at_the_close_so_an_answered_window_to_the_close_covers_it(self):
        sessions = nyse_sessions(D0, D0)
        close = sessions[D0][1]
        last_hour = close - timedelta(minutes=30)  # 15:30 ET, a 30-minute slot
        answered = AnsweredWindows.from_rows([(OPEN, close)])
        (cell,) = completeness_cells(
            "ABC", "1h", [last_hour], [], answered, timedelta(hours=1), sessions
        )
        assert cell.n_complete == 1
        (no_sessions,) = completeness_cells(
            "ABC", "1h", [last_hour], [], answered, timedelta(hours=1)
        )
        assert no_sessions.n_complete == 0

    def test_a_full_unanswered_year_is_reported_by_symbol_and_year_metric_by_timeframe(self):
        year_2025 = [datetime(2025, 3, 3, 14, 30, tzinfo=UTC) + FIVE * i for i in range(10)]
        year_2026 = [OPEN + FIVE * i for i in range(10)]
        cells = completeness_cells(
            "ABC", "5m", year_2025 + year_2026, year_2026, AnsweredWindows(), FIVE
        ) + completeness_cells("XYZ", "5m", year_2026, year_2026, AnsweredWindows(), FIVE)
        result, pooled = check_completeness(cells, 0.996)
        assert result.n_findings == 1
        assert result.samples == ("ABC|5m|2025|share=0.0000",)
        # The metric side carries the timeframe only: one pooled share per timeframe.
        assert pooled == {"5m": pytest.approx(20 / 30)}


class TestMaskedSlots:
    SLOT = OPEN

    def test_placeholder_over_real_fine_volume_counts(self):
        result = check_masked_slots({self.SLOT: "placeholder"}, {self.SLOT: 500})
        assert result.n_findings == 1

    def test_missing_coarse_row_over_real_fine_volume_counts(self):
        assert check_masked_slots({}, {self.SLOT: 500}).n_findings == 1

    def test_real_coarse_bar_over_the_same_slot_counts_zero(self):
        assert check_masked_slots({self.SLOT: "real"}, {self.SLOT: 500}).n_findings == 0

    def test_placeholder_with_no_fine_volume_counts_zero(self):
        assert check_masked_slots({self.SLOT: "placeholder"}, {self.SLOT: 0}).n_findings == 0
        assert check_masked_slots({self.SLOT: "placeholder"}, {}).n_findings == 0

    def test_partial_constituents_bar_is_not_masked(self):
        # It carries the real volume of the constituents that exist; reported separately.
        assert check_masked_slots({self.SLOT: "partial"}, {self.SLOT: 500}).n_findings == 0

    def test_twelve_consecutive_masked_slots_for_one_name_and_day_count_twelve(self):
        slots = [OPEN + timedelta(minutes=15) * i for i in range(12)]
        coarse = dict.fromkeys(slots, "placeholder")
        fine = dict.fromkeys(slots, 100)
        assert check_masked_slots(coarse, fine).n_findings == 12


# ---------------------------------------------------------------------------
# Metric labels (T-185-23-04)
# ---------------------------------------------------------------------------


def test_metrics_are_never_labeled_by_symbol():
    source = read_source("services", "bar_reconciliation_audit.py")
    metric_names = ("FINDINGS_TOTAL", "COMPLETENESS_SHARE", "VENDOR_")
    emits = [
        line
        for line in source.splitlines()
        if any(name in line for name in metric_names) and (".add(" in line or ".set(" in line)
    ]
    assert emits, "no metric emission found"
    for line in emits:
        assert "symbol" not in line, line
    # The plan's acceptance grep: no line naming a symbol calls add(.
    assert not [line for line in source.splitlines() if "symbol" in line and "add(" in line.lower()]


# ---------------------------------------------------------------------------
# The 1d verdict report (plan 185-33 Task 2): loaders on a fake connection, never the live DB
# ---------------------------------------------------------------------------


class _FakeConn:
    """Answers the report's reads by SQL constant and records the writes (todo 494)."""

    def __init__(self, names: dict[str, dict]):
        self.names = names
        self.facts: list[tuple] = []
        self.written_floor = None

    async def fetch(self, sql, *args):
        if sql == audit._SELECT_POLICY_1D_SQL:
            return [
                {
                    "timeframe": "1d",
                    "symbol": None,
                    "valid_from": date(2000, 1, 1),
                    "valid_to": None,
                    "ingress_mode": "observed",
                    "primary_source": "alpaca",
                    "fallback_source": "ibkr",
                }
            ]
        if sql == audit._LINEAGE_MISSING_SQL:
            return [
                {"symbol": s, "bar_date": d, "visible": v}
                for s, n in self.names.items()
                for d, v in n.get("lineage", [])
            ]
        if sql in (audit._EMPTY_SESSIONS_SQL,):
            return []
        if sql == audit._LATEST_1D_LOAD_SQL:
            return []
        if sql == audit._LISTING_END_SQL:
            return [
                {"symbol": s, "last_session": n["listing_end"]}
                for s, n in self.names.items()
                if "listing_end" in n
            ]
        if sql == audit._CURRENT_MEMBERS_SQL:
            return [{"symbol": s} for s, n in self.names.items() if n.get("member")]
        symbol = args[0]
        data = self.names[symbol]
        if sql == audit._SELECT_DAILY_RAW_SQL:
            return data["observations"]
        if sql == audit._SELECT_STORED_1D_SQL:
            return data["stored"]
        if sql == audit._SELECT_CURRENT_1D_DIGESTS_SQL:
            return data.get("digests", [])
        return []  # splits, flags

    async def fetchval(self, sql, *args):
        if sql == audit._FIRST_1D_BAR_SQL:
            return datetime(2024, 1, 2, tzinfo=UTC)
        if sql == audit._DELIVERED_1D_SESSION_SQL:
            return getattr(self, "delivered", None)  # None: the capture is not read, nothing older
        return len(self.facts)  # the read-back count in _write_verdicts

    async def executemany(self, sql, facts):
        self.facts.extend(facts)


def test_a_name_without_history_is_judged_failing_not_missing():
    """Todo 502: a promotion candidate with no 1d history gets verdict rows (session
    coverage 0, failed), never an absent verdict the gate would hold as missing."""
    conn, run = _run({"EEE": {"observations": [], "stored": []}})
    rows = [f for f in run.facts if f[1] == "EEE|1d"]
    assert len(rows) == 13  # nine verdicts plus four informational facts
    coverage = next(f for f in rows if f[2] == "session_coverage")
    assert coverage[5] is False and coverage[3] == 0.0  # judged, with a named failing check


def test_the_1d_verdict_names_are_the_backfill_dimension(monkeypatch):
    """Todo 502: execute passes the backfill universe (every active name) to the 1d verdict
    report, not the promoted compute_1d set."""
    captured: dict[str, list[str]] = {}

    async def spy(self, conn, integ, window, names, seam_samples, run_start, **kw):
        captured["names"] = names
        run = audit._VerdictRun([], {}, {}, {}, 0, [], ())
        return run

    monkeypatch.setattr(audit.BarReconciliationAudit, "_verdict_report_1d", spy)
    from types import SimpleNamespace

    _Judged = audit._Judged

    async def stub(*a, **kw):
        # checks read .result and .n_judged off each _Judged outcome
        return _Judged(result=SimpleNamespace(samples=[], masked=[], completeness=None), n_judged=0)

    for name in (
        "_route_disagreement",
        "_adjusted_vs_trades",
        "_seams",
        "_late_heads",
        "_listing_venue_coverage",
        "_unconfirmed_empty",
        "_partial_daily",
        "_dividend_freshness",
        "_nightly_skipped",
        "_stray_sources",
        "_isolated_wick",
        "_spread_leg_pairs",
        "_log_verdicts",
        "_write_verdicts",
    ):
        monkeypatch.setattr(audit.BarReconciliationAudit, name, stub)

    async def report_spy(self, pool, window, params, checks, grid):
        captured["checks"] = sorted(checks)

    monkeypatch.setattr(audit.BarReconciliationAudit, "_report", report_spy)

    async def stub_grid(*a, **kw):
        # execute reads .completeness and .masked off the grid outcome
        return SimpleNamespace(completeness=None, masked=None)

    async def stub_intraday(*a, **kw):
        return SimpleNamespace(passing_by_check={}, failing_by_check={})

    monkeypatch.setattr(audit.BarReconciliationAudit, "_grid_checks", stub_grid)
    monkeypatch.setattr(audit.BarReconciliationAudit, "_intraday_report", stub_intraday)

    class _W:
        last_session = _I_DAYS[-1] if "_I_DAYS" in dir() else date(2024, 1, 4)
        training_window_end = datetime(2024, 1, 4, tzinfo=UTC)

        @staticmethod
        def build(now, params):
            return _W()

    monkeypatch.setattr(audit, "_Window", _W)

    import asyncio

    class _Conn:
        async def fetch(self, sql, *args):
            # _UNIVERSE_SQL embeds the dimension clause: compute_1d adds the eligibility
            # column, backfill is every active name
            if "compute_eligible_1d" in sql:
                return [{"symbol": "PROMOTED"}]
            if "is_active = true" in sql:
                return [{"symbol": "PROMOTED"}, {"symbol": "CANDIDATE"}]
            return []

        async def fetchval(self, sql, *args):
            return None

    class _ConnCtx:
        async def __aenter__(self):
            return _Conn()

        async def __aexit__(self, *exc):
            return False

    class _Pool:
        def acquire(self):
            return _ConnCtx()

    asyncio.run(
        audit.BarReconciliationAudit.execute(object.__new__(audit.BarReconciliationAudit), _Pool())
    )
    assert sorted(captured["names"]) == ["CANDIDATE", "PROMOTED"]  # the unpromoted name is judged
    # todo 678: the spread_leg pair check runs in this nightly audit, not in a script nothing calls
    assert "spread_leg_pairs" in captured["checks"]
    # the intraday half of todo 502 is already the live SQL: every name holding 5m rows
    assert "market_data_ohlcv" in audit._INTRADAY_NAMES_SQL and "'5m'" in audit._INTRADAY_NAMES_SQL


def _obs_row(day, close):
    return {
        "request_id": f"r-{day}",
        "vendor": "alpaca",
        "kind": "sip_rth",
        "bar_date": day,
        "open": close,
        "high": close + 1,
        "low": close - 1,
        "close": close,
        "volume": 1000,
        "served_at": datetime(2024, 1, 20, tzinfo=UTC),
        "legacy": False,
    }


def _stored_row(day, close, vendor="alpaca", kind="sip_rth"):
    return {
        "timestamp": datetime(day.year, day.month, day.day, tzinfo=UTC),
        "open": close,
        "high": close + 1,
        "low": close - 1,
        "close": close,
        "volume": 1000.0,
        "vendor": vendor,
        "kind": kind,
        "base": None,
    }


_REPORT_DAYS = [date(2024, 1, 2), date(2024, 1, 3), date(2024, 1, 4)]


def _good_name():
    from src.intelligence.bars.integrity_checks import StoredBar, month_digests

    stored = [_stored_row(d, 100.0 + i) for i, d in enumerate(_REPORT_DAYS)]
    digests = month_digests(
        [
            StoredBar(
                r["timestamp"],
                r["open"],
                r["high"],
                r["low"],
                r["close"],
                r["volume"],
                r["vendor"],
                r["kind"],
            )
            for r in stored
        ],
        [],
    )
    return {
        "observations": [_obs_row(d, 100.0 + i) for i, d in enumerate(_REPORT_DAYS)],
        "stored": stored,
        "digests": [
            {"range_start": s, "digest": g, "rule_version": RULE_VERSION}
            for s, g in digests.items()
        ],
    }


class _Window:
    last_session = date(2024, 1, 4)
    training_window_end = datetime(2024, 1, 4, tzinfo=UTC)


_NOW = datetime(2024, 1, 5, 6, tzinfo=UTC)


def _run(names, seam_samples=()):
    import asyncio

    conn = _FakeConn(names)
    params = audit._IntegrityParams.from_apr({})
    run = asyncio.run(
        audit.BarReconciliationAudit._verdict_report_1d(
            conn, params, _Window(), sorted(names), list(seam_samples), _NOW
        )
    )
    return conn, run


def test_each_name_gets_nine_verdict_rows_and_four_informational_rows():
    conn, run = _run({"AAA": _good_name(), "BBB": _good_name()})
    rows = [f for f in run.facts if f[1] == "AAA|1d"]
    assert len(rows) == 13
    assert {f[0] for f in run.facts} == {"bar_integrity"}
    assert [f[2] for f in rows][:9] == list(audit.CHECKS_1D)
    assert "freshness_1d" in audit.CHECKS_1D
    assert [f[2] for f in rows][9:] == [
        "refused_head_1d",
        "unserved_primary_1d",
        "proven_start_1d",  # design D4: where the name's rebuild and panel begin
        "held_1d",
    ]
    proven = next(f for f in rows if f[2] == "proven_start_1d")
    assert date.fromordinal(int(proven[3])) == _REPORT_DAYS[0]
    assert all(f[5] for f in run.facts)
    assert run.failing_by_check == {}


def test_a_failing_check_is_recorded_not_raised_and_other_names_still_judged():
    bad = _good_name()
    bad["stored"][0] = _stored_row(_REPORT_DAYS[0], 150.0)  # recompute differs and digest stale
    _, run = _run({"AAA": bad, "BBB": _good_name()}, seam_samples=["AAA|2024-01-03"])
    assert run.failing_by_check["canonical_recompute"] == 1
    assert run.failing_by_check["digest_fresh"] == 1
    assert run.failing_by_check["unexplained_seam"] == 1
    assert run.passing_by_check["canonical_recompute"] == 1


def test_lineage_missing_counts_visible_and_quarantined_untraced_go_to_the_fact():
    name = _good_name()
    name["lineage"] = [(_REPORT_DAYS[0], True), (_REPORT_DAYS[1], False)]
    _, run = _run({"AAA": name})
    verdict = {f[2]: f for f in run.facts}["lineage_missing"]
    assert verdict[3] == 1.0 and verdict[5] is False
    assert run.untraced_hidden.result.n_findings == 1
    assert run.untraced_hidden.result.samples == ("AAA=1",)


def test_write_verdicts_reads_back_and_raises_on_a_short_write():
    import asyncio

    conn, run = _run({"AAA": _good_name()})
    asyncio.run(audit.BarReconciliationAudit._write_verdicts(conn, run, _NOW))
    assert len(conn.facts) == len(run.facts)

    class _Short(_FakeConn):
        async def fetchval(self, sql, *args):
            return 0

    with pytest.raises(RuntimeError, match="wrote 0 of"):
        asyncio.run(audit.BarReconciliationAudit._write_verdicts(_Short({}), run, _NOW))


def test_findings_by_symbol_groups_seam_samples():
    assert audit.findings_by_symbol(["AAA|2024-01-03", "AAA|2024-01-04", "BBB|2024-01-03"]) == {
        "AAA": 2,
        "BBB": 1,
    }


def test_the_canonical_1d_pairs_are_allowed_and_any_ibkr_1d_row_is_stray():
    """Part F closed (todo 657): only Alpaca SIP and Massive's adjusted day bar are canonical 1d."""
    assert check_stray_sources({("1d", ("alpaca", "sip_rth")): 4}).n_findings == 0
    assert check_stray_sources({("1d", ("massive", "sip_flat_adj")): 4}).n_findings == 0
    assert check_stray_sources({("1d", ("ibkr", "fallback")): 4}).n_findings == 4
    assert check_stray_sources({("1d", ("mystery", "x")): 4}).n_findings == 4


def test_integrity_keys_are_loaded_by_the_audit():
    assert "threshold.bar_integrity.%" in audit._APR_PATTERNS
    params = audit._IntegrityParams.from_apr({"threshold.bar_integrity.report_max_age_hours": 12})
    assert params.report_max_age_hours == 12 and params.session_coverage_min == 0.999
    assert params.freshness_max_lag_sessions_1d == 2
    params = audit._IntegrityParams.from_apr(
        {"threshold.bar_integrity.freshness_max_lag_sessions_1d": "5"}
    )
    assert params.freshness_max_lag_sessions_1d == 5


def test_a_stale_name_fails_freshness_1d_and_is_counted():
    stale = _good_name()
    stale["stored"] = stale["stored"][:1]  # latest bar 2024-01-02; 01-03 and 01-04 behind
    stale["observations"] = stale["observations"][:1]
    stale["digests"] = []

    class _Late(_Window):
        last_session = date(2024, 1, 9)  # 01-03 .. 01-09: 5 sessions behind

    import asyncio

    conn = _FakeConn({"AAA": stale, "BBB": _good_name()})
    run = asyncio.run(
        audit.BarReconciliationAudit._verdict_report_1d(
            conn, audit._IntegrityParams.from_apr({}), _Late(), ["AAA", "BBB"], [], _NOW
        )
    )
    verdicts = {(f[1], f[2]): f for f in run.facts}
    assert verdicts[("AAA|1d", "freshness_1d")][3:6] == (5.0, 2.0, False)
    assert verdicts[("BBB|1d", "freshness_1d")][5] is False  # BBB ends 01-04 too
    assert run.failing_by_check["freshness_1d"] == 2
    assert run.stale_unlisted == ()  # no current members: nothing to record


def test_a_stale_member_without_a_listing_end_is_listed_with_its_last_bar():
    ended, listed, other = _good_name(), _good_name(), _good_name()
    for name in (ended, listed):
        name["stored"] = name["stored"][:1]  # latest bar 2024-01-02
        name["observations"] = name["observations"][:1]
        name["digests"] = []
    ended["member"] = listed["member"] = True  # `other` is stale too but not a member
    listed["listing_end"] = date(2024, 1, 9)  # recorded: stale by the bars, yet excluded by its row

    class _Late(_Window):
        last_session = date(2024, 1, 9)

    import asyncio

    run = asyncio.run(
        audit.BarReconciliationAudit._verdict_report_1d(
            _FakeConn({"AAA": ended, "BBB": listed, "CCC": other}),
            audit._IntegrityParams.from_apr({}),
            _Late(),
            ["AAA", "BBB", "CCC"],
            [],
            _NOW,
        )
    )
    assert [(r.symbol, r.sessions_behind, r.last_bar) for r in run.stale_unlisted] == [
        ("AAA", 5, date(2024, 1, 2))
    ]
    assert run.n_members == 2


def test_last_sessions_end_a_names_judgement():
    stale = _good_name()
    stale["stored"] = stale["stored"][:1]
    stale["observations"] = stale["observations"][:1]
    stale["digests"] = []

    class _Late(_Window):
        last_session = date(2024, 1, 9)

    import asyncio

    def judge(last_sessions):
        run = asyncio.run(
            audit.BarReconciliationAudit._verdict_report_1d(
                _FakeConn({"AAA": stale}),
                audit._IntegrityParams.from_apr({}),
                _Late(),
                ["AAA"],
                [],
                _NOW,
                last_sessions=last_sessions,
            )
        )
        return {f[2]: f[5] for f in run.facts if f[1] == "AAA|1d"}

    assert not judge(None)["freshness_1d"]
    assert judge({"AAA": date(2024, 1, 2)})["freshness_1d"]  # the span ends at the last bar


def test_alert_gauges_carry_freshness_1d_and_record_zero_when_it_clears(monkeypatch):
    gauges = _patched_gauges(monkeypatch)
    now = datetime(2026, 10, 8, 6, 0, tzinfo=UTC)
    audit.record_alert_gauges(
        failing_by_check=audit.merge_failing_by_check(
            audit.zero_for_judged({"freshness_1d": 1500, "session_coverage": 1262}),
            {"session_coverage": 240},
        ),
        previous_verdict_at=None,
        run_start=now,
        max_age_hours=30,
        refused_by_source={},
    )
    points = sorted(gauges["BAR_INTEGRITY_FAILING_NAMES"].points, key=lambda p: p[1]["check"])
    assert points == [(0, {"check": "freshness_1d"}), (240, {"check": "session_coverage"})]
    assert {key for _, attributes in points for key in attributes} == {"check"}


# ---------------------------------------------------------------------------
# Stale members with no listing end (todo 673, BKH 2026-11-24)
# ---------------------------------------------------------------------------


def test_stale_unlisted_members_selects_current_members_without_a_listing_end():
    failing = {
        "BKH": (6, date(2026, 11, 13)),  # member, ticker ended, no row: listed
        "NWE": (6, date(2026, 11, 13)),  # member with a listing end: not listed
        "GONE": (9, date(2026, 10, 1)),  # not a current member: not listed
        "LATE": (3, date(2026, 11, 20)),
    }
    stale = stale_unlisted_members(failing, {"BKH", "NWE", "LATE"}, {"NWE"})
    assert [r.symbol for r in stale] == ["BKH", "LATE"]  # most stale first
    assert stale[0].sessions_behind == 6 and stale[0].last_bar == date(2026, 11, 13)


def test_stale_unlisted_members_empty_records_zero_and_the_gauge_clears(monkeypatch):
    assert stale_unlisted_members({}, {"BKH"}, set()) == ()
    result = stale_unlisted_result(())
    assert result.n_findings == 0 and result.samples == ()
    gauges = _patched_gauges(monkeypatch)
    audit.record_alert_gauges(
        failing_by_check=audit.merge_failing_by_check(
            audit.zero_for_judged({"freshness_1d": 3}), {audit.STALE_UNLISTED_CHECK: 0}
        ),
        previous_verdict_at=None,
        run_start=datetime(2026, 11, 25, 6, 0, tzinfo=UTC),
        max_age_hours=30,
        refused_by_source={},
    )
    assert (0, {"check": "freshness_1d_unlisted"}) in gauges["BAR_INTEGRITY_FAILING_NAMES"].points


def test_stale_unlisted_result_carries_names_sessions_behind_and_caps_the_samples():
    stale = tuple(audit.StaleUnlisted(f"S{i:03d}", 100 - i, date(2026, 11, 13)) for i in range(60))
    result = stale_unlisted_result(stale)
    assert result.n_findings == 60
    assert result.samples[0] == "S000|100 sessions behind|last bar 2026-11-13"
    assert len(result.samples) == 51 and result.samples[-1] == "... and 10 more"


def test_grafana_rule_exists_for_the_unlisted_label():
    rules = read_source("production/grafana/provisioning/alerting/alert-rules.yml")
    assert 'bar_integrity_failing_names{check="freshness_1d_unlisted"}' in rules
    assert audit.STALE_UNLISTED_CHECK == "freshness_1d_unlisted"


# ---------------------------------------------------------------------------
# The intraday verdicts (plan 185-40 Task 2): fakes only, never the live DB (todo 494)
# ---------------------------------------------------------------------------

_I_DAYS = (date(2025, 6, 2), date(2025, 6, 3))
_I_END_DAY = _I_DAYS[-1]


def _intraday_series(days=_I_DAYS):
    """Five-minute rows over whole regular sessions, one price step per bar."""
    from src.intelligence.bars.sessions import nyse_sessions

    sessions = nyse_sessions(days[0], days[-1])
    slots = intraday.session_slots(
        sessions,
        5,
        datetime(days[0].year, days[0].month, days[0].day, tzinfo=UTC),
        datetime(days[-1].year, days[-1].month, days[-1].day, tzinfo=UTC) + timedelta(days=1),
    )
    rows = [
        {
            "timestamp": slot,
            "open": 100.0 + i,
            "high": 102.0 + i,
            "low": 99.0 + i,
            "close": 101.0 + i,
            "volume": 10.0,
            "base": None,
            "vendor": "ibkr",
        }
        for i, slot in enumerate(slots)
    ]
    return sessions, rows


class _IntradayConn:
    """Answers the intraday report's reads by SQL constant and records nothing it must not."""

    def __init__(
        self,
        names,
        *,
        previous=None,
        last_sweep=None,
        loads=(),
        stray=None,
        listing_end=None,
        tier_months=None,
    ):
        self.tier_months = tier_months  # symbol -> {(year, month)}; None: the months of its rows
        self.listing_end = listing_end or {}  # symbol -> last session date
        self.names = (
            names  # symbol -> {"rows", "stored_grid": {tf: {ts: BarValues}}, "digests": {tf: {}}}
        )
        self.previous = previous or {}
        self.last_sweep = last_sweep
        self.loads = list(loads)
        self.stray = stray or {}
        self.recompute_known = True  # a passing grid_recompute record exists for every name
        self.grid_reads: list = []  # the months argument of every stored-grid read
        self.facts: list[tuple] = []

    async def fetch(self, sql, *args):
        if sql == audit._INTRADAY_NAMES_SQL:
            return [{"symbol": s} for s in sorted(self.names)]
        if sql == audit._LISTING_END_SQL:
            return [{"symbol": s, "last_session": d} for s, d in self.listing_end.items()]
        if sql == audit._PREVIOUS_DIGEST_VERDICT_SQL:
            return [
                {"subject": s, "passed": p, "evaluated_at": at}
                for s, (p, at) in self.previous.items()
            ]
        if sql == audit._PREVIOUS_RECOMPUTE_SQL:
            return [
                {"subject": f"{symbol}|{tf}", "passed": True}
                for symbol in self.names
                for tf in ("15m", "1h")
                if self.recompute_known
            ]
        if sql == audit._CHANGING_LOADS_SQL:
            return self.loads
        if sql == audit._STRAY_VENDOR_SQL:
            return [{"symbol": s, "timeframe": tf, "n": n} for (s, tf), n in self.stray.items()]
        if sql == audit._TIER_5M_MONTHS_SQL:
            tiers = self.tier_months
            if tiers is None:
                tiers = {
                    s: {(r["timestamp"].year, r["timestamp"].month) for r in d["rows"]}
                    for s, d in self.names.items()
                }
            return [{"symbol": s, "year": y, "month": m} for s, ms in tiers.items() for y, m in ms]
        if sql == intraday._DAY_FILE_RANGES_SQL:
            name = args[2][0]
            data = self.names[name]
            days = sorted({r["timestamp"].date() for r in data.get("slots", data["rows"])})
            return [{"symbol": name, "first_bar": days[0], "last_bar": days[-1]}] if days else []
        symbol = args[0]
        data = self.names[symbol]
        if sql == intraday._SELECT_5M_SQL:
            return data["rows"]
        if sql == intraday._RAW_5M_SLOTS_SQL:
            return [{"timestamp": r["timestamp"]} for r in data.get("slots", data["rows"])]
        # by default every stored session is inside one load span; the traded days are those
        # whose stored rows are of the vendor the query asks for
        stored = sorted({r["timestamp"].date() for r in data.get("slots", data["rows"])})
        if sql == intraday._TRADED_DAYS_SQL:
            slots = data.get("slots", data["rows"])
            traded = {r["timestamp"].date() for r in slots if r["vendor"] == args[1]}
            return [{"day": d} for d in sorted(traded)]
        if sql == intraday._LOADED_RANGES_SQL:
            _symbol, _timeframe, sources, outcomes, destinations = args
            return [  # the SQL's own filter, driven by the arguments the loader passes
                {"requested_start": load["start"], "requested_end": load["end"]}
                for load in data.get("loads", ())
                if load["source"] in sources
                and load["outcome"] in outcomes
                and load["destination"] in destinations
            ]
        if sql == intraday._ANSWERED_5M_SQL:
            return data.get("answered_windows", ())
        if sql == intraday._STORED_GRID_SQL:
            _symbol, timeframes, months = args
            self.grid_reads.append(months)
            return [
                {"timeframe": tf, "timestamp": ts, **v._asdict()}
                for tf, by_ts in data["stored_grid"].items()
                if tf in timeframes
                for ts, v in by_ts.items()
            ]
        if sql == intraday._SELECT_CURRENT_GRID_DIGESTS_SQL:
            return [
                {"timeframe": tf, "range_start": start, "digest": digest}
                for tf, by_month in data["digests"].items()
                for start, digest in by_month.items()
            ]
        if sql == intraday._SELECT_SPLIT_ROWS_SQL:
            return data.get("splits", [])
        return []  # flags

    async def fetchval(self, sql, *args):
        if sql == audit._LATEST_SWEEP_SQL:
            return self.last_sweep
        if sql == intraday._LAST_1D_BAR_SQL:
            return self.names[args[0]].get("last_1d_bar")
        return len(self.facts)


class _IWindow:
    last_session = _I_END_DAY
    training_window_end = datetime(2025, 6, 3, tzinfo=UTC)

    @property
    def end(self):
        from src.intelligence.bars.sessions import nyse_sessions

        return nyse_sessions(_I_END_DAY, _I_END_DAY)[_I_END_DAY][1]


def _agreeing_name(rows=None):
    sessions, base_rows = _intraday_series()
    rows = rows if rows is not None else base_rows
    five = intraday.FiveMinute.from_rows(rows, [])
    scoped = intraday.scoped_grids(five, sessions, None)
    return {
        "rows": rows,
        "stored_grid": {
            tf: intraday.derived_grid_values(g) for tf, (g, _r) in scoped.grids.items()
        },
        "digests": intraday.scoped_digests(scoped),
    }


_I_NOW = datetime(2025, 6, 4, 6, tzinfo=UTC)
_I_PARAMS = audit._IntegrityParams.from_apr({})


def _intraday(conn, integ=None):
    import asyncio

    return asyncio.run(
        audit.BarReconciliationAudit._verdict_report_intraday(
            conn,
            integ or _I_PARAMS,
            _IWindow(),
            _I_NOW,
        )
    )


def _verdict(run, subject, check):
    return next(f for f in run.facts if f[1] == subject and f[2] == check)


def test_an_agreeing_name_passes_every_intraday_check_and_gets_the_whole_row_set():
    run = _intraday(_IntradayConn({"AAA": _agreeing_name()}))
    subjects = {(f[1], f[2]) for f in run.facts if f[1] != "intraday|sweep"}
    assert subjects == {
        ("AAA|5m", "slot_coverage"),
        ("AAA|5m", "digest_fresh"),
        ("AAA|15m", "digest_fresh"),
        ("AAA|1h", "digest_fresh"),
        ("AAA|15m", "grid_recompute"),
        ("AAA|1h", "grid_recompute"),
        ("AAA|15m", "stray_vendor_rows"),
        ("AAA|1h", "stray_vendor_rows"),
        ("AAA|5m", "split_horizon_fresh"),
    }
    assert {f[0] for f in run.facts} == {"bar_integrity"}
    assert all(f[5] for f in run.facts) and run.failing_by_check == {}
    recompute = _verdict(run, "AAA|15m", "grid_recompute")
    assert recompute[3] == 0.0 and recompute[4] == 0.0


def test_missing_unanswered_slots_fail_slot_coverage_with_the_worst_year_as_metric():
    _, rows = _intraday_series()
    kept = [r for r in rows if r["timestamp"].date() == _I_DAYS[0]]  # the second session is absent
    name = _agreeing_name(rows)
    name["slots"] = kept
    run = _intraday(_IntradayConn({"AAA": name}))
    verdict = _verdict(run, "AAA|5m", "slot_coverage")
    assert verdict[5] is False
    assert 0.4 < verdict[3] < 0.6
    assert verdict[4] == 0.995


def test_a_name_past_its_recorded_last_session_expects_no_later_slot():
    sessions, rows = _intraday_series()
    first_day = _I_DAYS[0]
    name = _agreeing_name(rows)
    name["slots"] = [r for r in rows if r["timestamp"].date() == first_day]  # later day is absent
    failing = _intraday(_IntradayConn({"AAA": name}))
    assert _verdict(failing, "AAA|5m", "slot_coverage")[5] is False
    listed = _intraday(_IntradayConn({"AAA": name}, listing_end={"AAA": first_day}))
    assert _verdict(listed, "AAA|5m", "slot_coverage")[5] is True


_TIER_MONTH_DAYS = tuple(sorted(nyse_sessions(date(2024, 12, 1), date(2025, 1, 31))))


def _slot_verdict(*args):
    return intraday.slot_coverage_verdicts(*args)[0]


def _slot_coverage(tier_months):
    """Dec 2024 holds every slot, Jan 2025 every other session (both whole months); the verdict reads the inputs alone."""
    days = _TIER_MONTH_DAYS
    _, rows = _intraday_series(days)
    stored = [r["timestamp"] for r in rows if r["timestamp"].year == 2024]
    jan_days = sorted({r["timestamp"].date() for r in rows if r["timestamp"].year == 2025})
    sparse_days = set(
        jan_days[::2]
    )  # every other January session holds all its bars, the rest none
    stored += [
        r["timestamp"]
        for r in rows
        if r["timestamp"].year == 2025 and r["timestamp"].date() in sparse_days
    ]
    inputs = intraday.IntradayInputs(
        symbol="AAA",
        five=intraday.FiveMinute.from_rows(rows, []),
        stored_slots=stored,
        answered=AnsweredWindows(),
        stored_grid={},
        current_digests={},
        scope=None,
        stray={},
        tier_months=tier_months,
    )
    end = nyse_sessions(days[-1], days[-1])[days[-1]][1]
    return _slot_verdict(inputs, intraday.SessionCalendar(days[-1]), end, 0.995)


def test_slot_coverage_judges_only_the_months_in_the_tier():
    dense = _slot_coverage(frozenset({(2024, 12)}))
    assert dense.passed is True and dense.metric == 1.0
    sparse = _slot_coverage(frozenset({(2025, 1)}))
    assert sparse.passed is False and 0.4 < sparse.metric < 0.6
    assert _slot_coverage(frozenset({(2024, 12), (2025, 1)})).passed is False
    # a tier month with no expected slots (after the end) is not judged
    assert _slot_coverage(frozenset({(2024, 12), (2031, 5)})).passed is True
    # a tier month before the first stored slot is expected and missing
    assert _slot_coverage(frozenset({(2024, 12), (2020, 1)})).passed is False


def test_a_tier_month_before_the_first_stored_slot_is_a_missing_month():
    before = _slot_coverage(frozenset({(2024, 11)}))  # first stored slot is in Dec 2024
    assert before.passed is False and before.metric == 0.0
    # a tier month before the Massive archive start expects nothing (no 5m feed can exist)
    assert _slot_coverage(frozenset({(2003, 1), (2024, 12)})).metric == 1.0
    assert _slot_coverage(frozenset({(2024, 12)})).passed is True


def test_slot_coverage_stops_at_the_listing_end_inside_a_tier_month():
    days = _TIER_MONTH_DAYS
    _, rows = _intraday_series(days)
    stored = [r["timestamp"] for r in rows if r["timestamp"].date() <= date(2025, 1, 2)]
    inputs = intraday.IntradayInputs(
        symbol="AAA",
        five=intraday.FiveMinute.from_rows(rows, []),
        stored_slots=stored,
        answered=AnsweredWindows(),
        stored_grid={},
        current_digests={},
        scope=None,
        stray={},
        tier_months=frozenset({(2024, 12), (2025, 1)}),
        listing_end=date(2025, 1, 2),
    )
    end = nyse_sessions(days[-1], days[-1])[days[-1]][1]
    calendar = intraday.SessionCalendar(days[-1])
    left = _slot_verdict(inputs, calendar, end, 0.995)
    assert left.passed is True and left.metric == 1.0  # Jan 3 is after the listing end
    alive = _slot_verdict(dataclasses.replace(inputs, listing_end=None), calendar, end, 0.995)
    assert alive.passed is False  # without the listing end the Jan 3 slots are missing


def test_a_name_with_no_tier_month_has_no_slot_coverage_obligation():
    verdict = _slot_coverage(frozenset())
    assert verdict.passed is True and verdict.metric == 1.0


def test_slot_coverage_without_tier_months_judges_every_month():
    assert _slot_coverage(None).passed is False


def test_the_tier_month_is_the_month_after_the_tier_as_of():
    sql = " ".join(audit._TIER_5M_MONTHS_SQL.split())
    assert "date_trunc('month', as_of) + interval '1 month'" in sql and "WHERE tier_5m" in sql


def test_the_audit_feeds_slot_coverage_the_name_tier_months_from_universe_membership():
    _, rows = _intraday_series()
    name = _agreeing_name(rows)
    name["slots"] = [r for r in rows if r["timestamp"].date() == _I_DAYS[0]]
    in_tier = _intraday(_IntradayConn({"AAA": name}, tier_months={"AAA": {(2025, 6)}}))
    assert _verdict(in_tier, "AAA|5m", "slot_coverage")[5] is False
    out_of_tier = _intraday(_IntradayConn({"AAA": name}, tier_months={"AAA": {(2025, 7)}}))
    assert _verdict(out_of_tier, "AAA|5m", "slot_coverage")[5] is True
    never = _intraday(_IntradayConn({"AAA": name}, tier_months={}))
    assert _verdict(never, "AAA|5m", "slot_coverage")[5] is True


def test_the_slot_coverage_only_report_writes_the_same_verdict_and_nothing_else():
    import asyncio

    _, rows = _intraday_series()
    thin = _agreeing_name(rows)
    thin["slots"] = [r for r in rows if r["timestamp"].date() == _I_DAYS[0]]
    conn = _IntradayConn({"AAA": thin, "BBB": _agreeing_name(rows)})
    only = asyncio.run(
        audit.BarReconciliationAudit._verdict_report_slot_coverage(conn, _I_PARAMS, _IWindow())
    )
    assert conn.grid_reads == []  # no grid, digest or split read
    full = _intraday(conn)
    expected = {f[1:] for f in full.facts if f[2] == "slot_coverage"}
    assert {f[1:] for f in only.facts} == expected and len(expected) == 2
    assert {f[2] for f in only.facts} == {"slot_coverage"}
    assert only.n_names == 2 and only.failing_by_check == {"slot_coverage": 1}


def test_slot_coverage_only_mode_skips_the_full_audit(monkeypatch):
    import asyncio

    calls = []

    async def fake(self, pool):
        calls.append(pool)

    monkeypatch.setattr(audit.BarReconciliationAudit, "_execute_slot_coverage_only", fake)
    asyncio.run(
        audit.BarReconciliationAudit("postgresql://x", slot_coverage_only=True).execute("P")
    )
    assert calls == ["P"]
    assert "--slot-coverage-only" in read_source("services", "bar_reconciliation_audit.py")


def test_zero_volume_provider_bars_count_as_answered_slots():
    _, rows = _intraday_series()
    name = _agreeing_name(rows)
    name["slots"] = list(rows)  # a zero-volume bar is stored but absent from the tradeable view
    name["rows"] = [r for i, r in enumerate(rows) if i % 10]  # tradeable view hides them
    run = _intraday(_IntradayConn({"AAA": name}))
    assert _verdict(run, "AAA|5m", "slot_coverage")[5] is True


def _load(start, end, *, source="alpaca", outcome="applied", destination="market_data_ohlcv"):
    return {
        "start": start,
        "end": end,
        "source": source,
        "outcome": outcome,
        "destination": destination,
    }


def _thin_name(loads):
    """A name whose stored bars miss the whole last session and which carries `loads` (a slot
    gap inside a session holding a bar is answered by the day-file answer, so a hole is a session).
    """
    _, rows = _intraday_series()
    name = _agreeing_name(rows)
    name["slots"] = [r for r in rows if r["timestamp"].date() != _I_DAYS[-1]]
    name["rows"] = name["slots"]
    name["loads"] = loads
    return name


def _coverage(name):
    run = _intraday(_IntradayConn({"AAA": name}))
    return _verdict(run, "AAA|5m", "slot_coverage")


def test_a_no_trade_slot_inside_an_applied_load_range_is_answered():
    first, last = _I_DAYS[0], _I_DAYS[-1]
    verdict = _coverage(_thin_name([_load(first - timedelta(days=3), last)]))
    assert verdict[5] is True and verdict[3] == 1.0


def test_a_refused_or_failed_load_answers_nothing():
    first, last = _I_DAYS[0], _I_DAYS[-1]
    for outcome in ("refused", "failed", "no_data", "gated"):
        verdict = _coverage(_thin_name([_load(first, last, outcome=outcome)]))
        assert verdict[5] is False and verdict[3] < 0.95, outcome


def test_a_slot_outside_every_load_range_and_answered_window_stays_missing():
    first, last = _I_DAYS[0], _I_DAYS[-1]
    verdict = _coverage(_thin_name([_load(first, first)]))
    assert verdict[5] is False and verdict[3] < 0.995


def test_the_ibkr_loads_and_the_extended_hours_archive_do_not_answer_slots():
    first, last = _I_DAYS[0], _I_DAYS[-1]
    for load in (_load(first, last, source="ibkr"), _load(first, last, destination="archive")):
        assert _coverage(_thin_name([load]))[5] is False


def test_an_alpaca_sip_request_window_answers_its_slots():
    """Todo 567: the nightly's 5Min answer (a stored row corroborates it, which the audit's SQL
    checks) covers its window; a halted name's answered-empty tail is no longer missing."""
    _, rows = _intraday_series()
    name = _thin_name([])
    name["answered_windows"] = [
        (rows[0]["timestamp"], rows[-1]["timestamp"] + FIVE, None, rows[-1]["timestamp"] + FIVE)
    ]
    assert _coverage(name)[5] is True and _coverage(name)[3] == 1.0


def test_an_alpaca_partial_slot_in_a_window_stays_missing():
    _, rows = _intraday_series()
    name = _thin_name([])
    name["answered_windows"] = [
        (
            rows[0]["timestamp"],
            rows[-1]["timestamp"] + FIVE,
            # rows[-10] is one of the slots _thin_name drops from storage: partial keeps it missing
            [{"t": rows[-10]["timestamp"].isoformat()}],
            rows[-1]["timestamp"] + FIVE,
        )
    ]
    verdict = _coverage(name)
    assert verdict[5] is False and 0.0 < verdict[3] < 1.0


def test_requested_end_is_inclusive_and_the_day_after_is_not():
    last = _I_DAYS[-1]
    name = _thin_name([_load(_I_DAYS[0] - timedelta(days=3), last - timedelta(days=1))])
    last_day_slots = {
        r["timestamp"] for r in _intraday_series()[1] if r["timestamp"].date() == last
    }
    assert last_day_slots and not last_day_slots & {r["timestamp"] for r in name["slots"]}
    inclusive = _coverage(name)
    name["loads"] = [_load(_I_DAYS[0] - timedelta(days=3), last)]
    full = _coverage(name)
    assert full[3] == 1.0 and inclusive[3] < 1.0
    name["loads"] = [_load(_I_DAYS[0] - timedelta(days=3), last - timedelta(days=1))]
    assert _coverage(name)[5] is False


def _first_bucket(name, tf="15m"):
    key = min(name["stored_grid"][tf])
    return key, name["stored_grid"][tf][key]


def test_a_differing_field_of_a_stored_bucket_fails_grid_recompute_and_is_named():
    name = _agreeing_name()
    key, values = _first_bucket(name)
    name["stored_grid"]["15m"][key] = values._replace(close=values.close + 0.01)
    run = _intraday(_IntradayConn({"AAA": name}))
    verdict = _verdict(run, "AAA|15m", "grid_recompute")
    assert verdict[5] is False and verdict[3] == 1.0
    assert run.recompute_failing == ["AAA|15m|findings=1"]
    assert _verdict(run, "AAA|1h", "grid_recompute")[5] is True


def test_a_missing_bucket_a_partial_write_fails_grid_recompute():
    name = _agreeing_name()
    key, _ = _first_bucket(name)
    del name["stored_grid"]["15m"][key]
    verdict = _verdict(_intraday(_IntradayConn({"AAA": name})), "AAA|15m", "grid_recompute")
    assert verdict[5] is False and verdict[3] == 1.0


def test_a_rogue_extra_bucket_fails_grid_recompute():
    name = _agreeing_name()
    key, values = _first_bucket(name, "1h")
    name["stored_grid"]["1h"][key + timedelta(minutes=1)] = values  # inside a checked month
    verdict = _verdict(_intraday(_IntradayConn({"AAA": name})), "AAA|1h", "grid_recompute")
    assert verdict[5] is False and verdict[3] == 1.0


def test_a_vendor_row_where_the_grid_belongs_fails_on_identity():
    name = _agreeing_name()
    key, values = _first_bucket(name)
    name["stored_grid"]["15m"][key] = values._replace(vendor="ibkr", kind="named")
    verdict = _verdict(_intraday(_IntradayConn({"AAA": name})), "AAA|15m", "grid_recompute")
    assert verdict[5] is False and verdict[3] == 1.0


def test_a_name_with_five_minute_bars_and_no_stored_grid_is_not_a_pass():
    name = _agreeing_name()
    name["stored_grid"] = {}
    run = _intraday(_IntradayConn({"AAA": name}))
    for tf in ("15m", "1h"):
        verdict = _verdict(run, f"AAA|{tf}", "grid_recompute")
        assert verdict[5] is False and verdict[3] > 0
    assert run.failing_by_check["grid_recompute"] == 2


def test_the_stored_grid_is_read_over_the_scoped_months_only():
    conn = _IntradayConn({"AAA": _agreeing_name()})
    _intraday(conn)
    assert conn.grid_reads == [None]  # a first run is a full sweep: every month
    recent = datetime(2025, 6, 1, 6, tzinfo=UTC)
    scoped = _IntradayConn({"AAA": _agreeing_name()}, previous=_previous(), last_sweep=recent)
    _intraday(scoped)  # nothing written since the previous report: an empty month scope
    assert scoped.grid_reads == [[]]
    # A name with no passing grid_recompute record of its own is judged over every month, so an
    # empty digest scope can never make the check pass on nothing.
    fresh = _IntradayConn({"AAA": _agreeing_name()}, previous=_previous(), last_sweep=recent)
    fresh.recompute_known = False
    _intraday(fresh)
    assert fresh.grid_reads == [None]


def test_stray_vendor_rows_fail_per_timeframe():
    run = _intraday(_IntradayConn({"AAA": _agreeing_name()}, stray={("AAA", "15m"): 7}))
    assert _verdict(run, "AAA|15m", "stray_vendor_rows")[3:6] == (7.0, 0.0, False)
    assert _verdict(run, "AAA|1h", "stray_vendor_rows")[5] is True


def test_a_stale_stored_digest_fails_only_its_timeframe():
    name = _agreeing_name()
    month = next(iter(name["digests"]["15m"]))
    name["digests"]["15m"][month] = "0" * 64
    run = _intraday(_IntradayConn({"AAA": name}))
    stale = _verdict(run, "AAA|15m", "digest_fresh")
    assert stale[5] is False and stale[3] == 1.0
    assert _verdict(run, "AAA|5m", "digest_fresh")[5] is True


def test_a_missing_stored_digest_fails_only_its_timeframe():
    """A month with bars and a recompute but no stored digest (the grid stage never wrote it)."""
    name = _agreeing_name()
    month = next(iter(name["digests"]["1h"]))
    del name["digests"]["1h"][month]
    run = _intraday(_IntradayConn({"AAA": name}))
    missing = _verdict(run, "AAA|1h", "digest_fresh")
    assert missing[5] is False and missing[3] == 1.0
    assert _verdict(run, "AAA|15m", "digest_fresh")[5] is True


def test_first_run_is_a_full_sweep_and_writes_the_sweep_fact_once():
    run = _intraday(_IntradayConn({"AAA": _agreeing_name(), "BBB": _agreeing_name()}))
    assert run.full_sweep is True
    sweep = [f for f in run.facts if f[2] == "digest_full_sweep"]
    assert len(sweep) == 1 and sweep[0][1] == "intraday|sweep" and sweep[0][3] == 2.0


def _previous(passed=True, at=datetime(2025, 6, 3, 6, tzinfo=UTC)):
    return {"AAA|5m": (passed, at)}


def test_digest_scope_skips_months_nothing_was_written_in_since_the_previous_report():
    name = _agreeing_name()
    month = next(iter(name["digests"]["5m"]))
    name["digests"]["5m"][month] = "0" * 64  # stale, but no load touched the month
    recent = datetime(2025, 6, 1, 6, tzinfo=UTC)
    run = _intraday(_IntradayConn({"AAA": name}, previous=_previous(), last_sweep=recent))
    assert run.full_sweep is False
    assert _verdict(run, "AAA|5m", "digest_fresh")[5] is True
    assert not [f for f in run.facts if f[2] == "digest_full_sweep"]


def test_a_load_written_since_the_previous_report_brings_its_months_into_scope():
    name = _agreeing_name()
    month = next(iter(name["digests"]["5m"]))
    name["digests"]["5m"][month] = "0" * 64
    load = {
        "symbol": "AAA",
        "loaded_at": datetime(2025, 6, 3, 12, tzinfo=UTC),
        "first_bar": date(2025, 6, 2),
        "last_bar": date(2025, 6, 3),
    }
    run = _intraday(
        _IntradayConn(
            {"AAA": name},
            previous=_previous(),
            last_sweep=datetime(2025, 6, 1, 6, tzinfo=UTC),
            loads=[load],
        )
    )
    assert _verdict(run, "AAA|5m", "digest_fresh")[5] is False


def test_a_sweep_older_than_the_cadence_rechecks_every_month():
    name = _agreeing_name()
    month = next(iter(name["digests"]["5m"]))
    name["digests"]["5m"][month] = "0" * 64
    run = _intraday(
        _IntradayConn(
            {"AAA": name}, previous=_previous(), last_sweep=datetime(2025, 5, 20, 6, tzinfo=UTC)
        )
    )
    assert run.full_sweep is True
    assert _verdict(run, "AAA|5m", "digest_fresh")[5] is False


def test_a_previous_failure_is_rechecked_even_when_nothing_was_written():
    name = _agreeing_name()
    month = next(iter(name["digests"]["5m"]))
    name["digests"]["5m"][month] = "0" * 64
    run = _intraday(
        _IntradayConn(
            {"AAA": name},
            previous=_previous(passed=False),
            last_sweep=datetime(2025, 6, 1, 6, tzinfo=UTC),
        )
    )
    assert _verdict(run, "AAA|5m", "digest_fresh")[5] is False


class _FakeCursor:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self.conn.executed.append(sql)
        self._last = sql

    def fetchall(self):
        self.conn.reads += 1
        return self.conn.committed if self.conn.reads == 1 else self.conn.rebuilt


class _FakeConnection:
    def __init__(self, committed, rebuilt):
        self.committed, self.rebuilt = committed, rebuilt
        self.reads = 0
        self.executed: list[str] = []
        self.events: list[str] = []

    def cursor(self):
        return _FakeCursor(self)

    def commit(self):
        self.events.append("commit")

    def rollback(self):
        self.events.append("rollback")

    def close(self):
        self.events.append("close")


_LEDGER = (
    "AAA",
    "5m",
    "ibkr",
    datetime(2020, 1, 1, tzinfo=UTC),
    datetime(2025, 1, 1, tzinfo=UTC),
    100,
    "ok",
)


def _drift(conn, rebuild=None):
    calls = []

    def default_rebuild(cur, symbols):
        calls.append(symbols)
        return 0

    result = audit.coverage_cache_drift(
        "dsn",
        ["AAA", "BBB"],
        lock_timeout_s=900,
        connect=lambda dsn: conn,
        rebuild=rebuild or default_rebuild,
    )
    return result, calls


def test_coverage_cache_rebuild_is_rolled_back_never_committed_under_the_ledger_lock():
    rebuilt = (*_LEDGER[:5], 101, "ok")  # the rebuild finds one more stored bar than the ledger
    conn = _FakeConnection([_LEDGER], [rebuilt])
    result, calls = _drift(conn)
    assert result == {"AAA": 1}
    assert calls == [["AAA", "BBB"]]
    assert "commit" not in conn.events and conn.events == ["rollback", "close"]
    assert any(sql.startswith("SET LOCAL ROLE") for sql in conn.executed)
    # the wait is bounded, then the exclusive lock, both before the first read (todo 728)
    assert "lock_timeout" in conn.executed[0]
    assert conn.executed[1] == _LEDGER_LOCK_EXCLUSIVE_SQL


def test_coverage_cache_equal_ledger_is_zero_drift_and_a_missing_row_is_drift():
    result, _ = _drift(_FakeConnection([_LEDGER], [_LEDGER]))
    assert result == {}
    missing = ("BBB", "15m", "ibkr", None, None, 0, None)
    result, _ = _drift(_FakeConnection([_LEDGER], [_LEDGER, missing]))
    assert result == {"BBB": 1}


def test_coverage_cache_keys_rows_by_provider_so_two_vendors_never_collide():
    """One (symbol, timeframe) now carries an ibkr and an alpaca row; keyed without the provider
    the later row would overwrite the earlier and mask or invent drift."""
    alpaca = ("AAA", "5m", "alpaca", _LEDGER[3], _LEDGER[4], 7, None)
    same = _drift(_FakeConnection([_LEDGER, alpaca], [alpaca, _LEDGER]))[0]
    assert same == {}
    off = (*alpaca[:5], 8, None)
    result, _ = _drift(_FakeConnection([_LEDGER, alpaca], [_LEDGER, off]))
    assert result == {"AAA": 1}


def test_coverage_cache_rolls_back_when_the_rebuild_raises():
    conn = _FakeConnection([_LEDGER], [_LEDGER])

    def boom(cur, symbols):
        raise RuntimeError("rebuild failed")

    with pytest.raises(RuntimeError, match="rebuild failed"):
        _drift(conn, rebuild=boom)
    assert conn.events == ["rollback", "close"]


def test_intraday_report_is_written_with_a_read_back_that_counts_the_1d_rows_too():
    import asyncio

    conn = _IntradayConn({"AAA": _agreeing_name()})
    run = _intraday(conn)

    class _Count(_IntradayConn):
        async def executemany(self, sql, facts):
            self.facts.extend(facts)

    counting = _Count({})
    asyncio.run(audit.BarReconciliationAudit._write_verdicts(counting, run, _I_NOW, already=0))
    assert len(counting.facts) == len(run.facts)

    class _Short(_Count):
        async def fetchval(self, sql, *args):
            return len(run.facts)  # the 1d rows are missing from the read-back

    with pytest.raises(RuntimeError, match="wrote"):
        asyncio.run(
            audit.BarReconciliationAudit._write_verdicts(_Short({}), run, _I_NOW, already=5)
        )


def test_intraday_keys_are_loaded_by_the_audit():
    assert "infra.bar_integrity.%" in audit._APR_PATTERNS
    params = audit._IntegrityParams.from_apr(
        {
            "threshold.bar_integrity.slot_coverage_min_intraday": 0.99,
            "infra.bar_integrity.intraday_full_sweep_days": 3,
        }
    )
    assert params.slot_coverage_min_intraday == 0.99 and params.intraday_full_sweep_days == 3


# ---------------------------------------------------------------------------
# Alert gauges (plan 185-41; design section 8): failing names per check, the report age and its
# APR maximum, and refused or gated loads by source. No metric carries a job or symbol label
# (todo 498: the collector drops metrics with a job label).
# ---------------------------------------------------------------------------


class _Gauge:
    def __init__(self):
        self.points: list[tuple[float, dict]] = []

    def set(self, value, attributes=None):
        self.points.append((value, dict(attributes or {})))


def _patched_gauges(monkeypatch):
    gauges = {
        name: _Gauge()
        for name in (
            "BAR_INTEGRITY_FAILING_NAMES",
            "BAR_INTEGRITY_REPORT_AGE_SECONDS",
            "BAR_INTEGRITY_REPORT_MAX_AGE_SECONDS",
            "OHLCV_LOAD_REFUSED_24H",
        )
    }
    for name, gauge in gauges.items():
        monkeypatch.setattr(audit, name, gauge)
    return gauges


def test_failing_names_merge_sums_a_check_that_runs_on_both_reports():
    merged = audit.merge_failing_by_check(
        {"session_coverage": 240, "digest_fresh": 0},
        {"digest_fresh": 2, "slot_coverage": 240},
    )
    assert merged == {"session_coverage": 240, "digest_fresh": 2, "slot_coverage": 240}


def test_alert_gauges_record_each_check_the_age_the_max_and_every_load_source(monkeypatch):
    gauges = _patched_gauges(monkeypatch)
    now = datetime(2026, 10, 8, 6, 0, tzinfo=UTC)
    audit.record_alert_gauges(
        failing_by_check={"session_coverage": 240, "grid_parity": 0},
        previous_verdict_at=now - timedelta(hours=24),
        run_start=now,
        max_age_hours=30,
        refused_by_source={"ibkr": 2},
    )
    assert sorted(gauges["BAR_INTEGRITY_FAILING_NAMES"].points, key=lambda p: p[1]["check"]) == [
        (0, {"check": "grid_parity"}),
        (240, {"check": "session_coverage"}),
    ]
    assert gauges["BAR_INTEGRITY_REPORT_AGE_SECONDS"].points == [(86400.0, {})]
    assert gauges["BAR_INTEGRITY_REPORT_MAX_AGE_SECONDS"].points == [(108000.0, {})]
    # A source with no refusals records zero, so an alert clears when the refusals stop.
    assert sorted(gauges["OHLCV_LOAD_REFUSED_24H"].points, key=lambda p: p[1]["source"]) == [
        (0, {"source": "derived"}),
        (2, {"source": "ibkr"}),
    ]
    attribute_keys = {
        key for gauge in gauges.values() for _, attributes in gauge.points for key in attributes
    }
    assert attribute_keys == {"check", "source"}  # never job, symbol or subject


def test_the_first_ever_report_has_no_age_to_record(monkeypatch):
    gauges = _patched_gauges(monkeypatch)
    now = datetime(2026, 10, 8, 6, 0, tzinfo=UTC)
    audit.record_alert_gauges(
        failing_by_check={},
        previous_verdict_at=None,
        run_start=now,
        max_age_hours=30,
        refused_by_source={},
    )
    assert gauges["BAR_INTEGRITY_REPORT_AGE_SECONDS"].points == []
    assert gauges["BAR_INTEGRITY_REPORT_MAX_AGE_SECONDS"].points == [(108000.0, {})]


def test_the_load_source_labels_are_the_writers_that_still_load():
    # ohlcv_load.source still admits tradier (history); plan 185-48 deleted its loader, so
    # no tradier load can be refused and the gauge records only the live writers.
    assert set(audit.LOAD_SOURCES) == {"ibkr", "derived"}
    assert "outcome IN ('refused', 'gated')" in audit._REFUSED_LOADS_24H_SQL
    assert "bar_integrity" in audit._MONITOR_TYPE_VERDICT


# --- held names (plan 185-51, todo 515) ----------------------------------------------------


def _ctva_hold(symbol="AAA"):
    from services.bar_hold import Hold

    return Hold(
        hold_id="aaaaaaaa-0000-0000-0000-000000000001",
        symbol=symbol,
        timeframe="1d",
        reason="unclassified_rescale",
        factor=39 / 7,
        first_affected_date=date(2019, 5, 24),
        last_affected_date=date(2026, 9, 30),
        action_id=None,
        detail={},
        recorded_by="ops_split_detect",
        recorded_at=datetime(2026, 10, 8, tzinfo=UTC),
    )


def test_a_held_name_fails_held_1d_and_its_stale_freshness_names_the_cause():
    import asyncio

    stale = _good_name()
    stale["stored"] = stale["stored"][:1]
    stale["observations"] = stale["observations"][:1]
    stale["digests"] = []

    class _Late(_Window):
        last_session = date(2024, 1, 9)

    run = asyncio.run(
        audit.BarReconciliationAudit._verdict_report_1d(
            _FakeConn({"AAA": stale, "BBB": _good_name()}),
            audit._IntegrityParams.from_apr({}),
            _Late(),
            ["AAA", "BBB"],
            [],
            _NOW,
            holds={"AAA": (_ctva_hold(),)},
        )
    )
    verdicts = {(f[1], f[2]): f for f in run.facts}
    assert verdicts[("AAA|1d", "held_1d")][3] == 1.0 and verdicts[("AAA|1d", "held_1d")][5] is False
    assert verdicts[("BBB|1d", "held_1d")][3] == 0.0 and verdicts[("BBB|1d", "held_1d")][5] is True
    assert "held_1d" not in run.failing_by_check  # informational: never a gate check
    (sample,) = run.held_stale
    assert sample.startswith("AAA: freshness_1d 5 sessions behind; held: unclassified_rescale")


def test_the_held_names_check_reports_every_hold_with_its_cause():
    result = audit.check_held_names({"CTVA": (_ctva_hold("CTVA"),)})
    assert result.n_findings == 1
    assert result.samples == (
        "CTVA: unclassified_rescale factor 5.5714 over 2019-05-24..2026-09-30, held since 2026-10-08",
    )
    assert audit.check_held_names({}).n_findings == 0


def test_explained_dates_read_only_current_corporate_actions():
    assert "FROM corporate_action_current" in audit._EXPLAINED_DATES_SQL


def test_d7_has_no_tradier_refused_check():
    """Plan 185-48: the Tradier loader is deleted, so no Tradier load can be refused. The
    generic refusal gauge covers the ibkr and derived writers."""
    from tests.unit._source_grep_helpers import read_source

    source = read_source("services/bar_reconciliation_audit.py")
    assert "tradier_refused" not in source
    assert not hasattr(audit, "check_tradier_refused")
    assert not hasattr(audit, "_TRADIER_LATEST_LOAD_SQL")
    assert "_REFUSED_LOADS_24H_SQL" in source


# ---------------------------------------------------------------------------
# Plan 191-09: D7 reads ohlcv_raw and ohlcv_revision; ADJUSTED_LAST pairs by D-191-D.
# ---------------------------------------------------------------------------


def test_d7_reads_no_retired_store():
    import re

    source = read_source("services", "bar_reconciliation_audit.py")
    assert not re.search(
        r"(FROM|JOIN|INTO|COPY)\s+(ohlcv_observation|ohlcv_intraday_raw_archive)\b", source
    )
    assert not hasattr(audit, "_ARCHIVE_ROWS_SQL")  # the IBKR archive comparison is gone
    assert "q.route = 'SMART'" in audit._SMART_OBS_SQL
    assert "FROM ohlcv_venue_head" in audit._VENUE_FIRST_SQL
    assert not hasattr(audit, "_SMART_HEAD_SQL")


_DAY1, _DAY2, _DAY3 = date(2026, 10, 7), date(2026, 10, 8), date(2026, 10, 9)
_T_OLD = datetime(2026, 10, 10, 1, tzinfo=UTC)  # an earlier run's serve
_T_RUN = datetime(2026, 10, 10, 2, tzinfo=UTC)  # the adjusted run's serves
_T_END = datetime(2026, 10, 10, 2, 5, tzinfo=UTC)  # the adjusted run's last answer
_T_LATER = datetime(2026, 10, 11, 2, tzinfo=UTC)  # a later serve
_RUN = audit.AdjustedRun(
    run_end=_T_END,
    adjusted_from=datetime(2026, 10, 7, tzinfo=UTC),
    adjusted_to=datetime(2026, 10, 10, tzinfo=UTC),
    adjusted_answered=_T_RUN,
)
_T, _A = "smart_trades", "smart_adjusted"
_ADJ = {(_A, d): (9.0, _T_RUN) for d in (_DAY1, _DAY2, _DAY3)}


def test_value_as_of_reads_back_through_the_revision_log():
    # Held then, overwritten later: the displaced value is the one held.
    assert (
        bar_reconciliation_checks.value_as_of((20.0, _T_LATER), [(10.0, _T_LATER)], _T_END) == 10.0
    )
    # Two overwrites after the time: the earliest one displaced the value held.
    later2 = _T_LATER + timedelta(days=1)
    assert (
        bar_reconciliation_checks.value_as_of(
            (30.0, later2), [(20.0, later2), (10.0, _T_LATER)], _T_END
        )
        == 10.0
    )
    # An overwrite before the time does not matter; the current value was held.
    assert bar_reconciliation_checks.value_as_of((20.0, _T_OLD), [(10.0, _T_OLD)], _T_END) == 20.0
    # First served after the time: nothing was held.
    assert bar_reconciliation_checks.value_as_of((20.0, _T_LATER), [], _T_END) is None
    assert bar_reconciliation_checks.value_as_of(None, [], _T_END) is None


def test_d7_trades_restated_after_the_adjusted_run_never_pairs_by_ordering():
    # DAY2's TRADES value was restated after the run: the value held when the run ended pairs,
    # the restated one never does.
    current = {
        **_ADJ,
        (_T, _DAY1): (10.0, _T_OLD),
        (_T, _DAY2): (20.0, _T_LATER),
        (_T, _DAY3): (10.0, _T_OLD),
    }
    displaced = {(_T, _DAY2): [(10.0, _T_LATER)]}
    rows = audit.adjusted_pairs(_RUN, current, displaced, _DAY1)
    assert rows == [(_DAY1, 10.0, 9.0), (_DAY2, 10.0, 9.0), (_DAY3, 10.0, 9.0)]


def test_the_runs_own_trades_answer_pairs_even_when_restated_later():
    # The run itself changed DAY2's TRADES value (11.0, displacing 10.0 at the run's serve);
    # a later serve restated it again (20.0). The run's own answer pairs.
    current = {**_ADJ, (_T, _DAY2): (20.0, _T_LATER)}
    displaced = {(_T, _DAY2): [(10.0, _T_RUN), (11.0, _T_LATER)]}
    assert audit.adjusted_pairs(_RUN, current, displaced, _DAY1) == [(_DAY2, 11.0, 9.0)]


def test_d7_trades_unchanged_for_the_date_pairs_although_the_name_split_later():
    # The name split later (DAY3's TRADES restated after the run); DAY1 and DAY2 kept their
    # value, served before the run, so they pair; DAY3 pairs its value held at the run.
    current = {
        **_ADJ,
        (_T, _DAY1): (10.0, _T_OLD),
        (_T, _DAY2): (10.0, _T_OLD),
        (_T, _DAY3): (5.0, _T_LATER),
    }
    displaced = {(_T, _DAY3): [(10.0, _T_LATER)]}
    assert audit.adjusted_pairs(_RUN, current, displaced, _DAY1) == [
        (_DAY1, 10.0, 9.0),
        (_DAY2, 10.0, 9.0),
        (_DAY3, 10.0, 9.0),
    ]


def test_a_whole_history_ask_pairs_from_pair_from_to_the_day_before_its_answer():
    run = audit.AdjustedRun(_T_END, None, None, _T_RUN)
    current = {**_ADJ, **{(_T, d): (10.0, _T_OLD) for d in (_DAY1, _DAY2, _DAY3)}}
    assert [d for d, _, _ in audit.adjusted_pairs(run, current, {}, _DAY2)] == [_DAY2, _DAY3]


def test_pairs_start_at_pair_from_and_stop_before_the_answer_date():
    current = {**_ADJ, **{(_T, d): (10.0, _T_OLD) for d in (_DAY1, _DAY2, _DAY3)}}
    current[(_A, date(2026, 10, 10))] = (9.0, _T_RUN)  # forming: answered on its own date
    current[(_T, date(2026, 10, 10))] = (10.0, _T_RUN)
    assert audit.adjusted_pairs(_RUN, current, {}, _DAY2) == [
        (_DAY2, 10.0, 9.0),
        (_DAY3, 10.0, 9.0),
    ]


class _FakePool:
    def acquire(self):
        class _Ctx:
            async def __aenter__(self):
                return "conn"

            async def __aexit__(self, *exc):
                return False

        return _Ctx()


def _coverage_step(monkeypatch, drift):
    """Run the deferred coverage step over a run of two names; returns (run, write calls, seen)."""
    import asyncio

    run = _intraday(_IntradayConn({"AAA": _agreeing_name(), "BBB": _agreeing_name()}))
    seen, writes = {}, []

    def fake_drift(dsn, names, **kwargs):
        seen.update(names=names, **kwargs)
        return drift

    async def fake_write(conn, part, run_start, *, already=0):
        writes.append((list(part.facts), already))

    monkeypatch.setattr(audit, "coverage_cache_drift", fake_drift)
    monkeypatch.setattr(audit.BarReconciliationAudit, "_write_verdicts", staticmethod(fake_write))
    step = object.__new__(audit.BarReconciliationAudit)
    step._db_dsn = "dsn"
    out = asyncio.run(
        step._coverage_step(_FakePool(), _IWindow(), _I_NOW, run, already=7, lock_timeout_s=321)
    )
    return run, out, writes, seen


def test_the_deferred_report_has_no_coverage_cache_rows_and_no_skip():
    run = _intraday(_IntradayConn({"AAA": _agreeing_name()}))
    assert not [f for f in run.facts if f[2] == "coverage_cache"]
    assert run.names == ("AAA",)


def test_the_coverage_step_always_runs_and_writes_a_second_group(monkeypatch):
    run, out, writes, seen = _coverage_step(monkeypatch, {"BBB": 2})
    assert seen["names"] == ["AAA", "BBB"]
    assert seen["lock_timeout_s"] == 321  # the APR bound reaches the lock (todo 728)
    assert len(writes) == 1 and writes[0][1] == 7 + len(run.facts)
    assert {f[1]: f[5] for f in writes[0][0]} == {"AAA|5m": True, "BBB|5m": False}
    assert out.failing_by_check["coverage_cache"] == 1
    assert out.passing_by_check["coverage_cache"] == 1
    assert len(out.facts) == len(run.facts) + 2


def test_a_name_with_no_proven_start_writes_a_failing_fact_not_a_stale_one():
    bad = _good_name()
    bad["stored"] = bad["stored"][:-1]  # the latest session is unanswered
    _, run = _run({"AAA": bad, "BBB": _good_name()})
    fact = next(f for f in run.facts if f[1] == "AAA|1d" and f[2] == "proven_start_1d")
    assert fact[5] is False


def test_isolated_wick_counts_served_bars_per_name_and_timeframe():
    result = audit.check_isolated_wick([("SPY", "1d"), ("SPY", "5m"), ("SPY", "5m"), ("GS", "1d")])
    assert result == audit.CheckResult(4, ("GS|1d=1", "SPY|1d=1", "SPY|5m=2"))
    assert audit.check_isolated_wick([]) == audit.CheckResult(0, ())


def test_isolated_wick_loader_judges_candidates_with_the_scrub_rule(monkeypatch):
    """The SQL rows are only a prefilter: the scrub rule decides, with the boundary bar judged
    on its one neighbour and a wide neighbourhood held out."""
    import asyncio

    from tests.unit.bars._builders import seeded_apr

    async def apr(conn, patterns):
        return seeded_apr()

    monkeypatch.setattr(audit, "load_apr_dict_async", apr)

    def row(symbol, c, p=None, n=None):
        out = {"symbol": symbol}
        for side, bar in (("c", c), ("p", p), ("n", n)):
            for f, v in zip(("open", "high", "low", "close"), bar or (None,) * 4, strict=True):
                out[f"{side}_{f}"] = v
        return out

    rows = {
        "1d": [
            row("SPY", (151.49, 1511.7, 151.18, 151.8), (151.0, 152.1, 150.74, 151.7)),
            row("WIDE", (10.0, 11.0, 3.0, 10.5), (20.0, 21.0, 9.0, 10.0), (10.5, 16.0, 8.0, 15.0)),
        ],
        "5m": [row("GS", (119.7, 120.97, 12.15, 119.77), None, (119.8, 120.6, 119.4, 120.2))],
    }

    class _Conn:
        async def fetch(self, sql, tf, min_ratio):
            assert min_ratio == 2.5
            return rows.get(tf, [])

    judged = asyncio.run(audit.BarReconciliationAudit._isolated_wick(_Conn()))
    assert judged.result == audit.CheckResult(2, ("GS|5m=1", "SPY|1d=1"))
    assert judged.n_judged == 3


# ---------------------------------------------------------------------------
# split_horizon_fresh (todo 600, admission design section 5: late splits)
# ---------------------------------------------------------------------------


def _massive_name(split_recorded_at):
    """A name whose 5m bars are rescaled Massive rows selected before a 2:1 split on the last
    session (2025-06-03) was recorded; `split_recorded_at` dates the split row."""
    _, rows = _intraday_series()
    massive = [
        {**r, "vendor": "massive", "kind": "sip_flat_adj", "raw_close": r["close"]} for r in rows
    ]
    name = _agreeing_name(massive)
    name["splits"] = [
        {
            "effective_date": _I_DAYS[-1],
            "factor": 2.0,
            "recorded_at": split_recorded_at,
            "inferred_by": "massive_reference",
            "rows_file": False,
            "routes": None,
        }
    ]
    return name


def test_a_split_recorded_after_the_selection_fails_split_horizon_fresh():
    # canonical holds raw / 1.0; the split known at the run start makes it raw / 2.0
    run = _intraday(_IntradayConn({"AAA": _massive_name(datetime(2025, 6, 3, 22, tzinfo=UTC))}))
    verdict = _verdict(run, "AAA|5m", "split_horizon_fresh")
    assert verdict[5] is False
    assert verdict[3] == float(len(_intraday_series()[1]))  # every bar is on or before the split
    assert run.failing_by_check["split_horizon_fresh"] == 1


def test_a_split_recorded_after_the_run_start_is_not_yet_known_and_passes():
    run = _intraday(_IntradayConn({"AAA": _massive_name(_I_NOW + timedelta(hours=1))}))
    assert _verdict(run, "AAA|5m", "split_horizon_fresh")[5] is True


def _route_named_name(recorded_at, *, rescaled, routes=({"vendor": "alpaca", "kind": "sip_rth"},)):
    """A name whose 5m bars are Alpaca sip_rth, with a 2:1 operator row on the last session that names
    alpaca/sip_rth unadjusted (todo 625); `rescaled` says whether selection already divided them."""
    _, rows = _intraday_series()
    bars = [
        {
            **r,
            "vendor": "alpaca",
            "kind": "sip_rth",
            "raw_close": r["close"],
            "close": r["close"] / 2.0 if rescaled else r["close"],
        }
        for r in rows
    ]
    name = _agreeing_name(bars)
    name["splits"] = [
        {
            "effective_date": _I_DAYS[-1],
            "factor": 2.0,
            "recorded_at": recorded_at,
            "inferred_by": "calendar_audit",
            "rows_file": True,
            "routes": list(routes),
        }
    ]
    return name


def test_a_route_row_recorded_after_the_selection_fails_split_horizon_fresh():
    # CLBK before its reselect: the row is recorded, the Alpaca 5m bars still sit on the old scale
    name = _route_named_name(datetime(2025, 6, 3, 22, tzinfo=UTC), rescaled=False)
    verdict = _verdict(_intraday(_IntradayConn({"AAA": name})), "AAA|5m", "split_horizon_fresh")
    assert verdict[5] is False and verdict[3] == float(len(_intraday_series()[1]))


def test_a_route_row_passes_once_the_series_is_reselected():
    name = _route_named_name(datetime(2025, 6, 3, 22, tzinfo=UTC), rescaled=True)
    verdict = _verdict(_intraday(_IntradayConn({"AAA": name})), "AAA|5m", "split_horizon_fresh")
    assert verdict[5] is True and verdict[3] == 0.0


def test_a_route_row_not_yet_known_or_naming_another_series_is_not_judged():
    late = _route_named_name(_I_NOW + timedelta(hours=1), rescaled=False)
    other = _route_named_name(
        datetime(2025, 6, 3, 22, tzinfo=UTC),
        rescaled=False,
        routes=({"vendor": "ibkr", "kind": "smart_trades"},),
    )
    for name in (late, other):
        run = _intraday(_IntradayConn({"AAA": name}))
        assert _verdict(run, "AAA|5m", "split_horizon_fresh")[5] is True


def test_a_name_without_massive_bars_passes_split_horizon_fresh_with_zero_metric():
    run = _intraday(_IntradayConn({"AAA": _agreeing_name()}))
    verdict = _verdict(run, "AAA|5m", "split_horizon_fresh")
    assert verdict[5] is True and verdict[3] == 0.0


def test_a_massive_bar_left_under_its_raw_kind_fails_split_horizon_fresh():
    _, rows = _intraday_series()
    raw_kind = [{**r, "vendor": "massive", "kind": "sip_flat_agg"} for r in rows]
    run = _intraday(_IntradayConn({"AAA": _agreeing_name(raw_kind)}))
    verdict = _verdict(run, "AAA|5m", "split_horizon_fresh")
    assert verdict[5] is False and verdict[3] == float(len(rows))


def test_a_name_missing_only_the_undelivered_session_passes_session_coverage():
    """Todo 675: the corpus read finds the delivered session (the capture has not brought the
    last completed one) and session_coverage is judged up to it; freshness_1d still counts the
    name one session behind."""
    import asyncio

    name = _good_name()
    name["stored"] = name["stored"][:-1]
    conn = _FakeConn({"AAA": name})
    conn.delivered = _REPORT_DAYS[-2]
    params = audit._IntegrityParams.from_apr({})
    run = asyncio.run(
        audit.BarReconciliationAudit._verdict_report_1d(conn, params, _Window(), ["AAA"], [], _NOW)
    )
    rows = {f[2]: f for f in run.facts if f[1] == "AAA|1d"}
    assert rows["session_coverage"][5] is True and rows["freshness_1d"][3] == 1.0
    conn.delivered = None  # the capture is unreadable: the completed session decides, as before
    undelivered = asyncio.run(
        audit.BarReconciliationAudit._verdict_report_1d(conn, params, _Window(), ["AAA"], [], _NOW)
    )
    assert next(f for f in undelivered.facts if f[2] == "session_coverage")[5] is False


# -- the parallel intraday verdict loop (audit runtime plan 2026-12-11) -----------------------


def _scrambled(i):
    """Module-level so a worker process resolves it; later chunks finish first."""
    import time

    time.sleep(0.05 * (3 - i % 4))
    return i * i


def _explodes_on_three(i):
    if i == 3:
        raise RuntimeError("worker failed on chunk 3")
    return i


@pytest.fixture
def fork_workers(monkeypatch):
    """Fork the test workers: they inherit the patched fakes (production starts a forkserver)."""
    monkeypatch.setattr(audit, "_WORKER_START_METHOD", "fork")


async def _collect(fn, args, workers):
    return [r async for r in audit._ordered_chunk_results(fn, args, workers)]


def test_parallel_chunk_results_come_back_in_chunk_order_for_any_worker_count(fork_workers):
    import asyncio

    args = [(i,) for i in range(12)]
    one = asyncio.run(_collect(_scrambled, args, 1))
    four = asyncio.run(_collect(_scrambled, args, 4))
    assert one == four == [i * i for i in range(12)]


def test_a_worker_exception_fails_the_run_loudly(fork_workers):
    import asyncio

    with pytest.raises(RuntimeError, match="chunk 3"):
        asyncio.run(_collect(_explodes_on_three, [(i,) for i in range(8)], 4))


class _WorkerConn(_IntradayConn):
    async def close(self):
        return None


def _many_names(n):
    names = {}
    for i in range(n):
        data = _agreeing_name()
        if i % 7 == 0:  # a failing name among the passing ones
            data["rows"] = [r for j, r in enumerate(data["rows"]) if j % 10]
        names[f"N{i:03d}"] = data
    return names


def test_four_workers_give_the_serial_loops_report(fork_workers, monkeypatch):
    import asyncio

    names = _many_names(60)  # three chunks of 25 names
    conn = _WorkerConn(names)

    async def connect(_dsn):
        return _WorkerConn(names)

    monkeypatch.setattr(audit, "_connect_read_only", connect)
    serial = asyncio.run(
        audit.BarReconciliationAudit._verdict_report_intraday(
            conn, _I_PARAMS, _IWindow(), _I_NOW, workers=1
        )
    )
    parallel = asyncio.run(
        audit.BarReconciliationAudit._verdict_report_intraday(
            conn, _I_PARAMS, _IWindow(), _I_NOW, workers=4, dsn="postgresql://unused"
        )
    )
    assert serial.facts and serial.failing_by_check
    for field in serial._fields:
        if field != "timings":  # wall-clock seconds
            assert getattr(parallel, field) == getattr(serial, field), field
    assert {"load", "fact_collect"} <= serial.timings.keys()
    assert {"load", "fact_collect"} <= parallel.timings.keys()
    assert "wall_total" in parallel.timings and "wall_total" not in serial.timings


def _tiered_names(n):
    """Names missing a whole session (i % 3 == 0) so the tier matters, with the tier months of every
    name except each fifth (no tier month: a pass at 1.0) and each seventh (a tier month that
    holds none of its rows: a pass)."""
    names = _many_names(n)
    tiers = {}
    for i, (symbol, data) in enumerate(names.items()):
        if i % 3 == 0:
            data["slots"] = [r for r in data["rows"] if r["timestamp"].date() == _I_DAYS[0]]
        if i % 5 == 0:
            continue
        months = {(r["timestamp"].year, r["timestamp"].month) for r in data["rows"]}
        tiers[symbol] = {(1999, 1)} if i % 7 == 0 else months
    return names, tiers


@pytest.mark.parametrize("slot_only", [False, True])
def test_workers_give_the_serial_report_with_and_without_tier_months(
    fork_workers, monkeypatch, slot_only
):
    import asyncio

    names, tiers = _tiered_names(60)

    async def connect(_dsn):
        return _WorkerConn(names, tier_months=tiers)

    monkeypatch.setattr(audit, "_connect_read_only", connect)
    conn = _WorkerConn(names, tier_months=tiers)

    def run(workers):
        kwargs = {"workers": workers, "dsn": "postgresql://unused" if workers > 1 else None}
        if slot_only:
            coro = audit.BarReconciliationAudit._verdict_report_slot_coverage(
                conn, _I_PARAMS, _IWindow(), **kwargs
            )
        else:
            coro = audit.BarReconciliationAudit._verdict_report_intraday(
                conn, _I_PARAMS, _IWindow(), _I_NOW, **kwargs
            )
        return asyncio.run(coro)

    serial, parallel = run(1), run(4)
    for field in serial._fields:
        if field != "timings":
            assert getattr(parallel, field) == getattr(serial, field), field
    slot = {f[1]: f[5] for f in serial.facts if f[2] == "slot_coverage"}
    assert len(slot) == 60
    assert slot["N000|5m"] is True  # no tier month: no obligation, though its slots are thin
    assert slot["N007|5m"] is True  # a tier month with no rows: nothing expected
    assert slot["N003|5m"] is False  # a missing session in its tier months
    assert slot["N001|5m"] is True


def test_parallel_workers_need_a_dsn():
    import asyncio

    with pytest.raises(ValueError, match="dsn"):
        asyncio.run(
            audit.BarReconciliationAudit._verdict_report_intraday(
                _IntradayConn({"AAA": _agreeing_name()}),
                _I_PARAMS,
                _IWindow(),
                _I_NOW,
                workers=4,
            )
        )


def test_intraday_workers_key_is_read_from_apr_with_its_default():
    assert audit._IntegrityParams.from_apr({}).intraday_workers == 4
    apr = {"infra.bar_integrity.intraday_workers": 2}
    assert audit._IntegrityParams.from_apr(apr).intraday_workers == 2


def test_the_workers_migration_seeds_the_key_in_one_transaction():
    import re

    raw = read_source("production", "migrations", "671_bar_integrity_intraday_workers_apr.sql")
    code = re.sub(r"--[^\n]*", "", raw)
    flat = re.sub(r"\s+", " ", code)
    assert code.strip().startswith("BEGIN;") and code.rstrip().endswith("COMMIT;")
    assert "('infra.bar_integrity.intraday_workers', 'int', '4'" in flat
    assert "('infra.bar_integrity.intraday_workers', '4', 1)" in flat
    assert "'migration_671'" in flat and "[initial_estimate]" in flat


def test_worker_connections_are_opened_read_only(monkeypatch):
    import asyncio

    seen = {}

    class _Conn:
        pass

    async def fake_connect(dsn, **kwargs):
        seen.update(kwargs)
        return _Conn()

    async def fake_codecs(_conn):
        return None

    monkeypatch.setattr(audit.asyncpg, "connect", fake_connect)
    monkeypatch.setattr(audit, "_setup_codecs", fake_codecs)
    asyncio.run(audit._connect_read_only("postgresql://unused"))
    assert seen["server_settings"] == {"default_transaction_read_only": "on"}


def test_a_write_on_a_worker_connection_fails():
    """Against the real server when reachable: the DDL is refused before anything is created."""
    import asyncio

    import asyncpg

    from src.config.settings import Settings

    async def attempt():
        # The unit conftest points database_url at a throwaway test database; the maintenance
        # database `postgres` is always there, and the refused statement creates nothing.
        dsn = Settings().database_url.rsplit("/", 1)[0] + "/postgres"
        conn = await audit._connect_read_only(dsn)
        try:
            await conn.execute("CREATE TABLE audit_worker_read_only_probe (i int)")
        finally:
            await conn.close()

    try:
        with pytest.raises(asyncpg.exceptions.ReadOnlySQLTransactionError):
            asyncio.run(attempt())
    except (OSError, asyncpg.exceptions.PostgresConnectionError) as error:
        pytest.skip(f"database unreachable: {error}")


def test_the_production_start_method_runs_and_pickles_the_real_task_objects():
    """No fork fixture: the forkserver start method with the real task, params and result types."""
    import asyncio
    import pickle

    task = audit._NameTask("AAA", frozenset({_I_NOW}), {"5m": 1}, None, frozenset({(2025, 6)}))
    params = audit._ChunkParams(_I_NOW.date(), _I_NOW, 0.995, 0.1, 5.0, _I_NOW)
    result = audit._ChunkResult([[]], {"load": 0.5})
    for obj in (task, params, result):
        assert pickle.loads(pickle.dumps(obj)) == obj
    assert audit._WORKER_START_METHOD == "forkserver"
    assert asyncio.run(_collect(_scrambled, [(i,) for i in range(4)], 2)) == [0, 1, 4, 9]


# --- todo 770 ruling 2: class B end from the 1d bar, day-file answer, partial-session tail ----------


def _policy_inputs(
    stored, *, last_1d_bar=None, listing_end=None, tier=frozenset({(2024, 12), (2025, 1)})
):
    """Every session holding a stored bar is a traded Massive one inside one load span."""
    days = _TIER_MONTH_DAYS
    _, rows = _intraday_series(days)
    kept = [r["timestamp"] for r in rows if stored(r["timestamp"])]
    stored_days = frozenset(t.date() for t in kept)
    inputs = intraday.IntradayInputs(
        symbol="AAA",
        day_file_vendor_days=stored_days,
        day_file_ranges=[("AAA", min(stored_days), max(stored_days))] if stored_days else [],
        five=intraday.FiveMinute.from_rows([], []),
        stored_slots=kept,
        answered=AnsweredWindows(),
        stored_grid={},
        current_digests={},
        scope=None,
        stray={},
        tier_months=tier,
        listing_end=listing_end,
        last_1d_bar=last_1d_bar,
    )
    end = nyse_sessions(days[-1], days[-1])[days[-1]][1]
    return inputs, intraday.SessionCalendar(days[-1]), end


def test_an_ended_name_is_judged_to_its_last_1d_bar_not_to_the_audit_end():
    stop = date(2025, 1, 2)
    inputs, calendar, end = _policy_inputs(lambda t: t.date() <= stop, last_1d_bar=stop)
    assert _slot_verdict(inputs, calendar, end, 0.995).passed is True
    # no 1d evidence: the audit end is the end and the later January slots are missing
    unknown = dataclasses.replace(inputs, last_1d_bar=None)
    assert _slot_verdict(unknown, calendar, end, 0.995).passed is False


def test_a_5m_series_that_stops_before_the_1d_end_by_more_than_the_grace_fails_continuously():
    one_d_end = date(2025, 1, 31)
    tier = frozenset({(2024, 12), (2025, 1)})
    # the last five January sessions (27-31) are the grace: stopping on the 24th is on time
    on_time, calendar, end = _policy_inputs(
        lambda t: t.date() <= date(2025, 1, 24), last_1d_bar=one_d_end, tier=tier
    )
    assert _slot_verdict(on_time, calendar, end, 0.995).passed is True
    # one session earlier leaves one expected session missing: a share below 1, not a sentinel
    late, calendar, end = _policy_inputs(
        lambda t: t.date() <= date(2025, 1, 23), last_1d_bar=one_d_end, tier=tier
    )
    verdict = _slot_verdict(late, calendar, end, 0.995)
    assert verdict.passed is False and 0.9 < verdict.metric < 0.995
    # the flag follows the threshold: the same metric passes a lower floor
    assert _slot_verdict(late, calendar, end, 0.9).passed is True
    # a deeper stop lowers the metric further
    deep, calendar, end = _policy_inputs(
        lambda t: t.date() <= date(2025, 1, 10), last_1d_bar=one_d_end, tier=tier
    )
    assert _slot_verdict(deep, calendar, end, 0.995).metric < verdict.metric
    # a grace as long as the window exempts every session of the year
    loose = intraday.SlotCoveragePolicy(end_grace_sessions=400)
    assert _slot_verdict(deep, calendar, end, 0.995, loose).passed is True


def test_the_tail_is_gated_only_inside_the_tier_months():
    stop = date(2024, 12, 31)
    inputs, calendar, end = _policy_inputs(
        lambda t: t.date() <= stop, last_1d_bar=date(2025, 1, 31), tier=frozenset({(2024, 12)})
    )
    verdict = _slot_verdict(inputs, calendar, end, 0.995)
    assert verdict.passed is True and verdict.metric == 1.0  # January is outside scope B
    in_scope = dataclasses.replace(inputs, tier_months=frozenset({(2024, 12), (2025, 1)}))
    assert _slot_verdict(in_scope, calendar, end, 0.995).passed is False


def test_a_recorded_listing_end_replaces_the_1d_end_and_is_checked_the_same_way():
    stop = date(2025, 1, 2)
    inputs, calendar, end = _policy_inputs(
        lambda t: t.date() <= stop, listing_end=stop, last_1d_bar=date(2025, 1, 31)
    )
    assert _slot_verdict(inputs, calendar, end, 0.995).passed is True


def test_the_day_file_answers_a_thin_slot_when_its_session_holds_a_bar():
    inputs, calendar, end = _policy_inputs(lambda t: t.minute == 0 and t.hour % 2 == 0)
    verdicts = intraday.slot_coverage_verdicts(inputs, calendar, end, 0.995)
    assert verdicts[0].passed is True and verdicts[0].metric == 1.0


def test_a_1d_end_from_the_evidence_cutoff_on_is_judged_to_the_audit_end():
    stop = date(2025, 1, 24)
    inputs, calendar, end = _policy_inputs(lambda t: t.date() <= stop, last_1d_bar=stop)
    for cutoff, passes in ((date(2025, 1, 25), True), (stop, False)):
        policy = intraday.SlotCoveragePolicy(end_evidence_before=cutoff)
        slot = intraday.slot_coverage_verdicts(inputs, calendar, end, 0.995, policy)[0]
        assert slot.passed is passes, cutoff


def test_a_recorded_listing_end_gets_no_end_grace():
    # the 5m series stops five sessions (the grace) before the recorded last session
    inputs, calendar, end = _policy_inputs(
        lambda t: t.date() <= date(2025, 1, 24), listing_end=date(2025, 1, 31)
    )
    assert intraday.SlotCoveragePolicy().end_grace_sessions == 5
    verdict = _slot_verdict(inputs, calendar, end, 0.995)
    assert verdict.passed is False and 0.0 < verdict.metric < 0.995


def test_a_thin_session_after_the_applied_load_span_stays_missing():
    thin = date(2025, 1, 15)
    inputs, calendar, end = _policy_inputs(
        lambda t: t.date() != thin or (t.hour, t.minute) == (15, 0)
    )
    assert thin in inputs.day_file_vendor_days
    assert _slot_verdict(inputs, calendar, end, 0.995).passed is True  # the span covers it
    short = dataclasses.replace(
        inputs, day_file_ranges=[("AAA", min(inputs.day_file_vendor_days), date(2025, 1, 14))]
    )
    verdict = _slot_verdict(short, calendar, end, 0.995)
    assert verdict.passed is False and 0.9 < verdict.metric < 0.995


def test_a_thin_alpaca_session_is_not_answered_by_the_massive_day_file():
    _, rows = _intraday_series()
    massive = [{**r, "vendor": "massive", "kind": "sip_flat_adj"} for r in rows]
    first, second = _I_DAYS

    def one_bar_on_the_second_day(vendor):
        thin = next(r for r in massive if r["timestamp"].date() == second)
        name = _agreeing_name(massive)
        name["slots"] = [r for r in massive if r["timestamp"].date() == first]
        name["slots"].append({**thin, "vendor": vendor})
        run = _intraday(_IntradayConn({"AAA": name}))
        return _verdict(run, "AAA|5m", "slot_coverage")

    assert one_bar_on_the_second_day("massive")[5] is True  # the day file answers the session
    alpaca = one_bar_on_the_second_day("alpaca")
    assert alpaca[5] is False and 0.4 < alpaca[3] < 0.6


def test_a_thin_session_without_a_day_file_stays_missing():
    inputs, calendar, end = _policy_inputs(lambda t: t.minute == 0 and t.hour % 2 == 0)
    for without in (
        dataclasses.replace(inputs, day_file_vendor_days=frozenset()),  # another vendor's bars
        dataclasses.replace(inputs, day_file_ranges=[]),  # no Massive load row
    ):
        verdicts = intraday.slot_coverage_verdicts(without, calendar, end, 0.995)
        assert [v.check for v in verdicts] == ["slot_coverage"]
        assert verdicts[0].passed is False


def test_a_session_with_no_bar_stays_missing_despite_the_day_file():
    gap = date(2025, 1, 15)
    inputs, calendar, end = _policy_inputs(lambda t: t.date() != gap)
    verdict = _slot_verdict(inputs, calendar, end, 0.995)
    assert verdict.passed is False and 0.9 < verdict.metric < 0.995


def test_partial_session_tails_are_disclosed_never_gated():
    inputs, calendar, end = _policy_inputs(lambda t: t.minute == 0 and t.hour == 15)  # 1 bar a day
    verdicts = intraday.slot_coverage_verdicts(inputs, calendar, end, 0.995)
    assert [v.check for v in verdicts] == ["slot_coverage", "partial_session_tail"]
    assert verdicts[0].passed is True
    tail = verdicts[1]
    assert tail.passed is True and 0.0 < tail.metric < tail.threshold
    assert tail.threshold == intraday.SlotCoveragePolicy().partial_session_share
    # a share of zero discloses nothing
    quiet = intraday.slot_coverage_verdicts(
        inputs, calendar, end, 0.995, intraday.SlotCoveragePolicy(partial_session_share=0.0)
    )
    assert [v.check for v in quiet] == ["slot_coverage"]


def test_the_partial_session_row_flips_at_the_threshold_in_slot_share():
    one_bar = lambda t: t.minute == 0 and t.hour == 15  # noqa: E731
    inputs, calendar, end = _policy_inputs(one_bar)
    slots_in_session = 78  # a regular 6.5 hour session
    share = 1 / slots_in_session
    under = intraday.SlotCoveragePolicy(partial_session_share=share + 1e-6)
    over = intraday.SlotCoveragePolicy(partial_session_share=share - 1e-6)
    rows = intraday.slot_coverage_verdicts(inputs, calendar, end, 0.995, under)
    assert [v.check for v in rows] == ["slot_coverage", "partial_session_tail"]
    assert (
        rows[1].metric == pytest.approx(share) and rows[1].threshold == under.partial_session_share
    )
    assert rows[1].metric < rows[1].threshold
    quiet = intraday.slot_coverage_verdicts(inputs, calendar, end, 0.995, over)
    assert [v.check for v in quiet] == ["slot_coverage"]


def test_the_audit_carries_the_apr_policy_into_the_slot_coverage_judgement():
    apr = {
        "threshold.bar_integrity.intraday_end_grace_sessions": 9,
        "threshold.bar_integrity.partial_session_share": 0.5,
        "threshold.bar_integrity.intraday_end_evidence_before": "2027-01-04",
    }
    params = audit._IntegrityParams.from_apr(apr)
    assert audit._slot_policy(params) == intraday.SlotCoveragePolicy(9, 0.5, date(2027, 1, 4))
    assert audit._slot_policy(audit._IntegrityParams.from_apr({})) == intraday.SlotCoveragePolicy()


# -- split basis checks (todo 770 design sections 4 and D) ------------------------------------


def _split(symbol="SITM", eff=date(2026, 12, 4), rec=None, ex=None):
    from services.bar_reconciliation_checks import SplitRow

    return SplitRow(symbol, eff, rec or datetime(2026, 12, 9, 23, tzinfo=UTC), ex)


def _series(tf="5m", sel=datetime(2026, 12, 1, tzinfo=UTC), eff=date(2026, 12, 4), symbol="SITM"):
    from services.bar_reconciliation_checks import SeriesSelection

    return SeriesSelection(symbol, tf, eff, sel, datetime(2026, 12, 31, tzinfo=UTC))


def test_split_recorded_after_selection_sitm_sibling_rewritten_then_cleared():
    from services.bar_reconciliation_checks import check_split_recorded_after_selection as chk

    late = datetime(2026, 12, 10, tzinfo=UTC)  # after the 12-09 record
    # SITM: 1d was rewritten after the record, the intraday series were not.
    sitm = [_series(tf=tf) for tf in ("5m", "15m", "1h")] + [_series(tf="1d", sel=late)]
    result = chk([_split()], sitm)
    assert result.n_findings == 3 and all("1d rewritten" in x for x in result.samples)
    cleared = [_series(tf=tf, sel=late) for tf in ("5m", "15m", "1h", "1d")]
    assert chk([_split()], cleared).n_findings == 0


def test_split_recorded_after_selection_hon_like_all_stale_is_no_finding():
    from services.bar_reconciliation_checks import check_split_recorded_after_selection as chk

    # Stored bars already reflected the split; no timeframe was rewritten after the record.
    hon = [_series(tf=tf, symbol="HON") for tf in ("5m", "15m", "1h", "1d")]
    assert chk([_split("HON")], hon).n_findings == 0


def test_split_recorded_after_selection_not_judged_cases():
    from services.bar_reconciliation_checks import SeriesSelection
    from services.bar_reconciliation_checks import check_split_recorded_after_selection as chk

    assert chk([_split()], [_series(sel=None)]).n_findings == 0  # no month before the split
    dead = SeriesSelection(
        "SITM", "5m", date(2026, 12, 4), datetime(2026, 12, 1, tzinfo=UTC),
        datetime(2026, 11, 30, tzinfo=UTC),
    )  # fmt: skip
    assert (
        chk([_split()], [dead, _series(tf="1d", sel=datetime(2026, 12, 10, tzinfo=UTC))]).n_findings
        == 0
    )  # effective after the series' last month
    assert chk([_split()], []).n_findings == 0
    assert chk([_split("OTHER")], [_series()]).n_findings == 0


def test_split_basis_checks_never_gate_or_change_the_outcome():
    assert set(audit._SPLIT_BASIS_CHECKS) <= audit._INFORMATIONAL_CHECKS
    # The job outcome is not derived from the checks mapping: _report only logs and emits facts
    # (passed is n == 0 or informational), and no exit path reads it.
    import inspect

    src = inspect.getsource(audit.BarReconciliationAudit._report)
    assert "raise" not in src and "sys.exit" not in src


def test_split_effective_date_basis_needs_an_ex_date_and_flags_the_flip_date():
    from services.bar_reconciliation_checks import check_split_effective_date_basis as chk

    assert chk([_split(eff=date(2026, 12, 1))]).n_findings == 0  # no ex_date anywhere: inert
    wrong = _split(eff=date(2026, 12, 1), ex=date(2026, 12, 7))  # session before 12-07 is 12-04
    right = _split("OK", eff=date(2026, 12, 4), ex=date(2026, 12, 7))
    result = chk([wrong, right])
    assert result.n_findings == 1 and result.samples[0].startswith("SITM|")


@pytest.mark.asyncio
async def test_split_basis_checks_degrade_without_ex_date_column():
    class Conn:
        async def fetchval(self, sql):
            return None  # migration 687 not applied

        async def fetch(self, sql, *args):
            if "corporate_action_current" in sql:
                assert "ex_date," not in sql.replace("NULL::date AS ex_date", "")
                return [
                    {
                        "symbol": "SITM",
                        "effective_date": date(2026, 12, 4),
                        "recorded_at": datetime(2026, 12, 9, tzinfo=UTC),
                        "ex_date": None,
                    }
                ]
            base = {
                "symbol": "SITM",
                "effective_date": date(2026, 12, 4),
                "last_range_end": datetime(2026, 12, 31, tzinfo=UTC),
            }
            return [
                {**base, "timeframe": "5m", "selected_at": datetime(2026, 12, 1, tzinfo=UTC)},
                {**base, "timeframe": "1d", "selected_at": datetime(2026, 12, 10, tzinfo=UTC)},
            ]

    out = await audit.BarReconciliationAudit._split_basis_checks(Conn())
    assert out["split_recorded_after_selection"].result.n_findings == 1
    assert out["split_effective_date_basis"].result.n_findings == 0
    assert out["split_effective_date_basis"].n_judged == 0
