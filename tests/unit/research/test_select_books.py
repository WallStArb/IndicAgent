"""E18 selection command helpers (phase 187 plan 06)."""

import argparse
import datetime as dt

import numpy as np
import pytest

from scripts.research import select_books
from scripts.research.select_books import (
    battery_refusals,
    horizon_sessions,
    selection_refusals,
    split_missing_series,
    universe_matrix,
)

FAMILY = open("research/specs/family1_h26.yaml").read()
FAMILY10 = open("research/specs/family10_volume_shock_h5.yaml").read()
BOOK = open("research/specs/book_v1.yaml").read()


def test_universe_aligns_sessions_and_never_fills():
    rows = [
        {
            "sessions": np.array(["2020-01-02", "2020-01-03"], dtype="datetime64[D]"),
            "d_s": [1.0, 2.0],
        },
        {
            "sessions": np.array(["2020-01-03", "2020-01-06"], dtype="datetime64[D]"),
            "d_s": [3.0, 4.0],
        },
    ]
    calendar, matrix = universe_matrix(rows)
    assert [str(d) for d in calendar] == ["2020-01-02", "2020-01-03", "2020-01-06"]
    assert np.array_equal(
        matrix, np.array([[1.0, np.nan], [2.0, 3.0], [np.nan, 4.0]]), equal_nan=True
    )


def test_family_horizon_in_sessions():
    assert horizon_sessions(FAMILY, None) == 1  # 26 fifteen-minute rows = one session


def test_book_horizon_reads_its_first_family():
    seen = []

    def family_text(path):
        seen.append(path)
        return open(path).read()

    assert horizon_sessions(BOOK, family_text) >= 1
    assert seen and seen[0].startswith("research/specs/")


APR = {"alpha.selection.stepm.fwer": 0.05, "alpha.selection.stepm.block_mean_sessions": 20}
GOOD = {
    "battery": "src.intelligence.research.null_battery_stepm",
    "schema": "stepm_null_battery_v1",
    "complete": True,
    "failures": [],
    "stepm_sha256": "abc",
    "studentize": "draw",
    "fwer": 0.05,
    "block_mean": 20.0,
    "sessions": 4000,
}


def test_a_complete_passing_battery_on_this_code_attests():
    assert battery_refusals(GOOD, APR, "abc") == []


def test_battery_gates_refuse_every_weaker_record():
    assert battery_refusals(None, APR, "abc") == ["no StepM null-battery record (--battery)"]
    for change, word in (
        ({"complete": False}, "only some cells"),
        ({"failures": ["slot_effects"]}, "fails"),
        ({"stepm_sha256": "old"}, "different StepM code"),
        ({"studentize": "sample"}, "studentize"),
        ({"fwer": 0.1}, "fwer"),
        ({"block_mean": 10.0}, "block_mean"),
        ({"sessions": 1500}, "real panel length"),
    ):
        (reason,) = battery_refusals({**GOOD, **change}, APR, "abc")
        assert word in reason


def test_missing_series_and_other_vintages_are_not_a_result():
    assert selection_refusals([], [], []) == []
    reasons = selection_refusals([{"run_id": "r"}], ["2"], ["no battery"])
    assert len(reasons) == 3 and "1 charged runs have no series" in reasons[0]
    assert "other vintages" in reasons[1]


def _row(run_id, *, status="completed", sessions=("2024-01-02",), spec="h1", concept="m", **kw):
    row = {
        "run_id": run_id,
        "status": status,
        "mode": "real",
        "concept_id": concept,
        "spec_hash": spec,
        "sessions": sessions,
        "snapshot_hash": "s1",
        "decision_t": 1.0,
        "decision_p": 0.3,
        "gross_sharpe": 0.1,
        "span_start": "2014-12-29",
        "is_control": False,  # concept_registry.is_control; a control row sets it True
    }
    return row | kw


def _killed(run_id, **kw):
    nulls = dict.fromkeys(
        ("snapshot_hash", "decision_t", "decision_p", "gross_sharpe", "span_start")
    )
    return _row(run_id, status="failed", sessions=None, **(nulls | kw))


def test_a_killed_row_is_exempt_only_when_a_completed_real_row_of_its_spec_and_member_has_a_series():
    done, killed = _row("done"), _killed("killed")
    assert split_missing_series([killed, done]) == ([], [killed])
    assert split_missing_series([killed]) == ([killed], [])  # no twin yet: a gap
    for other in (_row("o", spec="h2"), _row("o", concept="n"), _row("o", mode="exploration")):
        assert split_missing_series([killed, other]) == ([killed], [])


def test_a_failed_row_that_recorded_any_outcome_or_is_not_failed_stays_a_gap():
    done = _row("done")
    gaps = [
        _killed("a", snapshot_hash="abc"),
        _killed("b", decision_t=2.1),  # computed a statistic, then died before its series
        _killed("c", mode="exploration"),
        _row("d", status="started", sessions=None, snapshot_hash=None),
    ]
    assert split_missing_series([*gaps, done]) == (gaps, [])


