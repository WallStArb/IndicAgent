"""The runner seams of the keep gate and trade slots (todo 457 step 2, design 2026-12-22 tests 4,
5, 6, 8 and 11): the no-op for an ungated spec, the target and the memory of the auction hold,
the per-session weights file, and the refusals on every path that cannot score a gated spec.
"""

import asyncio
import copy
import dataclasses
import hashlib
import json
import types

import numpy as np
import pytest

from scripts.research.determinism import workloads as wl
from scripts.research.select_books import horizon_sessions, last_session_refusals
from src.intelligence.research import keep_gate, runner
from src.intelligence.research import panel as panel_mod
from src.intelligence.research.construction import resolve_rule
from src.intelligence.research.families import features
from src.intelligence.research.runner import (
    BudgetConfig,
    RunContext,
    RunRefused,
    _check_gated,
    run_family,
    static_gate,
)
from src.intelligence.research.spec import FamilySpec, load_spec_from_file
from src.intelligence.research.timing import e17_memory
from tests.unit.research.test_spec_hashes_pinned import ROOT

BPS = wl._FAMILY_BPS  # 4 rows a session: slots 0 and 1
HALF_DAYS = (60, 110)  # row 3 of these sessions is padding
GATE = "  keep: 0.1\n  trade_slots: [0]\n"


def _run(spec_text, tmp_path, *, panel=None, allow=True):
    root = tmp_path / "root"
    (root / "research/specs").mkdir(parents=True)
    path = root / "research/specs/f.yaml"
    path.write_text(spec_text)
    loaded = load_spec_from_file(path, root=root)
    ctx = RunContext(
        root=root, budget=BudgetConfig("test", 1, 0.05), term_structure_min_band_shifts=5
    )
    panel = panel if panel is not None else wl._family_panel(746, half_days=HALF_DAYS)
    rows = asyncio.run(
        run_family(loaded, ctx, mode="synthetic", panel=panel, allow_gated_synthetic=allow)
    )
    return root, loaded, rows


@pytest.fixture(scope="module")
def hold(tmp_path_factory):
    """The hold-like run: opening slot, keep 0.1, a horizon of one session, two half days."""
    text = wl._family_spec_text(BPS, BPS, (5, 20), GATE)
    return _run(text, tmp_path_factory.mktemp("hold"))


def _weights_file(root, rows, member):
    entry = rows[member]["evidence"]["weights_file"]
    path = root / entry["path"]
    return path, entry, np.load(path, allow_pickle=False)


# test 4: an ungated spec runs the arithmetic of before


def test_ungated_spec_has_no_weights_file_or_record_field(tmp_path):
    root, _, rows = _run(wl._family_spec_text(), tmp_path, allow=False)
    assert {r["status"] for r in rows.values()} == {"completed"}
    assert all("weights_file" not in r["evidence"] for r in rows.values())
    assert not (root / "research" / "weights").exists()


def test_ungated_spec_is_the_old_rule_and_mask_bit_for_bit(tmp_path, monkeypatch):
    spec = load_spec_from_file(ROOT / "research/specs/family1_h2.yaml", root=ROOT).model
    assert keep_gate.resolve(spec, 26) == resolve_rule(spec, 26)  # identity: test_keep_gate
    _, _, via_seams = _run(wl._family_spec_text(), tmp_path / "a", allow=False)
    monkeypatch.setattr(runner.keep_gate, "resolve", resolve_rule)
    _, _, before = _run(wl._family_spec_text(), tmp_path / "b", allow=False)
    for member, row in via_seams.items():
        np.testing.assert_array_equal(row["series"].values, before[member]["series"].values)
        np.testing.assert_array_equal(row["series"].sessions, before[member]["series"].sessions)
        assert json.dumps(row["evidence"], sort_keys=True, default=str) == json.dumps(
            before[member]["evidence"], sort_keys=True, default=str
        )
        assert row["evidence"].keys() == before[member]["evidence"].keys()


