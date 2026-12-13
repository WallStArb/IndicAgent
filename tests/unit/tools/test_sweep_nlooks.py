"""tools/sweep_nlooks.py (todo 732): the declared n_looks per tf, from the record's own admission.

The fixture is a read of the live inputs on 2026-12-04 (stored feature_vectors columns, feature
concept rows, the APR the record reads). The kernel registry is the code's own, so a change to
the registry or to the recorder's `_inadmissible` moves these counts and fails here first.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))

import sweep_nlooks as tool  # noqa: E402

from services.ic_measure import horizons_for  # noqa: E402
from src.intelligence.features.contract.registry import default_registry  # noqa: E402

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "sweep_nlooks_inputs.json").read_text())

# Ledger 2026-12-03i (the 1d record's batch) and the intraday ledger draft (68, 2026-12-03).
# The 26 certified anchored columns (session_vp, session_levels, above_wk_vwap; todo 44 group 1) are
# admitted since: +26 at each intraday tf, +12 at 1d (the 14 session_vp columns are not applicable on
# a daily bar). Group 2 (todo 44) admits 11 more everywhere: ret_autocorr_1, ret_autocorr_5,
# abs_ret_autocorr_1, variance_ratio_fast and slow, streak_z, vwap_dev_sigma and its velocity, and
# the three products of those. Before group 1: 1d (203, 1624), 1h (205, 820), 15m (204, 1224),
# 5m (205, 1230).
# The nine builder pass-through columns of group A (892e25c72) and group 3's seven (the five daily-
# source bar statistics and their two products) add 16 more: this branch carries both.
# Pinned 2026-12-09 on the live tree after migration 656 added flight_quality_trailing: 1d (245, 1960), 1h (261, 1044), 15m (260, 1560), 5m (261, 1566), measured with tools/sweep_nlooks.py.
EXPECTED = {"1d": (245, 1960), "1h": (261, 1044), "15m": (260, 1560), "5m": (261, 1566)}

# Ledger 2026-12-04a: the 33 admitted 1d columns that recorded nothing, plus the 14 session_vp
# columns the certified anchored admission makes not applicable on a daily bar.
UNMEASURED_1D = {
    *("poc_dist_atr", "va_position", "va_width_atr", "distance_to_vah_atr", "distance_to_val_atr"),
    *("price_in_value_area", "in_lvn", "nearest_hvn_dist_atr", "nearest_hvn_above_dist_atr"),
    *("nearest_hvn_below_dist_atr", "nearest_lvn_above_dist_atr", "nearest_lvn_below_dist_atr"),
    *("poc_rolling_dist_atr", "poc_session_rolling_divergence_atr"),
    *("day_of_month_sin", "day_of_month_cos", "days_since_quarter_end", "dow_sin", "dow_cos"),
    *("earnings_season_flag", "month_sin", "month_cos", "month_position", "opex_flag"),
    *("quad_witching_flag", "quarter_cycle_sin", "quarter_cycle_cos", "quarter_position"),
    *("tdom_sin", "tdom_cos", "week_of_month_sin", "week_of_month_cos", "week_of_year_sin"),
    "week_of_year_cos",
    *("hour_of_day_sin", "hour_of_day_cos", "minute_of_hour_sin", "minute_of_hour_cos"),
    *("in_ny_session", "in_overlap", "power_hour", "opening_range", "session_time_pos"),
    "canary_constant",
    *("ret_div_1h_1d", "ret_div_5m_1h", "structure_integrity"),
}


def _derive(tf: str) -> tool.Derivation:
    return tool.derive(
        tf,
        horizons_for(FIXTURE["apr"], tf),
        FIXTURE["stored"],
        set(FIXTURE["concepts"]),
        default_registry(),
    )


@pytest.mark.parametrize("tf", sorted(EXPECTED))
def test_each_tf_declares_the_count_its_record_measures(tf):
    measurable, n_looks = EXPECTED[tf]
    derivation = _derive(tf)
    assert len(derivation.measurable) == measurable
    assert derivation.n_looks == n_looks


def test_the_1d_exclusions_beyond_admission_are_the_33_the_ledger_names_and_the_14_vp():
    derivation = _derive("1d")
    beyond = {
        name
        for name, reasons in derivation.excluded.items()
        if set(reasons) & {tool.NOT_APPLICABLE, tool.TIMESTAMP_ONLY}
    }
    assert beyond == UNMEASURED_1D


def test_admission_is_the_recorders_own():
    # the tool must not carry a second copy of the record's rule (the 2026-12-03 4 h lesson)
    from services import ic_sweep_recorder

    assert tool._inadmissible is ic_sweep_recorder._inadmissible
    assert tool._concept_names is ic_sweep_recorder._concept_names
    assert tool.DIRECTIONS is ic_sweep_recorder.DIRECTIONS


def test_a_column_without_a_concept_and_one_the_recorder_refuses_are_excluded_by_reason():
    stored = ["rsi_14", "no_concept_col", "hmm_churn"]
    derivation = tool.derive("1d", (1,), stored, {"rsi_14", "hmm_churn"}, default_registry())
    assert derivation.excluded["no_concept_col"] == (tool.NO_CONCEPT,)
    assert derivation.excluded["hmm_churn"] == (tool.INADMISSIBLE,)
    assert derivation.measurable == ("rsi_14",)
    assert derivation.n_looks == 2


def test_a_timestamp_only_column_is_found_through_its_kernel_closure():
    clock = tool.timestamp_only(["dow_sin", "canary_constant", "rsi_14"], default_registry())
    assert clock == {"dow_sin", "canary_constant"}


def test_an_empty_plan_is_refused_and_horizons_need_one_tf():
    import pytest

    from tools.sweep_nlooks import resolve_plan

    with pytest.raises(ValueError):
        resolve_plan(None, None, {})
    with pytest.raises(ValueError):
        resolve_plan(["1d", "1h"], [1], {})
    assert resolve_plan(["1d"], [1], {}) == [("1d", [1])]


# --exclude-recorded: the increment of a --features record (ledger 2026-12-09b)


def _path(tf: str, h: int, d: str) -> str:
    return f"research/sweeps/{tf}_h{h}_{d}_0123456789ab.json"


def _plan(measurable, horizons=(1, 5)):
    return tool.Derivation("1d", horizons, tuple(measurable), {})


def _rows(names, horizons=(1, 5), tf="1d"):
    return [(n, _path(tf, h, d)) for n in names for h in horizons for d in tool.DIRECTIONS]


def test_recorded_columns_add_no_looks_and_new_ones_add_every_cell():
    plan = _plan(["a", "b", "c"])
    recorded = tool.parse_recorded("1d", _rows(["a", "b"]))
    inc = tool.exclude_recorded(plan, recorded)
    assert inc.new_looks == 1 * 2 * 2  # one new column x 2 horizons x 2 signs
    assert inc.features == ("c",)
    assert inc.partial == ()
    assert inc.recorded_outside_plan == 0
    assert plan.n_looks == inc.new_looks + len(recorded)  # no look counted twice or dropped


def test_a_partly_recorded_column_counts_only_its_missing_cells_and_is_flagged():
    plan = _plan(["a"])
    recorded = tool.parse_recorded("1d", [("a", _path("1d", 1, "long"))])
    inc = tool.exclude_recorded(plan, recorded)
    assert inc.new_looks == 3
    assert inc.partial == ("a",)


def test_recorded_cells_outside_the_plan_stay_counted_not_subtracted():
    plan = _plan(["a"], horizons=(1,))
    recorded = tool.parse_recorded("1d", _rows(["a", "gone"], horizons=(1, 5)))
    inc = tool.exclude_recorded(plan, recorded)
    assert inc.new_looks == 0
    assert inc.features == ()
    assert inc.recorded_outside_plan == len(recorded) - plan.n_looks


def test_parse_recorded_keeps_only_its_tf_and_refuses_an_unknown_sweep_path():
    rows = _rows(["a"], horizons=(1,), tf="1d") + _rows(["a"], horizons=(1,), tf="1h")
    assert {c for c, _h, _d in tool.parse_recorded("1d", rows)} == {"a"}
    assert len(tool.parse_recorded("1d", rows)) == len(tool.DIRECTIONS)
    assert tool.parse_recorded("1d", [("a", "research/other/x.json")]) == set()
    with pytest.raises(ValueError):
        tool.parse_recorded("1d", [("a", "research/sweeps/1d_weird.json")])


def test_the_default_derivation_is_unchanged_by_the_increment_code():
    assert _derive("1d").n_looks == EXPECTED["1d"][1]


def test_the_spec_path_regex_matches_what_block_spec_writes():
    from datetime import UTC, datetime

    from services.ic_sweep_recorder import block_spec

    path, _blob, _hash = block_spec(
        tf="1d",
        horizon=21,
        direction="short",
        min_names=10,
        oos_start=datetime(2024, 1, 1, tzinfo=UTC),
        panels_key="p",
        features_key="f",
        feature_names=["a"],
    )
    assert tool.parse_recorded("1d", [("a", path)]) == {("a", 21, "short")}


class _Cursor:
    def __init__(self):
        self.sql, self.params = "", []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def cursor(self):
        return self

    def execute(self, sql, params):
        self.sql, self.params = sql, list(params)

    def fetchall(self):
        return []


def test_only_a_block_of_the_resume_commit_and_the_same_columns_stays_in_the_batch():
    conn = _Cursor()
    tool.read_recorded(conn, "1d")
    assert "code_commit" not in conn.sql and len(conn.params) == 1
    tool.read_recorded(conn, "1d", ("abc123", "run-1", ("b", "a")))
    assert "NOT (code_commit = %s AND spec_blob::jsonb -> 'feature_names' = %s::jsonb" in conn.sql
    assert conn.params[1:] == ["abc123", '["a", "b"]', "run-1"]
    assert conn.sql.count("%s") == len(conn.params)


class _Ledger:
    """The tool's own query, run on SQLite over a few ledger rows (casts and placeholders adapted)."""

    def __init__(self, rows):
        self.db = sqlite3.connect(":memory:")
        self.db.executescript(
            "CREATE TABLE concept_registry (concept_id, name);"
            "CREATE TABLE corpus_run (run_id, created_at);"
            "CREATE TABLE research_run_series (run_id);"
            "CREATE TABLE research_run (run_id, concept_id, spec_path, spec_blob, code_commit,"
            " started_at, kind, mode, status, snapshot_hash, decision_t, decision_p,"
            " gross_sharpe, span_start);"
        )
        self.db.execute("INSERT INTO concept_registry VALUES (1, 'a')")
        self.db.executemany(
            "INSERT INTO corpus_run VALUES (?, ?)",
            [("old", "2026-12-01"), ("new", "2026-12-10")],
        )
        for i, (commit, names, started) in enumerate(rows):
            self.db.execute(
                "INSERT INTO research_run (run_id, concept_id, spec_path, spec_blob, code_commit,"
                " started_at, kind, mode, status) VALUES (?, 1, ?, ?, ?, ?, 'evidence', 'real',"
                " 'completed')",
                (i, _path("1d", 1, "long"), json.dumps({"feature_names": names}), commit, started),
            )

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def cursor(self):
        return self

    def execute(self, sql, params):
        sql = sql.replace("= %s::jsonb", "= json(%s)").replace("::jsonb", "")
        sql = sql.replace("LIKE %s", "LIKE %s ESCAPE '\\'").replace("%s", "?")
        self.rows = self.db.execute(sql, params).fetchall()

    def fetchall(self):
        return self.rows