# --- the StepM read across the counted looks (todo 636), as a dry run on recorded synthetic inputs ---
# The vintage after the four family 10 runs: the completed rows each carry a series; the earlier
# killed rows (three daily residual, one family 9, four family 10) carry none and are exempt only
# while a completed real row of the same spec hash and concept has one. No database, no git: the
# loader and the spec-horizon reader are replaced, StepM and the gates are the shipped code.

import asyncio  # noqa: E402
import json  # noqa: E402

from scripts.research.stepm_null_battery import stepm_source_sha256  # noqa: E402

_SESSIONS = [str(d) for d in np.arange("2018-01-01", "2019-06-01", dtype="datetime64[D]")]
_LAST = dt.date.fromisoformat(_SESSIONS[-1])
_APR = {
    "alpha.selection.stepm.fwer": 0.05,
    "alpha.selection.stepm.block_mean_sessions": 20.0,
    "alpha.selection.stepm.reps": 300,
    "alpha.selection.stepm.seed": 187,
    "alpha.research.vintage_id": "vintage_1",
}


def _series_row(i, spec, *, concept=None, status="completed", planted=0.0):
    rng = np.random.default_rng(100 + i)
    d_s = rng.standard_normal(len(_SESSIONS)) * 0.01 + planted
    return _row(
        f"run{i:02d}",
        spec=spec,
        concept=concept or f"c{i:02d}",
        status=status,
        sessions=_SESSIONS,
        d_s=d_s.tolist(),
        concept_name=concept or f"c{i:02d}",
        kind="evidence",
        spec_path="research/specs/family.yaml",
        spec_blob="{}",
        code_commit="c" * 40,
    )


def _vintage(*, family10_spec_edited=False):
    """16 completed series, 4 of them family 10 (concept ids f10a to f10d); 8 killed rows."""
    rows = [_series_row(i, f"spec{i // 2}") for i in range(12)]
    rows[0]["d_s"] = (np.asarray(rows[0]["d_s"]) + 0.02).tolist()  # one strong series
    rows += [_series_row(12 + k, "f10spec", concept=f"f10{c}") for k, c in enumerate("abcd")]
    killed = [_killed(f"k{k}", spec=f"spec{k // 2}", concept=f"c{k:02d}") for k in range(3)]
    killed.append(_killed("k3", spec="spec5", concept="c11"))
    for c in "abcd":
        spec = "f10spec-edited" if family10_spec_edited else "f10spec"
        killed.append(_killed(f"k10{c}", spec=spec, concept=f"f10{c}"))
    for r in killed:
        r |= {
            "concept_name": r["concept_id"],
            "kind": "evidence",
            "spec_path": "research/specs/family.yaml",
            "spec_blob": "{}",
        }
        r["code_commit"] = "c" * 40
    return rows + killed


def _read(
    tmp_path,
    monkeypatch,
    rows,
    *,
    diagnostic=False,
    stepm_sha=None,
    record_extra=None,
    **declared,
):
    async def load(dsn, vintage):
        shaped = [{**r, "concept": r.get("concept_name", r["concept_id"])} for r in rows]
        return shaped, [], dict(_APR), "vintage_1"

    monkeypatch.setattr(select_books, "_load", load)
    # the fixture's panel is the attested length: its battery ran at the record's own length (the
    # real REAL_SESSIONS exceeds this 516-session calendar, which record_length_refusals refuses)
    monkeypatch.setattr(select_books, "REAL_SESSIONS", len(_SESSIONS))
    # every recorded spec is read as family 10's real spec text (horizon 5), with no git call
    monkeypatch.setattr(select_books, "_git", lambda root, *args: FAMILY10)
    record = {
        "battery": "src.intelligence.research.null_battery_stepm",
        "schema": "stepm_null_battery_v1",
        "complete": True,
        "sessions": len(_SESSIONS),
        "failures": [],
        "stepm_sha256": stepm_sha or stepm_source_sha256(),
        "studentize": "draw",
        "fwer": 0.05,
        "block_mean": 20.0,
        "horizons": [1, 5, 21, 63],
        **(record_extra or {}),
    }
    path = tmp_path / "battery.json"
    path.write_text(json.dumps(record))
    declared = {"declared_n_looks": len(rows), "last_sessions": {5: _LAST}} | declared
    return asyncio.run(
        select_books.build_report("dsn", None, str(path), diagnostic=diagnostic, **declared)
    )


def test_the_read_after_family10_is_a_result_with_16_series_and_8_exempt_rows(
    tmp_path, monkeypatch
):
    report = _read(tmp_path, monkeypatch, _vintage())
    assert report["result"] is True and report["refusals"] == []
    assert report["attempts"] == 16
    assert len(report["exempt_killed_rows"]) == 8 and report["missing_series"] == []
    assert report["max_horizon_sessions"] == 5 and report["reps"] == 300
    selected = {s["run_id"] for s in report["selection_set"]}
    assert selected == {"run00"}  # only the planted series survives the 16-series correction
    assert report["not_selected"] == 15
    assert report["candidates"] == 16
    assert report["controls"]["attempts"] == 0 and report["controls"]["concepts"] == []