# test 5: the mask on half days and the array start


def test_slot_mask_on_a_half_day_and_row_zero_is_session_row_zero():
    bps, n_sessions = 26, 3
    valid = np.ones(bps * n_sessions, dtype=bool)
    valid[bps + 14 : 2 * bps] = False  # session 1 closes at 13:00: rows 14 to 25 are padding
    mask = keep_gate.slot_rows(len(valid), bps, (0, 12)) & valid
    rows = np.flatnonzero(mask)
    # slot 12 (row 23) of the half day is padding and slot 0 of the session after it sits on
    # the half day's row 25: neither trades
    assert 23 in rows and 25 in rows  # session 0
    assert bps + 23 not in rows and bps + 25 not in rows  # the half day
    assert 2 * bps + 23 in rows  # session 2's closing slot
    # row 0 is session row 0: the opening slot's row is the last row of a session, never row 0
    assert not keep_gate.slot_rows(2 * bps, bps, (0,))[0]
    assert keep_gate.slot_rows(2 * bps, bps, (0,)).nonzero()[0].tolist() == [25, 51]
    # an array that starts one row late shifts every slot
    late = keep_gate.slot_rows(2 * bps - 1, bps, (0,)).nonzero()[0].tolist()
    assert late == [25] and late != [24, 50]


def test_the_session_after_a_half_day_gets_no_slot_zero_position(hold):
    root, _, rows = hold
    _, _, held = _weights_file(root, rows, "mean5")
    sessions = held["timestamps"].astype("datetime64[D]")
    panel = wl._family_panel(746, half_days=HALF_DAYS)
    first_day = np.datetime64(panel.timestamps[0], "D")
    # the half day's own row 3 is padding, so no entry is placed there
    half_day_dates = {first_day + s for s in HALF_DAYS}
    assert not half_day_dates & set(sessions.tolist())
    # every other session (bar the last row's, which is traded but unscored) has one row
    assert len(sessions) == len(set(sessions.tolist())) == _SESSIONS - len(HALF_DAYS)


_SESSIONS = wl._FAMILY_SESSIONS


# test 6: the 26-bar target around a half day


def test_the_hold_target_is_open_to_the_next_sessions_close():
    bps, n_sessions, half = 26, 6, 3
    rng = np.random.default_rng(5)
    n = bps * n_sessions
    opens = 100 * np.exp(np.cumsum(rng.normal(0, 0.001, (n, 3)), axis=0))
    closes = opens * np.exp(rng.normal(0, 0.001, opens.shape))
    session = np.repeat(np.arange(n_sessions), bps)
    last_row = {s: s * bps + bps - 1 for s in range(n_sessions)}
    last_row[half] = half * bps + 13  # 13:00 close: 14 traded rows
    pad = np.arange(half * bps + 14, (half + 1) * bps)
    opens[pad] = np.nan
    closes[pad] = np.nan
    fwd = panel_mod.forward_returns(opens, 26, session, closes)
    for s in range(n_sessions - 1):
        row = s * bps + 25  # the opening slot's row: the previous session's last bar
        entry = row + 1
        want = np.log(closes[last_row[s + 1]] / opens[entry])
        if s == half - 1:  # the next session is the half day: exits at its 13:00 close
            assert last_row[s + 1] == half * bps + 13
        np.testing.assert_array_equal(fwd[row], want)
    assert np.isnan(fwd[-1]).all()
    # the target exists on the half day's padding row 25 (the next session's open to its close),
    # so only the trade mask's valid rows keep a position off it
    valid = np.ones(n, dtype=bool)
    valid[pad] = False
    assert np.isfinite(fwd[half * bps + 25]).all()
    assert not (keep_gate.slot_rows(n, bps, (0,)) & valid)[half * bps + 25]


# test 8: the hold's memory, horizon in sessions and stored series


