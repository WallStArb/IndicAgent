"""Plan 2 T12 (todo 442): the spec generator on a synthetic member set and a synthetic S0 grid.

The member set is the 199-column memory fixture (real registry columns, so every member passes
`_check_input_column`); the grid is a weekday calendar written as build_s0_grid's `.npz`. No
database and no return are read."""

from __future__ import annotations

import datetime
import json
from pathlib import Path

import numpy as np
import pytest

from scripts.research import generate_combined_feature_spec as gen
from src.intelligence.research import certificate
from src.intelligence.research import null_battery_combined_features as nb
from src.intelligence.research import runner as runner_mod
from src.intelligence.research.feature_inputs import feature_config
from src.intelligence.research.spec import (
    BookSpec,
    FamilySpec,
    load_spec_from_file,
)
from src.intelligence.research.timing import MIN_HISTORY_SESSIONS
from tests.unit.research.test_capture_member_memory import BLOCK, PIN

FIXTURE = Path(__file__).parent / "fixtures" / "member_memory_199.json"
CONFIG = feature_config(BLOCK)  # the capture's provenance config, the one PIN names (R18)


def _fixture_set() -> nb.MemberSet:
    """The fixture's 199 columns at their member memory, as the resolver writes them: captured
    under the stored 1d batches' projection that PIN names (R18), so no recompute is needed."""
    memory = json.loads(FIXTURE.read_text())["member_memory_sessions"]
    return nb.member_set_from_registry(memory, controls=(), origins={c: "x" for c in memory})


@pytest.fixture(scope="module")
def _resolved() -> nb.MemberSet:
    return _fixture_set()


@pytest.fixture
def member_set(monkeypatch, _resolved):
    ms = _resolved
    monkeypatch.setattr(nb, "active_member_set", lambda: ms)
    return ms


def _weekdays(lo: datetime.date, hi_exclusive: datetime.date) -> list[datetime.date]:
    days, d = [], lo
    while d < hi_exclusive:
        if d.weekday() < 5:
            days.append(d)
        d += datetime.timedelta(days=1)
    return days


SESSIONS = _weekdays(datetime.date(2003, 1, 2), datetime.date(2025, 12, 24))


def _write(tmp_path: Path, member_set: nb.MemberSet, ic: float = 0.01):
    family, book, rules = gen.generate(member_set, PIN, SESSIONS, ic)
    (tmp_path / "research" / "specs").mkdir(parents=True)
    (tmp_path / gen.FAMILY_PATH).write_text(family)
    (tmp_path / gen.BOOK_PATH).write_text(book)
    return load_spec_from_file(tmp_path / gen.BOOK_PATH, tmp_path), rules


def test_the_grid_npz_round_trips(tmp_path):
    path = tmp_path / "grid.npz"
    stamps = np.array(SESSIONS, dtype="datetime64[ns]")
    np.savez(path, sessions=stamps, symbols=np.array(["A", "B"]))
    assert gen.grid_sessions(path) == SESSIONS


def test_same_inputs_give_the_same_bytes_and_hash(tmp_path, member_set):
    first = gen.generate(member_set, PIN, SESSIONS, 0.01)
    assert gen.generate(member_set, PIN, SESSIONS, 0.01) == first
    a, _ = _write(tmp_path / "a", member_set)
    b, _ = _write(tmp_path / "b", member_set)
    assert a.spec_hash == b.spec_hash and a.canonical == b.canonical
    c, _ = _write(tmp_path / "c", member_set, ic=0.02)
    assert c.spec_hash != a.spec_hash  # the planted IC is in the hash


def test_the_spec_loads_and_members_follow_the_member_set(tmp_path, member_set):
    loaded, _ = _write(tmp_path, member_set)
    book, family = loaded.model, loaded.families[0].model
    assert isinstance(book, BookSpec) and isinstance(family, FamilySpec)
    memory = dict(member_set.memory_sessions)
    assert [m.input.column for m in family.members] == list(member_set.columns)
    for m in family.members:
        assert m.declared_memory_rows == memory[m.input.column]  # R14, verbatim
        assert m.input.coverage_floor == gen.MEMBER_COVERAGE_FLOOR
        assert m.input.config_projection_hash == PIN
        runner_mod._check_input_column(m)
    assert nb.inputs_mismatch(family) == []
    p = book.power
    assert (p.seed, p.calibration_seed, p.planted_rank_ic) == (6442000, 6443000, 0.01)