# --- controls (lead ruling 2026-12-06) ------------------------------------------------------
# A registry-flagged control (concept_registry.is_control) never enters the selection set and is
# reported apart. It stays in the StepM universe: the controls were tried, and a deliberately
# leaking series makes the family-wise correction conservative for the real candidates.


def _control(run_id, index, *, expectation="positive_control", planted=0.05):
    """A flagged control with a large planted effect, as the leaking positive control is in the
    recorded 1d sweep: StepM selects it. `index` gives each control its own noise draw."""
    row = _series_row(index, "sweepcell", concept=run_id, planted=planted)
    return row | {"run_id": run_id, "is_control": True, "control_expectation": expectation}


def test_a_control_attempt_stays_in_the_universe_and_never_enters_the_selection_set(
    tmp_path, monkeypatch
):
    report = _read(tmp_path, monkeypatch, _vintage() + [_control("ctl_leak", 90)])
    assert report["result"] is True and report["refusals"] == []
    assert report["attempts"] == 17  # retained: the correction universe is everything tried
    assert report["candidates"] == 16
    assert "ctl_leak" not in {s["run_id"] for s in report["selection_set"]}
    listed = {c["run_id"]: c for c in report["controls"]["concepts"]}
    assert list(listed) == ["ctl_leak"] and listed["ctl_leak"]["adjusted_p"] < 0.05
    assert report["not_selected"] == 16 - len(report["selection_set"])


def test_controls_are_reported_apart_with_their_counts_by_expectation(tmp_path, monkeypatch):
    rows = _vintage() + [
        _control("ctl_leak", 90),
        _control("ctl_noise_a", 91, expectation="negative_control", planted=0.0),
        _control("ctl_noise_b", 92, expectation="negative_control", planted=0.0),
    ]
    report = _read(tmp_path, monkeypatch, rows)
    controls = report["controls"]
    assert controls["attempts"] == 3 and controls["retained_in_universe"] == 3
    assert controls["selected"] == 1
    assert controls["by_expectation"] == {
        "positive_control": {"attempts": 1, "selected": 1},
        "negative_control": {"attempts": 2, "selected": 0},
    }
    listed = {c["run_id"]: c for c in controls["concepts"]}
    assert set(listed) == {"ctl_leak", "ctl_noise_a", "ctl_noise_b"}
    assert listed["ctl_noise_a"]["control_expectation"] == "negative_control"
    assert {s["run_id"] for s in report["selection_set"]}.isdisjoint(listed)


def test_an_attempt_without_the_registry_flag_refuses_the_read(tmp_path, monkeypatch):
    """Without the flag no attempt can be known to be a candidate: the read fails closed rather
    than treat a missing flag as `not a control`."""
    rows = _vintage()
    del rows[3]["is_control"]
    report = _read(tmp_path, monkeypatch, rows)
    assert report["result"] is False
    assert report["refusals"] == ["1 charged attempts carry no is_control flag (concept_registry)"]
    assert "selection_set" not in report and "attempts" not in report


def test_editing_the_family10_specs_between_launch_and_relaunch_leaves_four_gaps(
    tmp_path, monkeypatch
):
    refused = _read(tmp_path, monkeypatch, _vintage(family10_spec_edited=True))
    assert refused["result"] is False
    assert any("4 charged runs have no series" in r for r in refused["refusals"])
    shown = _read(tmp_path, monkeypatch, _vintage(family10_spec_edited=True), diagnostic=True)
    assert shown["result"] is False and len(shown["missing_series"]) == 4
    assert "unattested_set" in shown and "selection_set" not in shown


def test_an_edit_to_stepm_since_the_attestation_refuses_the_read(tmp_path, monkeypatch):
    stale = _read(tmp_path, monkeypatch, _vintage(), stepm_sha="0" * 64)
    assert stale["result"] is False
    assert any("different StepM code" in r for r in stale["refusals"])


def test_a_plain_universe_with_a_horizon_the_record_did_not_simulate_is_refused(
    tmp_path, monkeypatch
):
    """Lead ruling 2026-11-28: a plain universe too (family 10 is h5 throughout)."""
    for horizons, shown in (([1, 21, 63], "[1, 21, 63]"), (None, "[]")):
        report = _read(tmp_path, monkeypatch, _vintage(), record_extra={"horizons": horizons})
        assert report["result"] is False
        assert report["refusals"] == [
            f"attempts at horizons [5] sessions, the attestation simulated {shown}"
        ]
        assert "selection_set" not in report and "attempts" not in report
    shown = _read(
        tmp_path, monkeypatch, _vintage(), diagnostic=True, record_extra={"horizons": [1]}
    )
    assert shown["result"] is False and "unattested_set" in shown
    assert shown["refusals"] == ["attempts at horizons [5] sessions, the attestation simulated [1]"]