def test_hold_memory_horizon_and_stored_series(hold):
    text = wl._family_spec_text(26, 26, (5, 20), GATE)
    spec = load_spec_from_file_text(text)
    assert e17_memory(20, spec.horizon, 26, spec.construction.vol_window_sessions) == 20
    assert horizon_sessions(text, None) == 1
    _, loaded, rows = hold
    for member in ("mean5", "mean20"):
        assert rows[member]["status"] == "completed"
        series = rows[member]["series"]
        # the last row opens a hold with no target: one trailing session with D_s exactly 0
        assert series.values[-1] == 0.0 and series.values[-2] != 0.0
        assert rows[member]["evidence"]["decision"]["memory_sessions"] == 20
        last = series.sessions[-1].astype("datetime64[D]").item()
        record = {"sessions": series.sessions, "d_s": series.values}
        assert last_session_refusals([record], [1], {1: last}) == []
        assert last_session_refusals([record], [1], {1: last.replace(day=1)})


def load_spec_from_file_text(text):
    from src.intelligence.research.spec import parse_spec_text

    return parse_spec_text(text)


# test 11: the weights file


def test_weights_file_of_a_gated_spec(hold):
    root, loaded, rows = hold
    for member in ("mean5", "mean20"):
        path, entry, held = _weights_file(root, rows, member)
        assert entry["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
        assert set(held.files) == {
            "timestamps",
            "symbols",
            "weights",
            "member",
            "spec_hash",
            "snapshot_hash",
            "code_commit",
        }
        assert str(held["member"]) == member and str(held["spec_hash"]) == loaded.spec_hash
        assert held["weights"].dtype == np.float64
        assert held["weights"].shape == (len(held["timestamps"]), len(held["symbols"]))
        # one row a session, and only on the opening slot's row (row bps - 1)
        days = held["timestamps"].astype("datetime64[D]")
        assert len(set(days.tolist())) == len(days)
        positioned = np.isfinite(held["weights"]).all(axis=1)
        assert positioned.any() and (~positioned).any()
        w = held["weights"][positioned]
        np.testing.assert_allclose(w.sum(axis=1), 0.0, atol=1e-12)
        np.testing.assert_allclose(np.abs(w).sum(axis=1), 1.0)


def test_weights_file_bytes_do_not_depend_on_the_clock_or_the_run(tmp_path):
    text = wl._family_spec_text(BPS, BPS, (5, 20), GATE)
    _, _, a = _run(text, tmp_path / "a")
    _, _, b = _run(text, tmp_path / "b")
    for member in a:
        assert (
            a[member]["evidence"]["weights_file"]["sha256"]
            == b[member]["evidence"]["weights_file"]["sha256"]
        )


# the refusals


def _gated_spec(**construction) -> FamilySpec:
    spec = load_spec_from_file(ROOT / "research/specs/family1_h2.yaml", root=ROOT).model
    dump = copy.deepcopy(spec.model_dump(mode="json"))
    dump["construction"].update({"keep": 0.1, "trade_slots": [0, 12], **construction})
    return FamilySpec.model_validate(dump)


def test_gated_spec_is_refused_in_real_mode_and_without_the_allowance(monkeypatch):
    spec = _gated_spec()
    monkeypatch.setattr(runner.battery_pass, "load_records", lambda: [])
    with pytest.raises(RunRefused, match="no recorded E17 battery pass"):
        static_gate(spec, require_pass=True)
    with pytest.raises(RunRefused, match="no E17 H0 battery scores this gated configuration"):
        static_gate(spec, require_pass=False)
    assert static_gate(spec, require_pass=False, allow_gated_synthetic=True) is not None


def test_gated_spec_is_refused_on_a_persistent_routed_family(monkeypatch):
    routed = types.SimpleNamespace(
        NULL_BATTERY=features.NULL_BATTERY, __name__="routed_family_stub"
    )
    monkeypatch.setattr(runner, "family_module", lambda spec: routed)
    with pytest.raises(RunRefused, match="no E17 H0 battery scores this gated configuration"):
        static_gate(_gated_spec(), require_pass=False, allow_gated_synthetic=True)


def test_run_family_refuses_a_gated_spec_in_synthetic_mode_by_default(tmp_path):
    text = wl._family_spec_text(BPS, BPS, (5, 20), GATE)
    with pytest.raises(RunRefused, match="no E17 H0 battery scores this gated configuration"):
        _run(text, tmp_path, allow=False)
    assert not (tmp_path / "root" / "research" / "weights").exists()


def test_trade_slots_need_the_intraday_periodicity_family(monkeypatch):
    spec = _gated_spec()
    _check_gated(spec)  # family 1's members
    monkeypatch.setattr(runner, "family_module", lambda s: features)
    with pytest.raises(RunRefused, match="trade_slots needs"):
        _check_gated(spec)
    _check_gated(_gated_spec(trade_slots=None))  # keep alone applies to any rank family


def test_a_panel_is_whole_sessions_so_slot_rows_line_up():
    panel = wl._family_panel(746)
    with pytest.raises(ValueError, match="whole number of 4-bar sessions"):
        dataclasses.replace(
            panel,
            **{
                k: getattr(panel, k)[:-1]
                for k in ("valid", "open", "close", "volume", "timestamps")
            },
        )


def test_trade_mask_is_on_valid_rows_only():
    cfg = load_spec_from_file_text(wl._family_spec_text()).scoring.evaluation_config()
    panel = wl._family_panel(746, half_days=HALF_DAYS)
    trade = runner._trade(panel, cfg)
    assert trade.any() and not (trade & ~panel.valid).any()


def test_a_gated_record_carries_no_shift_null_and_an_ungated_one_does(hold, tmp_path):
    for row in hold[2].values():
        assert row["evidence"]["shift_null"] is None
        assert "term_structure" not in row["evidence"].get("disclosure", {})
    _, _, ungated = _run(wl._family_spec_text(), tmp_path, allow=False)
    for row in ungated.values():
        assert row["evidence"]["shift_null"] is not None
        assert "term_structure" in row["evidence"]["disclosure"]


def test_the_shift_diagnostic_is_absent_for_a_gated_spec():
    assert runner._shift_diagnostic(None, 0, _gated_spec(), 2, None, None, None, None) == (None, 0)


# a book scores its families through its own construction, so a gated family in one is refused


def _book_of(family: FamilySpec):
    book = load_spec_from_file(ROOT / "research/specs/book_v1.yaml", root=ROOT).model
    return types.SimpleNamespace(model=book, families=[types.SimpleNamespace(model=family)])


@pytest.mark.parametrize("gate", [{"trade_slots": None}, {"keep": None}])
def test_a_gated_family_in_a_book_is_refused_by_the_tree_check(gate):
    with pytest.raises(RunRefused, match="a book does not apply"):
        runner._check_spec_tree(_book_of(_gated_spec(**gate)), "synthetic")


@pytest.mark.parametrize("mode", ["real", "synthetic"])
def test_run_book_refuses_a_gated_family_even_when_its_battery_pass_is_current(monkeypatch, mode):
    monkeypatch.setattr(runner, "static_gate", lambda spec, **kw: object())  # a pass on record
    ctx = RunContext(root=ROOT, budget=BudgetConfig("test", 1, 0.05))
    with pytest.raises(RunRefused, match="a book does not apply"):
        asyncio.run(runner.run_book(_book_of(_gated_spec()), ctx, mode=mode))


# the weights file is output only: a failed write costs the file, never a member's series


def test_a_failed_weights_write_keeps_every_members_series(tmp_path, monkeypatch):
    def full_disk(path, **kwargs):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(runner.keep_gate, "write_weights_file", full_disk)
    _, _, rows = _run(wl._family_spec_text(BPS, BPS, (5, 20), GATE), tmp_path)
    assert set(rows) == {"mean5", "mean20"}
    for row in rows.values():
        assert row["status"] == "completed" and row["series"] is not None
        assert "No space left" in row["evidence"]["weights_file"]["error"]
