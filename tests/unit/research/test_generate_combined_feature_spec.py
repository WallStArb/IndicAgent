"""Plan 2 T12 (todo 442): the spec generator on a synthetic member set and a synthetic S0 grid.

The member set is the 199-column memory fixture (real registry columns, so every member passes
`_check_input_column`); the grid is a weekday calendar written as build_s0_grid's `.npz`. No
database and no return are read."""

from __future__ import annotations

import dataclasses
import datetime
import json
from pathlib import Path

import numpy as np
import pytest

from scripts.ops import book_launch_check as bc
from scripts.research import generate_combined_feature_spec as gen
from src.intelligence.research import certificate, power, recipe
from src.intelligence.research import null_battery_combined_features as nb
from src.intelligence.research import runner as runner_mod
from src.intelligence.research import spec as spec_mod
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


# T18's power record as the generator reads it (book, counted share, frozen planted IC).
RECORD = gen.PowerRecord(gen.BOOK, 0.3, 0.01)


def _write(tmp_path: Path, member_set: nb.MemberSet, record: gen.PowerRecord | None = RECORD):
    family, book, rules = gen.generate(member_set, PIN, SESSIONS, record, None if record else 0.02)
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
    first = gen.generate(member_set, PIN, SESSIONS, RECORD)
    assert gen.generate(member_set, PIN, SESSIONS, RECORD) == first
    a, _ = _write(tmp_path / "a", member_set)
    b, _ = _write(tmp_path / "b", member_set)
    assert a.spec_hash == b.spec_hash and a.canonical == b.canonical
    c, _ = _write(tmp_path / "c", member_set, gen.PowerRecord(gen.BOOK, 0.3, 0.02))
    assert c.spec_hash != a.spec_hash  # the planted IC is in the hash
    d, _ = _write(tmp_path / "d", member_set, gen.PowerRecord(gen.BOOK, 0.25, 0.01))
    assert d.spec_hash != a.spec_hash  # so is the share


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
    assert (p.seed, p.calibration_seed, p.planted_rank_ic, p.signal_share) == (
        6442000,
        6443000,
        0.01,
        0.3,
    )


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
        gen.generate(member_set, PIN, SESSIONS, None, 0.003)
    with pytest.raises(ValueError, match="prereg 9 grid"):
        gen.generate(member_set, PIN, SESSIONS, gen.PowerRecord(gen.BOOK, 0.3, 0.003))
    with pytest.raises(ValueError, match="unresolved"):
        gen.generate(nb.LEGACY_MEMBER_SET, PIN, SESSIONS, RECORD)


def test_the_book_takes_a_record_or_a_smoke_ic_exactly_one(member_set):
    with pytest.raises(ValueError, match="exactly one"):
        gen.generate(member_set, PIN, SESSIONS, None)
    with pytest.raises(ValueError, match="exactly one"):
        gen.generate(member_set, PIN, SESSIONS, RECORD, 0.02)
    with pytest.raises(ValueError, match="names book 'other'"):
        gen.generate(member_set, PIN, SESSIONS, gen.PowerRecord("other", 0.3, 0.01))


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
    _, book, _ = gen.generate(member_set, PIN, SESSIONS, RECORD)
    unread = [ln for ln in book.splitlines() if ln.startswith("# Unread by the member plant")]
    assert unread == [
        "# Unread by the member plant (pinned, disclosed, never retuned): participation_ratio, "
        "n_common_factors, plant_lags_sessions."
    ]


def _main_inputs(tmp_path: Path, resolved: nb.MemberSet) -> list[str]:
    ms_path = tmp_path / "member_set.json"
    ms_path.write_text(json.dumps({**resolved.to_json(), "config_projection_hash": PIN}))
    grid = tmp_path / "grid.npz"
    np.savez(grid, sessions=np.array(SESSIONS, dtype="datetime64[ns]"), symbols=np.array(["A"]))
    (tmp_path / "research" / "specs").mkdir(parents=True)
    return ["--member-set", str(ms_path), "--grid", str(grid), "--root", str(tmp_path)]