def test_a_family10_member_that_never_completed_is_a_gap_not_an_exemption(tmp_path, monkeypatch):
    rows = [r for r in _vintage() if r["run_id"] != "run15"]  # volume_shock_d never completed
    report = _read(tmp_path, monkeypatch, rows, diagnostic=True)
    assert [m["run_id"] for m in report["missing_series"]] == ["k10d"]


def test_a_sweep_attempt_reads_its_horizon_from_its_json_spec_not_from_git(tmp_path):
    blob = '{"version":"ic-sweep-cell-v1","tf":"1d","horizon":5}'
    path = "research/sweeps/1d_h5_long_0123456789ab.json"
    row = {
        "spec_path": path,
        "spec_blob": blob,
        "code_commit": "c" * 40,
        "sessions": [],
        "d_s": [],
    }
    # keyed on the recorded path, never on the blob's shape: a git blob sha or a YAML spec path
    # that happens to look like JSON is not a sweep
    assert select_books._is_sweep_spec(path)
    assert not select_books._is_sweep_spec("research/specs/family10_a.yaml")
    assert not select_books._is_sweep_spec("research/sweeps_extra/x.yaml")
    assert select_books._sweep_horizon(blob) == 5
    # no git call is made for a sweep row: a root that is not a repository is never read
    horizons, _calendar, _matrix = select_books.attempt_universe(
        [
            {
                **row,
                "sessions": ["2020-01-02", "2020-01-03"],
                "d_s": [0.1, 0.2],
            }
        ],
        tmp_path,
    )
    assert horizons == [5]


def test_a_persistent_attempt_without_its_influence_or_lags_is_refused():
    from scripts.research import select_books as sb

    ok = {
        "run_id": "b",
        "statistic": sb.PERSISTENT_STATISTIC,
        "influence": [0.1, 0.2],
        "influence_overlap_lags": 4,
        "influence_persistence_lags": 9,
    }
    assert sb.persistent_refusal([{"run_id": "a", "statistic": "hac_timing_t_e17"}, ok]) == []
    for key in ("influence", "influence_overlap_lags", "influence_persistence_lags"):
        assert "lack their influence" in sb.persistent_refusal([{**ok, key: None}])[0]


def test_a_persistent_universe_needs_the_persistent_attestation():
    from scripts.research import select_books as sb

    apr = {"alpha.selection.stepm.fwer": "0.05", "alpha.selection.stepm.block_mean_sessions": "20"}
    good = {
        "battery": sb.ATTESTED_BATTERY,
        "schema": "stepm_null_battery_v1",
        "complete": True,
        "sessions": sb.REAL_SESSIONS,
        "failures": [],
        "stepm_sha256": "x",
        "studentize": "draw",
        "fwer": 0.05,
        "block_mean": 20.0,
    }
    assert sb.battery_refusals(good, apr, "x") == []
    refused = sb.battery_refusals(good, apr, "x", persistent=True)
    assert any("is not the attested" in r for r in refused)
    assert any("is not 'persistent'" in r for r in refused)
    persistent = {**good, "battery": sb.PERSISTENT_BATTERY, "studentize": "persistent"}
    assert sb.battery_refusals(persistent, apr, "x", persistent=True) == []
    assert any("is not the attested" in r for r in sb.battery_refusals(persistent, apr, "x"))


def test_a_persistent_attempt_enters_the_universe_as_its_influence_series():
    from scripts.research import select_books as sb

    rows = [
        {
            "statistic": "hac_timing_t_e17",
            "sessions": ["2020-01-02", "2020-01-03"],
            "d_s": [1.0, 2.0],
        },
        {
            "statistic": sb.PERSISTENT_STATISTIC,
            "sessions": ["2020-01-03"],
            "d_s": [9.0],
            "influence_sessions": ["2020-01-02", "2020-01-06"],
            "influence": [3.0, 4.0],
        },
    ]
    calendar, matrix = sb.universe_matrix(rows)
    assert [str(d) for d in calendar] == ["2020-01-02", "2020-01-03", "2020-01-06"]
    np.testing.assert_array_equal(matrix[:, 1], [3.0, np.nan, 4.0])
    np.testing.assert_array_equal(matrix[:, 0], [1.0, 2.0, np.nan])


def test_the_last_session_check_reads_the_series_stepm_tests():
    """A persistent attempt is tested on its influence series, not its D_s."""
    row = {
        "statistic": select_books.PERSISTENT_STATISTIC,
        "sessions": ["2020-01-03"],
        "d_s": [9.0],
        "influence_sessions": ["2020-01-02", "2020-01-06"],
        "influence": [3.0, 4.0],
    }
    check = select_books.last_session_refusals
    assert check([row], [5], {5: dt.date(2020, 1, 6)}) == []
    assert check([row], [5], {5: dt.date(2020, 1, 3)}) == [
        "1 of 1 series at horizon 5 do not end on the declared 2020-01-03: they end "
        "2020-01-06 to 2020-01-06"
    ]