def test_the_book_passes_runner_admission(tmp_path, member_set):
    """T7: the spec-load rules and the certificate comparison of the settings dict."""
    loaded, _ = _write(tmp_path, member_set)
    book, family = loaded.model, loaded.families[0].model
    runner_mod._check_spec(family, "real", book)
    runner_mod._check_member_memory(family, {"1d": CONFIG})  # declared rows = the runner's (R18)
    memories = {
        m.name: runner_mod._member_memory(family, m, {"1d": CONFIG}) for m in family.members
    }
    assert {m.input.column: memories[m.name].sessions for m in family.members} == dict(
        member_set.memory_sessions
    )
    settings = runner_mod._ridge_multi_settings(book, family, memories)
    want = json.loads(json.dumps(certificate.ridge_multi_config(nb)))
    assert settings == want
    cert = {
        "schema": certificate.SCHEMA,
        "sessions": certificate.REAL_SESSIONS,
        "code": {"x": "y"},
        "ridge": want,
        "cells": {
            c: {lvl: {"holds": True} for lvl in certificate.GATED_LEVELS} for c in nb.GATING_CELLS
        },
    }
    assert (
        certificate.fitted_book_refusal("ridge_multi", None, "real", cert, {"x": "y"}, settings)
        is None
    )


def test_the_scoring_rules_are_evaluated_on_the_grid(member_set):
    L = nb.certified_inputs()["memory_sessions"]
    rules = gen.scoring_rules(SESSIONS, L)
    anchor = SESSIONS.index(nb._REFIT_ANCHOR)
    assert rules.trading_start == SESSIONS[anchor] == nb._REFIT_ANCHOR  # R17
    assert rules.first_tested == SESSIONS[anchor + L + MIN_HISTORY_SESSIONS]
    assert rules.sub_periods[0][0] == rules.first_tested
    assert rules.sub_periods[-1][1] == SESSIONS[-1]
    for (_, hi), (lo, _) in zip(rules.sub_periods, rules.sub_periods[1:]):
        assert (hi.month, hi.day, lo.month, lo.day) == (12, 31, 1, 1)
        assert lo == hi + datetime.timedelta(days=1)
    assert len(rules.sub_periods) == 3


def test_a_grid_without_the_anchor_or_tested_sessions_refuses():
    no_anchor = [d for d in SESSIONS if d != nb._REFIT_ANCHOR]
    with pytest.raises(ValueError, match="anchor"):
        gen.scoring_rules(no_anchor, 100)
    with pytest.raises(ValueError, match="no tested session"):
        gen.scoring_rules(SESSIONS, len(SESSIONS))
    with pytest.raises(ValueError, match="end_exclusive"):
        gen.scoring_rules([*SESSIONS, gen.END_EXCLUSIVE], 100)
    with pytest.raises(ValueError, match="collide|holds no tested"):
        short = _weekdays(datetime.date(2004, 1, 2), datetime.date(2005, 6, 1))
        gen.scoring_rules(short, 10)


def test_an_off_grid_ic_and_an_unresolved_member_set_refuse(member_set):
    with pytest.raises(ValueError, match="prereg 9 grid"):
        gen.generate(member_set, PIN, SESSIONS, 0.003)
    with pytest.raises(ValueError, match="unresolved"):
        gen.generate(nb.LEGACY_MEMBER_SET, PIN, SESSIONS, 0.01)


def test_the_member_plant_power_reads_are_asserted_and_disclosed(member_set):
    """R15: the plant reads these fields; the rest is written into the header as unread."""
    reads = gen.power_field_reads()
    assert set(reads) == {
        "planted_rank_ic",
        "replicates",
        "seed",
        "calibration_panels",
        "calibration_seed",
        "calibration_tolerance",
        "signal_share",
    }
    _, book, _ = gen.generate(member_set, PIN, SESSIONS, 0.01)
    unread = [ln for ln in book.splitlines() if ln.startswith("# Unread by the member plant")]
    assert unread == [
        "# Unread by the member plant (pinned, disclosed, never retuned): participation_ratio, "
        "n_common_factors, plant_lags_sessions."
    ]