def _write_record(root: Path, record: dict) -> None:
    (root / gen.POWER_RECORD).parent.mkdir(parents=True, exist_ok=True)
    (root / gen.POWER_RECORD).write_text(json.dumps(record))


def test_main_writes_the_counted_book_from_t18s_record(tmp_path, _resolved, capsys):
    """B1: share and planted IC come from T18's committed record, never typed, with no marker."""
    argv = _main_inputs(tmp_path, _resolved)
    _write_record(tmp_path, {"book": gen.BOOK, "signal_share": 0.3, "planted_rank_ic": 0.01})
    assert gen.main(argv) == 0
    out = json.loads(capsys.readouterr().out)
    family, book, rules = gen.generate(_resolved, PIN, SESSIONS, RECORD)
    assert (tmp_path / gen.FAMILY_PATH).read_text() == family
    assert (tmp_path / gen.BOOK_PATH).read_text() == book
    assert gen.SMOKE_ONLY_MARKER not in book and "SMOKE" not in book
    assert out["smoke_only"] is False
    assert out["trading_start"] == rules.trading_start.isoformat()
    assert out["sub_periods"] == [[lo.isoformat(), hi.isoformat()] for lo, hi in rules.sub_periods]


def test_main_without_a_record_writes_only_a_smoke_only_spec(tmp_path, _resolved, capsys):
    argv = _main_inputs(tmp_path, _resolved)
    with pytest.raises(SystemExit) as refused:  # no record and no --smoke-only: nothing written
        gen.main(argv)
    assert refused.value.code == 2
    assert not (tmp_path / gen.BOOK_PATH).exists()
    capsys.readouterr()
    assert gen.main([*argv, "--smoke-only", "0.02"]) == 0
    assert json.loads(capsys.readouterr().out)["smoke_only"] is True
    _, book, _ = gen.generate(_resolved, PIN, SESSIONS, None, 0.02)
    assert (tmp_path / gen.BOOK_PATH).read_text() == book


def test_main_refuses_smoke_only_beside_a_record_and_a_record_for_another_book(tmp_path, _resolved):
    argv = _main_inputs(tmp_path, _resolved)
    _write_record(tmp_path, {"book": gen.BOOK, "signal_share": 0.3, "planted_rank_ic": 0.01})
    with pytest.raises(SystemExit) as refused:
        gen.main([*argv, "--smoke-only", "0.02"])
    assert refused.value.code == 2
    _write_record(tmp_path, {"book": "other", "signal_share": 0.3, "planted_rank_ic": 0.01})
    with pytest.raises(ValueError, match="names book 'other'"):
        gen.main(argv)
    assert not (tmp_path / gen.BOOK_PATH).exists()


@pytest.mark.parametrize(
    ("raw", "match"),
    [
        ({"book": gen.BOOK, "signal_share": 0.3}, "planted_rank_ic None is not a number"),
        ({"book": gen.BOOK, "planted_rank_ic": 0.01}, "signal_share None is not a number"),
        ({"signal_share": 0.3, "planted_rank_ic": 0.01}, "names no book"),
        ({"book": gen.BOOK, "signal_share": True, "planted_rank_ic": 0.01}, "not a number"),
        ({"book": gen.BOOK, "signal_share": 0.0, "planted_rank_ic": 0.01}, "not in"),
        ({"book": gen.BOOK, "signal_share": 0.3, "planted_rank_ic": 0.015}, "prereg 9 grid"),
        (
            {"book": gen.BOOK, "signal_share": gen.SIGNAL_SHARE_SMOKE, "planted_rank_ic": 0.01},
            "smoke-only value",
        ),
        ([], "not a JSON object"),
    ],
)
def test_a_malformed_power_record_refuses(raw, match):
    with pytest.raises(ValueError, match=match):
        gen.PowerRecord.from_json(raw)


def test_the_counted_share_of_one_half_is_a_record_and_the_sentinel_is_not_a_candidate():
    """R16 (2026-12-15): T18 settles on 0.5, so the smoke sentinel must not equal it."""
    record = gen.PowerRecord.from_json(
        {"book": gen.BOOK, "signal_share": 0.5, "planted_rank_ic": 0.01}
    )
    assert record.signal_share == 0.5
    assert gen.SIGNAL_SHARE_SMOKE != 0.5
    assert gen.SIGNAL_SHARE_SMOKE not in (0.25, 0.5, 1.0)