def test_a_persistent_attestation_covers_only_the_universes_it_simulated():
    from scripts.research import select_books as sb

    record = {"persistent_attempts": 6, "overlap_lags": [4], "max_persistence_lag": 120}
    row = {
        "statistic": sb.PERSISTENT_STATISTIC,
        "influence_overlap_lags": 4,
        "influence_persistence_lags": 90,
    }
    assert sb.attested_range_refusals(record, [row] * 6) == []
    assert "7 persistent attempts" in sb.attested_range_refusals(record, [row] * 7)[0]
    assert sb.attested_range_refusals(record, [{**row, "influence_overlap_lags": 20}])
    assert sb.attested_range_refusals(record, [{**row, "influence_persistence_lags": 300}])
    assert sb.attested_range_refusals({}, [row])  # a record without ranges attests nothing


def test_a_persistent_universe_at_a_horizon_the_attestation_did_not_simulate_is_refused(
    tmp_path, monkeypatch
):
    rows = _vintage()
    rng = np.random.default_rng(7)
    rows[1] |= {  # one persistent attempt: its influence series and lags (migration 624)
        "statistic": select_books.PERSISTENT_STATISTIC,
        "influence_sessions": _SESSIONS,
        "influence": (rng.standard_normal(len(_SESSIONS)) * 0.01).tolist(),
        "influence_overlap_lags": 4,
        "influence_persistence_lags": 30,
    }
    persistent = {
        "battery": select_books.PERSISTENT_BATTERY,
        "studentize": "persistent",
        "stepm_sha256": stepm_source_sha256(persistent=True),
        "persistent_attempts": 6,
        "overlap_lags": [4],
        "max_persistence_lag": 120,
    }
    # every attempt reads as horizon 5 (the FAMILY10 spec); a record of h1 alone does not cover it
    narrow = _read(tmp_path, monkeypatch, rows, record_extra={**persistent, "horizons": [1]})
    assert narrow["result"] is False
    assert any("horizons [5] sessions" in r for r in narrow["refusals"])
    full = _read(
        tmp_path, monkeypatch, rows, record_extra={**persistent, "horizons": [1, 5, 21, 63]}
    )
    assert full["result"] is True and full["refusals"] == []


def test_a_persistent_attestation_covers_only_the_horizons_it_simulated():
    from scripts.research import select_books as sb

    record = {"horizons": [1, 5, 21, 63]}
    assert sb.attested_horizon_refusals(record, [1, 5, 5, 21, 63]) == []
    refused = sb.attested_horizon_refusals(record, [5, 10, 126])
    assert refused and "[10, 126]" in refused[0]
    assert sb.attested_horizon_refusals({}, [1])  # a record without horizons attests none


def test_a_failed_attempt_with_an_influence_series_is_persistent_even_without_the_statistic():
    from scripts.research import select_books as sb

    row = {
        "statistic": None,
        "influence": [1.0, 2.0],
        "overlap_lags": None,
        "persistence_lags": None,
    }
    assert sb.is_persistent(row)
    assert sb.persistent_refusal([{**row, "run_id": "x"}])


def test_a_record_shorter_than_the_battery_is_refused_and_equal_or_longer_is_not():
    """Ledger 2026-12-03f: a battery attests only a record at least as long as its panel."""
    record = {"sessions": 4000}
    assert select_books.record_length_refusals(record, 4000) == []
    assert select_books.record_length_refusals(record, 5600) == []  # the 1d sweep today
    assert select_books.record_length_refusals(record, 3999) == [
        "the record spans 3999 sessions, shorter than the battery's 4000: an attestation longer "
        "than its record is anti-conservative (ledger 2026-12-03f)"
    ]
    for bad in (None, "4000", 4000.0, True):  # refused by battery_refusals, nothing added here
        assert select_books.record_length_refusals({"sessions": bad}, 10) == []
    apr = {"alpha.selection.stepm.fwer": "0.05", "alpha.selection.stepm.block_mean_sessions": "20"}
    for bad in (None, "4000", 4000.0, True):
        refused = select_books.battery_refusals({"sessions": bad}, apr, "x")
        assert any("not the real panel length" in r for r in refused), bad


def test_the_read_refuses_a_battery_longer_than_its_calendar_and_reports_both_lengths(
    tmp_path, monkeypatch
):
    n = len(_SESSIONS)
    report = _read(tmp_path, monkeypatch, _vintage())
    assert report["result"] is True and report["sessions"][2] == n
    assert report["battery_sessions"] == n  # equal is accepted
    for attested, ok in ((n - 1, True), (n + 1, False)):
        monkeypatch.setattr(select_books, "REAL_SESSIONS", attested)
        out = asyncio.run(_rerun(tmp_path, monkeypatch, attested))
        assert out["result"] is ok
        if not ok:
            assert out["refusals"] == [
                f"the record spans {n} sessions, shorter than the battery's {attested}: an "
                "attestation longer than its record is anti-conservative (ledger 2026-12-03f)"
            ]
            assert "attempts" not in out and "selection_set" not in out