@pytest.mark.parametrize(
    ("row", "resume_run", "recorded"),
    [
        (("abc", ["a"], "2026-12-11"), "new", False),  # this record's own block: it resumes
        (("abc", ["a"], "2026-12-02"), "new", True),  # an earlier run's, same commit and list
        (("def", ["a"], "2026-12-11"), "new", True),  # another commit
        (("abc", ["a", "b"], "2026-12-11"), "new", True),  # another column list
        (("abc", ["a"], "2026-12-11"), "unknown", True),  # a run the database does not know
    ],
)
def test_only_this_runs_own_blocks_are_left_out_of_the_recorded_cells(row, resume_run, recorded):
    cells = tool.read_recorded(_Ledger([row]), "1d", ("abc", resume_run, ("a",)))
    assert cells == ({("a", 1, "long")} if recorded else set())


@pytest.mark.parametrize(
    ("extra", "keys"),
    [
        ([], {"tf", "n_looks", "horizons", "measurable", "excluded"}),
        (
            ["--exclude-recorded"],
            {
                "tf",
                "new_looks",
                "plan_n_looks",
                "horizons",
                "recorded_cells",
                "features",
                "partial",
            },
        ),
    ],
)
def test_main_without_a_column_list_plans_the_full_record(monkeypatch, capsys, extra, keys):
    monkeypatch.setattr("psycopg.connect", lambda *a, **k: _Cursor())
    inputs = (FIXTURE["stored"], set(FIXTURE["concepts"]), FIXTURE["apr"])
    monkeypatch.setattr(tool, "read_inputs", lambda conn, table: inputs)
    assert tool.main(["--tf", "1d", "--json", *extra]) == 0
    got = json.loads(capsys.readouterr().out)[0]
    assert set(got) == keys
    assert got.get("n_looks", got.get("plan_n_looks")) == EXPECTED["1d"][1]