def test_main_writes_both_specs_from_the_files(tmp_path, _resolved, monkeypatch, capsys):
    ms_path = tmp_path / "member_set.json"
    ms_path.write_text(json.dumps({**_resolved.to_json(), "config_projection_hash": PIN}))
    grid = tmp_path / "grid.npz"
    np.savez(grid, sessions=np.array(SESSIONS, dtype="datetime64[ns]"), symbols=np.array(["A"]))
    (tmp_path / "research" / "specs").mkdir(parents=True)
    argv = ["--member-set", str(ms_path), "--grid", str(grid)]
    argv += ["--planted-rank-ic", "0.01", "--root", str(tmp_path)]
    assert gen.main(argv) == 0
    out = json.loads(capsys.readouterr().out)
    family, book, rules = gen.generate(_resolved, PIN, SESSIONS, 0.01)
    assert (tmp_path / gen.FAMILY_PATH).read_text() == family
    assert (tmp_path / gen.BOOK_PATH).read_text() == book
    assert out["trading_start"] == rules.trading_start.isoformat()
    assert out["sub_periods"] == [[lo.isoformat(), hi.isoformat()] for lo, hi in rules.sub_periods]


def test_the_book_carries_a_declared_smoke_only_signal_share(tmp_path, member_set):
    """R16: the share is in the spec (and its hash), at the smoke value, marked smoke only."""
    loaded, _ = _write(tmp_path, member_set)
    assert loaded.model.power.signal_share == gen.SIGNAL_SHARE_SMOKE
    assert json.loads(loaded.canonical)["book"]["power"]["signal_share"] == gen.SIGNAL_SHARE_SMOKE
    _, book, _ = gen.generate(member_set, PIN, SESSIONS, 0.01)
    line = next(ln for ln in book.splitlines() if ln.startswith("  signal_share:"))
    assert gen.SMOKE_ONLY_MARKER in line
    assert any(gen.SMOKE_ONLY_MARKER in ln for ln in book.splitlines() if ln.startswith("# "))


def test_check_family_plant_reads_the_share_from_a_real_power_spec(tmp_path, member_set):
    """R16 on the real path: the generated book (a real PowerSpec, not a stand-in) passes the
    pre-ledger plant check, and the same book without the share is refused before the ledger."""
    loaded, _ = _write(tmp_path, member_set)
    book, families = loaded.model, [f.model for f in loaded.families]
    modules = runner_mod.check_family_plant(families, book.power)
    assert [m.__name__ for m in modules] == ["src.intelligence.research.families.combined_features"]
    bare = book.power.model_copy(update={"signal_share": None})
    with pytest.raises(runner_mod.RunRefused, match="signal_share"):
        runner_mod.check_family_plant(families, bare)
    text = (tmp_path / gen.BOOK_PATH).read_text()
    stripped = "\n".join(ln for ln in text.splitlines() if not ln.startswith("  signal_share:"))
    (tmp_path / gen.BOOK_PATH).write_text(stripped + "\n")
    reloaded = load_spec_from_file(tmp_path / gen.BOOK_PATH, tmp_path)
    assert reloaded.model.power.signal_share is None
    assert reloaded.spec_hash != loaded.spec_hash
    with pytest.raises(runner_mod.RunRefused, match="signal_share"):
        runner_mod.check_family_plant([f.model for f in reloaded.families], reloaded.model.power)


def test_main_pins_the_members_to_the_member_sets_projection_and_refuses_without_it(
    tmp_path, _resolved
):
    """R18: the pin comes from the member-set file (the capture's projection), never typed."""
    assert gen.member_set_pin({**_resolved.to_json(), "config_projection_hash": PIN}) == PIN
    with pytest.raises(ValueError, match="config_projection_hash"):
        gen.member_set_pin(_resolved.to_json())


def test_first_tested_is_the_first_session_the_runners_timing_series_tests():
    """The generator's first tested session is `timing_series`'s, not trading_start + L (the
    MIN_HISTORY_SESSIONS term), with trade starting at the anchor (R17)."""
    import numpy as np

    from src.intelligence.research.timing import timing_series

    L = 300
    rules = gen.scoring_rules(SESSIONS, L)
    anchor = SESSIONS.index(nb._REFIT_ANCHOR)
    n = len(SESSIONS)
    trade = np.zeros(n, dtype=bool)
    trade[anchor:] = True
    d = timing_series(
        np.ones((n, 1)),
        np.ones((n, 1)),
        np.ones(n, dtype=bool),
        trade,
        bars_per_session=1,
        warmup_sessions=nb._WARMUP_SESSIONS,
        memory_sessions=L,
    )
    assert SESSIONS[int(np.flatnonzero(np.isfinite(d))[0])] == rules.first_tested