async def _rerun(tmp_path, monkeypatch, attested):
    """The read of `_read` with the battery (and REAL_SESSIONS, set by the caller) at `attested`."""
    path = tmp_path / "battery.json"
    record = json.loads(path.read_text()) | {"sessions": attested}
    path.write_text(json.dumps(record))
    return await select_books.build_report(
        "dsn",
        None,
        str(path),
        diagnostic=False,
        declared_n_looks=len(_vintage()),
        last_sessions={5: _LAST},
    )


def test_a_sweep_horizon_is_read_in_sessions_on_its_own_clock():
    """1d horizons are sessions; an intraday horizon counts bars inside one session, so it reads
    1 and is attested by the battery's h1 cell; an unknown or missing tf raises."""

    def cell(tf, horizon):
        return json.dumps({"version": "ic-sweep-cell-v1", "tf": tf, "horizon": horizon})

    assert select_books._sweep_horizon(cell("1d", 1)) == 1
    assert select_books._sweep_horizon(cell("1d", 20)) == 20
    assert select_books._sweep_horizon(cell("5m", 39)) == 1
    assert select_books._sweep_horizon(cell("15m", 5)) == 1
    assert select_books._sweep_horizon(cell("1h", 6)) == 1
    for bad in ("4h", "1m", None):
        with pytest.raises(ValueError, match="has no session clock"):
            select_books._sweep_horizon(cell(bad, 5))
    with pytest.raises(ValueError, match="has no session clock"):
        select_books._sweep_horizon('{"version":"ic-sweep-cell-v1","horizon":5}')


def test_a_mixed_1d_and_intraday_vintage_reads_each_horizon_on_its_own_clock(tmp_path, monkeypatch):
    """The vintage holds 1d and intraday sweep cells together: a 1d cell's horizon is sessions,
    an intraday cell's is bars inside one session (1), so max_horizon_sessions is the 1d maximum
    and the battery's h1 cell attests the intraday cells (lead ruling (a))."""
    # (the fixture APR block mean is 20, which must exceed the longest horizon, so 1d stops at h5)
    cells = [("1d", 1), ("1d", 5), ("5m", 39), ("5m", 6), ("15m", 10), ("1h", 2)]
    rows = [
        _series_row(i, f"sweep{i}")
        | {
            "spec_path": f"research/sweeps/{tf}_h{h}_long_{i:012d}.json",
            "spec_blob": json.dumps({"version": "ic-sweep-cell-v1", "tf": tf, "horizon": h}),
        }
        for i, (tf, h) in enumerate(cells)
    ]
    horizons, _calendar, _matrix = select_books.attempt_universe(rows, tmp_path)
    assert horizons == [1, 5, 1, 1, 1, 1]
    # the attested set {1, 5} covers both clocks: 5m h39 and 15m h10 are not read as 39 and 10
    last = {1: _LAST, 5: _LAST}
    report = _read(
        tmp_path, monkeypatch, rows, record_extra={"horizons": [1, 5]}, last_sessions=last
    )
    assert report["result"] is True and report["refusals"] == []
    assert report["attempts"] == 6 and report["max_horizon_sessions"] == 5
    # without the h1 cell, the 1d h1 cell and every intraday cell are unattested, named once as [1]
    refused = _read(tmp_path, monkeypatch, rows, record_extra={"horizons": [5]}, last_sessions=last)
    assert refused["result"] is False
    assert refused["refusals"] == [
        "attempts at horizons [1] sessions, the attestation simulated [5]"
    ]


# --- the universe the ledger declares (--declared-n-looks, --last-sessions) ------------------


def _assert_refused(report, *reasons):
    assert report["result"] is False and report["refusals"] == list(reasons)
    assert "selection_set" not in report and "attempts" not in report


def test_a_count_other_than_the_ledgers_refuses_the_read(tmp_path, monkeypatch):
    """The count is every charged row, the 8 exempt killed rows included (24, not 16 series)."""
    rows = _vintage()
    for declared in (23, 25, 16):
        _assert_refused(
            _read(tmp_path, monkeypatch, rows, declared_n_looks=declared),
            f"24 counted attempts, the ledger declares {declared}",
        )