@pytest.mark.parametrize("flag", ["--resume-commit", "--resume-run"])
def test_a_resume_names_both_its_commit_and_its_run(capsys, flag):
    assert tool.main(["--tf", "1d", "--exclude-recorded", flag, "x"]) == 2
    assert "go together" in capsys.readouterr().err


def test_main_plans_the_requested_columns_and_passes_them_to_the_resume_filter(monkeypatch, capsys):
    measurable = _derive("1d").measurable[:2]
    horizons = horizons_for(FIXTURE["apr"], "1d")
    seen = []

    def _recorded(conn, tf, resume=None):
        seen.append(resume)
        return {(measurable[0], horizons[0], tool.DIRECTIONS[0])}

    monkeypatch.setattr("psycopg.connect", lambda *a, **k: _Cursor())
    inputs = (FIXTURE["stored"], set(FIXTURE["concepts"]), FIXTURE["apr"])
    monkeypatch.setattr(tool, "read_inputs", lambda conn, table: inputs)
    monkeypatch.setattr(tool, "read_recorded", _recorded)
    argv = ["--tf", "1d", "--json", "--exclude-recorded", "--features", ",".join(measurable)]
    assert tool.main([*argv, "--resume-commit", "abc123", "--resume-run", "run-1"]) == 0
    got = json.loads(capsys.readouterr().out)[0]
    plan = 2 * len(horizons) * len(tool.DIRECTIONS)
    assert (got["plan_n_looks"], got["new_looks"]) == (plan, plan - 1)
    assert seen == [("abc123", "run-1", measurable)]


def test_json_on_stdout_is_the_report_alone_even_when_a_reader_logs(monkeypatch, capsys):
    """The launcher pipes --json into a parser; the imported readers log to stdout."""

    class _Conn(_Cursor):
        pass

    def _noisy_read(conn, table):
        print("2026-12-12 [info] config_service_loaded")
        return FIXTURE["stored"], set(FIXTURE["concepts"]), FIXTURE["apr"]

    monkeypatch.setattr("psycopg.connect", lambda *a, **k: _Conn())
    monkeypatch.setattr(tool, "read_inputs", _noisy_read)
    assert tool.main(["--tf", "1d", "--json", "--features", FIXTURE["stored"][0]]) == 0
    out = capsys.readouterr()
    assert json.loads(out.out)[0]["tf"] == "1d"
    assert "config_service_loaded" in out.err