def test_the_smoke_only_book_marks_both_power_lines_and_the_header(tmp_path, member_set):
    """R16: without T18's record the share is the smoke value and the planted IC is typed; both
    lines and the header carry the marker, and the counted book carries none."""
    loaded, _ = _write(tmp_path, member_set, record=None)
    assert loaded.model.power.signal_share == gen.SIGNAL_SHARE_SMOKE
    assert loaded.model.power.planted_rank_ic == 0.02
    assert json.loads(loaded.canonical)["book"]["power"]["signal_share"] == gen.SIGNAL_SHARE_SMOKE
    _, book, _ = gen.generate(member_set, PIN, SESSIONS, None, 0.02)
    for key in ("  signal_share:", "  planted_rank_ic:"):
        line = next(ln for ln in book.splitlines() if ln.startswith(key))
        assert gen.SMOKE_ONLY_MARKER in line
    assert any(gen.SMOKE_ONLY_MARKER in ln for ln in book.splitlines() if ln.startswith("# "))
    _, counted, _ = gen.generate(member_set, PIN, SESSIONS, RECORD)
    assert gen.SMOKE_ONLY_MARKER not in counted


def _committed(root: Path, files: dict[str, str]) -> str:
    from tests.unit.test_guarded_run_launch_paths import _git

    root.mkdir(parents=True)
    _git(root, "init", "-q", "-b", "main")
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "head")
    return _git(root, "rev-parse", "HEAD")


def _study_identity() -> dict:
    """What a study on this code and member set records beside its scope."""
    ms = nb.active_member_set()
    sc = nb.CombinedScenario("t", members=ms.members, max_member_memory=ms.max_member_memory)
    return {
        "power_code_key": power.power_code_key(),
        "memory_sessions": nb.cell_memory_sessions(sc),
    }


def _scoped_record(family: str, book: str, **edit) -> str:
    from src.intelligence.research.spec import parse_spec_text

    scope = gen.power_scope(parse_spec_text(book), [parse_spec_text(family)]) | edit
    return json.dumps(
        {"book": gen.BOOK, "signal_share": 0.3, "planted_rank_ic": 0.01, "scope": scope}
        | _study_identity()
    )


def test_the_launch_check_passes_the_counted_book_and_refuses_the_smoke_one(tmp_path, member_set):
    """B1 end to end: the generator's own output, parsed by the real spec parser, through the
    launch check's power refusals (battery-head and book-run share them)."""
    from src.intelligence.research.spec import parse_spec_text

    family, counted, _ = gen.generate(member_set, PIN, SESSIONS, RECORD)
    _, smoke, _ = gen.generate(member_set, PIN, SESSIONS, None, 0.01)
    record = _scoped_record(family, counted)
    for name, text, want in (("counted", counted, []), ("smoke", smoke, None)):
        root = tmp_path / name
        head = _committed(
            root, {gen.BOOK_PATH: text, gen.FAMILY_PATH: family, gen.POWER_RECORD: record}
        )
        book = parse_spec_text(text)
        got = bc.power_refusals(root, head, gen.BOOK_PATH, book)
        if want is not None:
            assert got == want
        else:
            assert got == [
                f"book {gen.BOOK}: power.signal_share {gen.SIGNAL_SHARE_SMOKE} is the smoke-only "
                "value (R16)",
                f"book {gen.BOOK}: power.signal_share {gen.SIGNAL_SHARE_SMOKE} is not T18's 0.3",
            ]