def test_a_look_with_no_stored_series_is_counted_and_takes_its_share_of_the_error_rate(
    tmp_path, monkeypatch
):
    """A look the ledger charged outside the runner has no row: the declared total still has to
    match, and StepM selects at the level left after that look's equal share."""
    rows = _vintage()
    plain = _read(tmp_path, monkeypatch, rows)
    assert plain["fwer"] == 0.05 and plain["unstored_looks"] == 0
    report = _read(tmp_path, monkeypatch, rows, declared_n_looks=25, unstored_looks=1)
    assert report["result"] is True and report["unstored_looks"] == 1
    assert report["fwer"] == pytest.approx(0.05 * 24 / 25) and report["fwer"] < 0.05
    _assert_refused(
        _read(tmp_path, monkeypatch, rows, declared_n_looks=24, unstored_looks=1),
        "24 counted attempts and 1 unstored looks, the ledger declares 24",
    )
    # an adjusted p between the two levels is selected without the unstored looks, not with them
    p = {s["run_id"]: s["adjusted_p"] for s in plain["selection_set"]}["run00"]
    many = int(24 * 0.05 / p) + 1
    strict = _read(tmp_path, monkeypatch, rows, declared_n_looks=24 + many, unstored_looks=many)
    assert strict["result"] is True and strict["fwer"] < p and strict["selection_set"] == []


def test_a_negative_unstored_count_is_refused():
    with pytest.raises(SystemExit):
        select_books._parser().parse_args(["--unstored-looks", "-1"])


def test_a_counted_read_without_the_declared_values_is_no_result(tmp_path, monkeypatch):
    for missing, reason in (
        ("declared_n_looks", "no declared look count (--declared-n-looks, from the ledger)"),
        ("last_sessions", "no declared last sessions (--last-sessions, from the ledger)"),
    ):
        _assert_refused(_read(tmp_path, monkeypatch, _vintage(), **{missing: None}), reason)
        shown = _read(tmp_path, monkeypatch, _vintage(), diagnostic=True, **{missing: None})
        assert shown["result"] is False and shown["refusals"] == [reason]
        assert "unattested_set" in shown and "selection_set" not in shown


@pytest.mark.parametrize("shift", [-1, 1])
def test_one_series_ending_off_the_declared_session_refuses_the_read(tmp_path, monkeypatch, shift):
    rows = _vintage()
    end = _LAST + dt.timedelta(days=shift)
    sessions = _SESSIONS[:-1] + [str(end)]
    rows[3] = rows[3] | {"sessions": sessions}
    _assert_refused(
        _read(tmp_path, monkeypatch, rows),
        f"1 of 16 series at horizon 5 do not end on the declared {_LAST}: they end {end} to {end}",
    )


def test_every_horizon_present_is_named_and_every_named_horizon_is_present(tmp_path, monkeypatch):
    _assert_refused(
        _read(tmp_path, monkeypatch, _vintage(), last_sessions={1: _LAST}),
        "no attempt at horizon 1, which has a declared last session",
        "attempts at horizon 5 have no declared last session",
    )
    _assert_refused(
        _read(tmp_path, monkeypatch, _vintage(), last_sessions={5: _LAST, 63: _LAST}),
        "no attempt at horizon 63, which has a declared last session",
    )


def test_last_sessions_parses_the_ledgers_form_and_refuses_anything_else():
    assert select_books.parse_last_sessions("1=2025-12-19,63=2025-09-23") == {
        1: dt.date(2025, 12, 19),
        63: dt.date(2025, 9, 23),
    }
    for bad in (
        "",
        "1=2025-12-19,",
        "1:2025-12-19",
        "h1=2025-12-19",
        "0=2025-12-19",
        "1=20251219",
        "1=2025-13-01",
        "1=2025-12-19,1=2025-12-19",
    ):
        with pytest.raises(argparse.ArgumentTypeError):
            select_books.parse_last_sessions(bad)


def test_the_command_refuses_a_counted_read_without_both_arguments_before_any_database(
    monkeypatch,
):
    async def no_read(*args, **kwargs):
        raise AssertionError("the report was built")

    monkeypatch.setattr(select_books, "build_report", no_read)
    for argv in ([], ["--declared-n-looks", "24"], ["--last-sessions", "5=2019-05-31"]):
        args = select_books._parser().parse_args(["--dsn", "dsn", *argv])
        with pytest.raises(SystemExit, match="needs --declared-n-looks and --last-sessions"):
            asyncio.run(select_books.main(args))


def test_a_persistent_universe_is_read_with_overlap_kappa_only_against_its_own_record():
    from scripts.research import select_books as sb

    apr = {"alpha.selection.stepm.fwer": "0.05", "alpha.selection.stepm.block_mean_sessions": "20"}
    good = {
        "battery": sb.PERSISTENT_BATTERY,
        "schema": "stepm_null_battery_v1",
        "complete": True,
        "sessions": sb.REAL_SESSIONS,
        "failures": [],
        "stepm_sha256": "x",
        "studentize": "persistent_overlap_kappa",
        "fwer": 0.05,
        "block_mean": 20.0,
    }
    assert sb.battery_refusals(good, apr, "x", True, "draw_overlap_kappa") == []
    # each mode reads only the record run with its own studentization
    assert any("is not 'persistent'" in r for r in sb.battery_refusals(good, apr, "x", True))
    plain_mode = {**good, "studentize": "persistent"}
    assert sb.battery_refusals(plain_mode, apr, "x", True) == []
    assert sb.battery_refusals(plain_mode, apr, "x", True, "draw_overlap_kappa")
    # no battery attests the uncorrected overlap mode with a persistent attempt
    assert sb.battery_refusals(good, apr, "x", True, "draw_overlap") == [
        "no battery attests 'draw_overlap' with persistent attempts"
    ]