@pytest.mark.parametrize(
    ("part", "key", "value"),
    [
        ("panel", "eligibility", {"types": ["CS"]}),  # the universe
        ("panel", "universe", "universe_membership_core"),
        ("construction", "scored_names_only", False),  # the mask
        ("construction", "vol_floor_quantile", 0.2),
        ("horizon", None, 21),  # the target
        ("factor_spec", None, "vintage_2"),
    ],
)
def test_the_launch_check_refuses_a_power_record_of_another_universe_mask_or_target(
    tmp_path, member_set, part, key, value
):
    from src.intelligence.research.spec import parse_spec_text

    family, book, _ = gen.generate(member_set, PIN, SESSIONS, RECORD)
    scope = gen.power_scope(parse_spec_text(book), [parse_spec_text(family)])
    other = scope[part] | {key: value} if key else value
    root = tmp_path / "repo"
    head = _committed(
        root,
        {
            gen.BOOK_PATH: book,
            gen.FAMILY_PATH: family,
            gen.POWER_RECORD: _scoped_record(family, book, **{part: other}),
        },
    )
    got = bc.power_refusals(root, head, gen.BOOK_PATH, parse_spec_text(book))
    assert got == [f"T18's power record was not simulated on this book's {part}"]


def test_the_launch_check_refuses_a_power_record_that_names_no_scope(tmp_path, member_set):
    from src.intelligence.research.spec import parse_spec_text

    family, book, _ = gen.generate(member_set, PIN, SESSIONS, RECORD)
    record = json.dumps({"book": gen.BOOK, "signal_share": 0.3, "planted_rank_ic": 0.01})
    root = tmp_path / "repo"
    head = _committed(
        root, {gen.BOOK_PATH: book, gen.FAMILY_PATH: family, gen.POWER_RECORD: record}
    )
    got = bc.power_refusals(root, head, gen.BOOK_PATH, parse_spec_text(book))
    assert got == ["T18's power record names no scope (universe, mask, target): rerun the study"]


def test_the_family_declares_common_stock_and_adr_only(tmp_path, member_set):
    from src.intelligence.research.spec import parse_spec_text

    family, _, _ = gen.generate(member_set, PIN, SESSIONS, RECORD)
    assert parse_spec_text(family).panel.eligibility.model_dump() == {
        "types": ["ADRC", "CS"],
        "dollar_volume_enter": 1e6,
        "dollar_volume_exit": 5e5,
        "min_close": 1.0,
    }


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


def test_the_position_limit_is_in_the_hashed_recipe(tmp_path, member_set):
    loaded, _ = _write(tmp_path, member_set)
    book = loaded.model
    assert book.position_limit.max_position_adv_fraction == 0.01
    assert book.position_limit.execution_window == "mid_session"
    assert loaded.families[0].model.panel.target_window is not None
    assert "not point in time" in (tmp_path / gen.BOOK_PATH).read_text()
    looser = book.model_copy(
        update={
            "position_limit": book.position_limit.model_copy(
                update={"max_position_adv_fraction": 0.02}
            )
        }
    )
    changed = dataclasses.replace(loaded, model=looser)
    name = f"book.{book.book}"
    before = recipe.book_recipes(loaded, {})[name].recipe_hash
    assert recipe.book_recipes(changed, {})[name].recipe_hash != before
    assert spec_mod._book_dump(looser) != spec_mod._book_dump(book)
    unlimited = book.model_copy(update={"position_limit": None})
    assert "position_limit" not in spec_mod._book_dump(unlimited)


@pytest.mark.parametrize(
    "change", [{"power_code_key": "0" * 64}, {"memory_sessions": 1}, {"power_code_key": None}]
)
def test_the_launch_check_refuses_a_record_of_other_power_code_or_memory(
    tmp_path, member_set, monkeypatch, change
):
    loaded, _ = _write(tmp_path, member_set)
    monkeypatch.setattr(nb, "active_member_set", lambda: member_set)
    monkeypatch.setattr(bc, "read_at_commit", lambda root, commit, p: (tmp_path / p).read_text())
    good = dataclasses.replace(
        RECORD,
        scope=gen.power_scope(loaded.model, [f.model for f in loaded.families]),
        **_study_identity(),
    )
    assert bc._scope_refusals(tmp_path, "HEAD", loaded.model, good) == []
    bad = dataclasses.replace(good, **change)
    assert len(bc._scope_refusals(tmp_path, "HEAD", loaded.model, bad)) == 1