# One named attempt may end on its own declared session (the 442 book's series runs past the sweep
# series of its horizon), declared by spec_hash and checked as exactly as every other series.
_BOOK_HASH = "3e" * 32
_BOOK_END = _LAST + dt.timedelta(days=4)


def _with_book(*, spec=_BOOK_HASH, end=_BOOK_END, run=40):
    row = _series_row(run, spec)
    row |= {"sessions": _SESSIONS + [str(end)], "d_s": row["d_s"] + [0.0]}
    return _vintage() + [row]


def _ends_off(n, of, declared, found):
    return (
        f"{n} of {of} series at horizon 5 do not end on the declared {declared}: "
        f"they end {found} to {found}"
    )


def test_an_attempt_ending_past_its_horizon_is_refused_without_its_own_declaration(
    tmp_path, monkeypatch
):
    _assert_refused(_read(tmp_path, monkeypatch, _with_book()), _ends_off(1, 17, _LAST, _BOOK_END))


def test_the_named_attempt_is_read_on_its_own_declared_last_session(tmp_path, monkeypatch):
    report = _read(
        tmp_path, monkeypatch, _with_book(), last_session_attempt=(_BOOK_HASH, _BOOK_END)
    )
    assert report["result"] is True and report["attempts"] == 17
    assert report["last_session_attempt"] == {_BOOK_HASH: str(_BOOK_END)}


@pytest.mark.parametrize("shift", [-1, 1])
def test_the_named_attempt_ending_one_day_off_its_declaration_is_refused(
    tmp_path, monkeypatch, shift
):
    declared = _BOOK_END + dt.timedelta(days=shift)
    _assert_refused(
        _read(tmp_path, monkeypatch, _with_book(), last_session_attempt=(_BOOK_HASH, declared)),
        f"the named attempt ends {_BOOK_END}, its declared last session is {declared}",
    )


def test_a_declaration_naming_no_attempt_or_two_is_refused(tmp_path, monkeypatch):
    absent = "ab" * 32
    report = _read(tmp_path, monkeypatch, _with_book(), last_session_attempt=(absent, _BOOK_END))
    _assert_refused(
        report,
        f"0 attempts with a series carry spec_hash {absent}, the declaration names exactly one",
        _ends_off(1, 17, _LAST, _BOOK_END),
    )
    two = _with_book() + [_with_book(run=41)[-1]]
    _assert_refused(
        _read(tmp_path, monkeypatch, two, last_session_attempt=(_BOOK_HASH, _BOOK_END)),
        f"2 attempts with a series carry spec_hash {_BOOK_HASH}, the declaration names exactly one",
        _ends_off(2, 18, _LAST, _BOOK_END),
    )


def test_the_declaration_leaves_every_other_series_held_to_its_horizon(tmp_path, monkeypatch):
    rows = _with_book()
    end = _LAST + dt.timedelta(days=1)
    rows[3] = rows[3] | {"sessions": _SESSIONS[:-1] + [str(end)]}
    _assert_refused(
        _read(tmp_path, monkeypatch, rows, last_session_attempt=(_BOOK_HASH, _BOOK_END)),
        _ends_off(1, 16, _LAST, end),
    )


def test_the_named_attempt_is_checked_on_the_series_stepm_tests():
    """A persistent attempt is tested on its influence series, so its declared end is that one's."""
    row = _series_row(0, _BOOK_HASH) | {
        "statistic": "e17_persistent",
        "influence_sessions": _SESSIONS + [str(_BOOK_END)],
        "influence": [0.0] * (len(_SESSIONS) + 1),
    }
    other = _series_row(1, "spec1")
    named = select_books.last_session_refusals
    assert named([row, other], [5, 5], {5: _LAST}, (_BOOK_HASH, _BOOK_END)) == []
    assert named([row, other], [5, 5], {5: _LAST}, (_BOOK_HASH, _LAST)) == [
        f"the named attempt ends {_BOOK_END}, its declared last session is {_LAST}"
    ]


def test_the_named_declaration_parses_one_full_spec_hash_and_one_date_once(capsys):
    parse = select_books._parser().parse_args
    good = f"{_BOOK_HASH}=2025-12-23"
    assert parse(["--last-session-attempt", good]).last_session_attempt == (
        _BOOK_HASH,
        dt.date(2025, 12, 23),
    )
    assert parse([]).last_session_attempt is None
    for argv in (
        ["--last-session-attempt", "3e3e=2025-12-23"],
        ["--last-session-attempt", f"{_BOOK_HASH}=2025-13-01"],
        ["--last-session-attempt", _BOOK_HASH],
        ["--last-session-attempt", good, "--last-session-attempt", good],
    ):
        with pytest.raises(SystemExit):
            parse(argv)
