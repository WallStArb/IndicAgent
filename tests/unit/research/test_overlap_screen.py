"""The overlap screen (head-quant skill, stage 2): a candidate book member against the members a
held book already has, from inputs only.

Reads: no target, no forward return, no database, and no write outside its work directory. A
candidate must be a residual-bar member; the held members are the held spec's own through the
runner's member path. A session measures the rank correlation of the candidate with each held
member and the share of the candidate's cross-sectional variance inside the span of the held
members, a held value missing on a name sitting at that member's mean, as the fitted combiner
places it.
"""

from __future__ import annotations

import asyncio
import dataclasses
import functools
import json
from pathlib import Path

import numpy as np
import pytest

from scripts.research import overlap_screen as ov
from scripts.research import write_book_smoke_panel as wp
from src.intelligence.research import feature_inputs, runner, transforms
from src.intelligence.research import panel as panel_mod
from src.intelligence.research.factors import VINTAGE_1
from src.intelligence.research.families import combined_features, daily_residual
from src.intelligence.research.spec import FamilySpec, load_spec_from_file
from tests.unit.research.test_runner_feature_spec import BLOCK
from tests.unit.research.test_write_book_smoke_panel import NAMES
from tests.unit.research.test_write_book_smoke_panel import (  # noqa: F401
    family as smoke_family,
)

ROOT = Path(__file__).resolve().parents[3]
CANDIDATE = ROOT / "research" / "specs" / "daily_residual_h5_price_only.yaml"
PLANTED = "m_intraday_ret"
MEMBER_199 = ROOT / "tests" / "unit" / "research" / "fixtures" / "member_memory_199.json"


@pytest.fixture
def family(smoke_family):  # noqa: F811 - the imported fixture, under the name tests take
    return smoke_family


@functools.cache
def candidate_spec() -> FamilySpec:
    return load_spec_from_file(CANDIDATE, root=ROOT).model


def candidates() -> list:
    return list(candidate_spec().members)


def write_smoke(family, tmp_path) -> Path:
    return wp.write(family, BLOCK["projection"], tmp_path / "smoke", names=NAMES)


def smoke(path, spec) -> object:
    return asyncio.run(ov.load_smoke(path, spec, Path(".")))[0]


def run_screen(panel, held, candidate, work, **kwargs):
    options = {
        "stride": 50,
        "min_names": 10,
        "rng": np.random.default_rng(0),
        "work_dir": work,
        "book_sharpe": 1.0,
        "member_sharpe": 0.45,
        "years": 20.0,
        "looks": 1898,
    }
    return ov.screen(panel, held, candidate, **{**options, **kwargs})


def session(candidate, held, *, min_names=100, seed=1):
    return ov.session_overlap(candidate, held, min_names=min_names, rng=np.random.default_rng(seed))


def test_a_candidate_inside_the_span_is_fully_spanned() -> None:
    held = np.random.default_rng(0).standard_normal((4000, 3))
    out = session(held[:, 1], held)
    assert out.names == 4000
    assert out.spanned == pytest.approx(1.0, abs=1e-9)
    assert out.rho == pytest.approx([0.0, 1.0, 0.0], abs=0.03)


def test_an_independent_candidate_is_spanned_only_at_the_noise_level() -> None:
    rng = np.random.default_rng(0)
    held, candidate = rng.standard_normal((4000, 3)), rng.standard_normal(4000)
    out = session(candidate, held)
    assert out.spanned < 0.01
    assert out.spanned_null == pytest.approx(3 / 3999, abs=0.002)


def test_the_null_repeats_for_a_seed_and_moves_with_it() -> None:
    rng = np.random.default_rng(0)
    held, candidate = rng.standard_normal((3000, 5)), rng.standard_normal(3000)
    again = session(candidate, held, seed=7), session(candidate, held, seed=7)
    assert again[0].spanned_null == again[1].spanned_null
    assert session(candidate, held, seed=8).spanned_null != again[0].spanned_null


def test_a_missing_held_value_sits_at_that_members_mean_over_the_candidates_names() -> None:
    rng = np.random.default_rng(0)
    n = 3000
    first = rng.normal(5.0, 1.0, n)  # not centred: a gap must take the mean, not zero
    first[rng.random(n) < 0.1] = np.nan
    second = rng.standard_normal(n)
    present = np.isfinite(first)
    filled = np.where(present, first - first[present].mean(), 0.0)
    out = session(0.7 * filled + 0.3 * second, np.column_stack([first, second]))
    assert out.spanned == pytest.approx(1.0, abs=1e-9)


def test_an_absent_or_constant_member_gets_no_correlation_and_no_share() -> None:
    rng = np.random.default_rng(0)
    held, candidate = rng.standard_normal((2000, 3)), rng.standard_normal(2000)
    held[:, 0] = np.nan
    held[:, 1] = 7.0
    out, alone = session(candidate, held), session(candidate, held[:, 2:])
    assert np.isnan(out.rho[:2]).all()
    assert out.spanned == pytest.approx(alone.spanned, rel=1e-9)
    assert out.spanned_null == pytest.approx(alone.spanned_null, rel=1e-9)


def test_a_member_on_fewer_names_than_the_floor_gets_no_correlation() -> None:
    rng = np.random.default_rng(1)
    held, candidate = rng.standard_normal((2000, 2)), rng.standard_normal(2000)
    held[rng.random(2000) >= 0.01, 0] = np.nan  # present on about 20 names
    out = session(candidate, held)
    assert np.isnan(out.rho[0]) and np.isfinite(out.rho[1])


def test_a_session_with_few_names_or_a_constant_candidate_is_skipped() -> None:
    held = np.random.default_rng(0).standard_normal((50, 3))
    few = np.full(50, np.nan)
    few[20:] = np.arange(30.0)
    assert session(few, held) is None
    assert session(np.zeros(50), held, min_names=10) is None


def test_persistence_is_one_for_a_fixed_cross_section_and_near_zero_for_noise() -> None:
    assert ov.persistence(np.tile(np.arange(10.0), (50, 1))) == pytest.approx(1.0)
    assert ov.persistence(np.full((5, 4), np.nan)) is None
    assert ov.persistence(np.ones((5, 4))) is None
    noise = np.random.default_rng(0).standard_normal((400, 200))
    noise[::2, :50] = np.nan
    assert ov.persistence(noise) == pytest.approx(0.0, abs=0.02)


def test_persistence_counts_each_consecutive_pair_once_across_blocks() -> None:
    rows = 3 * ov.PERSISTENCE_ROWS + 5
    base = np.arange(12.0) - 5.5
    values = np.tile(base, (rows, 1))
    flips = (100, ov.PERSISTENCE_ROWS, 2 * ov.PERSISTENCE_ROWS - 1)
    values[list(flips)] = -base  # each turned row makes its two pairs -1; all others are +1
    pairs = rows - 1
    assert ov.persistence(values) == pytest.approx((pairs - 4 * len(flips)) / pairs)


def test_the_book_gains_only_the_candidates_unspanned_part() -> None:
    assert ov.book_with_member(1.0, 0.6, 0.0) == pytest.approx(np.sqrt(1.36))
    assert ov.book_with_member(1.0, 0.6, 1.0) == pytest.approx(1.0)
    assert ov.book_with_member(1.0, 0.6, 0.75) == pytest.approx(np.sqrt(1.0 + 0.36 * 0.25))


def test_the_residual_bars_are_the_runners_own_bar_residuals() -> None:
    rng = np.random.default_rng(0)
    close = np.exp(np.cumsum(rng.normal(0.0, 0.02, (400, 40)), axis=0))
    panel = panel_mod.daily_panel(close, opens=close * np.exp(rng.normal(0.0, 0.005, close.shape)))
    own = runner.compute_residuals(panel, horizon=5, factor_spec=VINTAGE_1).bar
    assert np.array_equal(ov.residual_bars(panel, VINTAGE_1), own, equal_nan=True)


def test_sampled_rows_walk_the_books_tested_sessions_at_the_stride(family) -> None:
    # trading starts with the panel; the declared tested span opens a year later, after memory
    scoring = family.scoring.model_copy(
        update={"trading_start": "2010-01-04", "sub_periods": [("2011-01-03", "2013-12-31")]}
    )
    panel, _ = wp.build(family, BLOCK["projection"], names=NAMES)
    days = panel.timestamps.astype("datetime64[D]")
    rows = ov.sampled_rows(panel, scoring, stride=100)
    tested = np.flatnonzero(
        (days >= np.datetime64("2011-01-03")) & (days <= np.datetime64("2013-12-31"))
    )
    assert tested.size > 500 and rows.tolist() == tested[::100].tolist()
    with pytest.raises(ov.OverlapRefused, match="stride"):
        ov.sampled_rows(panel, scoring, stride=0)


def test_sampled_rows_skip_a_session_the_panel_marks_invalid(family) -> None:
    scoring = family.scoring.model_copy(
        update={"trading_start": "2010-01-04", "sub_periods": [("2011-01-03", "2013-12-31")]}
    )
    panel, _ = wp.build(family, BLOCK["projection"], names=NAMES)
    valid = panel.valid.copy()
    valid[352] = False
    rows = ov.sampled_rows(dataclasses.replace(panel, valid=valid), scoring, stride=100)
    assert rows[0] == 252 and 352 not in rows and (np.diff(rows) >= 99).all()


def test_the_screen_reads_no_forward_return(family, tmp_path, monkeypatch) -> None:
    def refuse(*args, **kwargs):
        raise AssertionError("a forward return was computed")

    monkeypatch.setattr(panel_mod, "forward_returns", refuse)
    monkeypatch.setattr(transforms, "forward_returns", refuse)
    monkeypatch.setattr(transforms, "_legs_s1_target", refuse)
    monkeypatch.setattr(runner, "compute_residuals", refuse)
    path = write_smoke(family, tmp_path)
    panel = smoke(path, family)
    report = run_screen(panel, family, candidate_spec(), tmp_path)
    assert [c["candidate"] for c in report["candidates"]] == [m.name for m in candidates()]


def test_a_held_member_equal_to_the_candidate_is_found_at_rank_correlation_one(
    family, tmp_path
) -> None:
    candidate = candidate_spec()
    panel, arrays = wp.build(family, BLOCK["projection"], names=NAMES)
    arrays[feature_inputs.feature_array_name("1d", "intraday_ret")] = (
        daily_residual.residual_reversal(
            ov.residual_bars(panel, runner.FACTOR_SPECS[family.factor_spec]),
            bars_per_session=1,
            coverage_floor=candidate.construction.coverage_floor,
            window_sessions=21,
        ).astype(np.float32)
    )
    path = panel_mod.save(panel, tmp_path / "smoke", arrays)
    report = run_screen(smoke(path, family), family, candidate, tmp_path)
    row = next(c for c in report["candidates"] if c["candidate"] == "reversal_21")
    assert row["rho"][PLANTED] == pytest.approx(1.0, abs=1e-6)
    assert row["spanned"]["mean"] == pytest.approx(1.0, abs=1e-6)
    assert -1.0 <= row["persistence_lag1"] <= 1.0


def test_a_candidate_that_reads_a_stored_feature_is_refused(family, tmp_path) -> None:
    path = write_smoke(family, tmp_path)
    panel = smoke(path, family)
    with pytest.raises(ov.OverlapRefused, match="residual-bar"):
        run_screen(panel, family, family, tmp_path)


def test_the_snapshot_loader_refuses_a_changed_directory(family, tmp_path) -> None:
    path = write_smoke(family, tmp_path)
    array = next(path.glob("feature__1d__*.npy"))
    values = np.load(array)
    values[0, 0] = values[0, 0] + 1.0
    np.save(array, values, allow_pickle=False)
    with pytest.raises(ValueError, match="hash mismatch"):
        asyncio.run(ov.load_snapshot(path, family, Path(".")))


def test_the_snapshot_loader_refuses_a_panel_that_is_not_the_specs_snapshot(
    family, tmp_path
) -> None:
    path = write_smoke(family, tmp_path)
    with pytest.raises(ValueError, match="does not match the spec"):
        asyncio.run(ov.load_snapshot(path, family, Path(".")))


def test_a_candidate_that_reads_a_panel_field_is_refused(family, tmp_path) -> None:
    path = write_smoke(family, tmp_path)
    candidate = candidate_spec()
    member = candidate.members[2].model_copy(update={"panel_source": "close"})
    with pytest.raises(ov.OverlapRefused, match="panel field"):
        run_screen(
            smoke(path, family),
            family,
            candidate.model_copy(update={"members": [member]}),
            tmp_path,
        )


def test_a_held_spec_that_narrows_its_universe_is_refused(family, tmp_path) -> None:
    path = write_smoke(family, tmp_path)
    narrowed = family.model_copy(
        update={"panel": family.panel.model_copy(update={"members_universe": "us_session_equity"})}
    )
    with pytest.raises(ov.OverlapRefused, match="database"):
        run_screen(smoke(path, family), narrowed, candidate_spec(), tmp_path)


def test_a_held_value_outside_the_centred_rank_range_is_refused(
    family, tmp_path, monkeypatch
) -> None:
    path = write_smoke(family, tmp_path)
    monkeypatch.setattr(combined_features, "centred", lambda x, **kwargs: x * 100.0)
    candidate = candidate_spec()
    one = candidate.model_copy(update={"members": candidate.members[:1]})
    with pytest.raises(ov.OverlapRefused, match="centred rank"):
        run_screen(smoke(path, family), family, one, tmp_path / "work")


def test_the_cgroup_peak_is_read_from_memory_peak_or_is_absent(tmp_path) -> None:
    (tmp_path / "memory.peak").write_text("1073741824\n")
    assert ov.cgroup_peak_gib(tmp_path) == pytest.approx(1.0)
    assert ov.cgroup_peak_gib(tmp_path / "none") is None


def test_a_held_member_that_reads_the_residual_bars_is_refused(family, tmp_path) -> None:
    path = write_smoke(family, tmp_path)
    candidate = candidate_spec()
    held = candidate.model_copy(update={"members": [candidate.members[2]]})
    with pytest.raises(ov.OverlapRefused, match="read the residual bars"):
        run_screen(smoke(path, family), held, candidate, tmp_path / "work")


def test_main_takes_exactly_one_panel(tmp_path) -> None:
    for argv in ([], ["--snapshot", str(tmp_path), "--smoke-panel", str(tmp_path)]):
        with pytest.raises(SystemExit):
            ov.main(argv)


def test_main_screens_the_blends_members_on_a_smoke_panel(tmp_path, capsys) -> None:
    book = load_spec_from_file(
        ROOT / "research" / "specs" / "combined_features_book_h5.yaml", root=ROOT
    )
    path = wp.write(
        book.families[0].model,
        wp.projection_of(json.loads(MEMBER_199.read_text())),
        tmp_path / "smoke",
        names=20,
    )
    record, work = tmp_path / "record.json", tmp_path / "work"
    common = ["--smoke-panel", str(path), "--stride", "400", "--work-dir", str(work)]
    code = ov.main([*common, "--min-names", "10", "--json", str(record)])
    out = capsys.readouterr().out
    assert code == 0 and "measured share" not in out
    assert "with this member at 0.45:" in out and "peak resident memory" in out
    written = json.loads(record.read_text())
    assert written["held_spec"].endswith("combined_features_h5.yaml")
    assert [c["candidate"] for c in written["candidates"]] == [m.name for m in candidates()]
    assert all(c["sessions"] > 0 for c in written["candidates"])
    assert written["peak_rss_gib"] > 0.01 and "cgroup_peak_gib" in written
    peaks = written["stage_peaks_gib"]
    assert list(peaks) == ["residual_bars", "candidates", "held_members", "sessions"]
    assert 0 < peaks["residual_bars"] and list(peaks.values()) == sorted(peaks.values())
    assert written["sessions"]["first"] == "2009-11-27"
    assert list(work.iterdir()) == []  # the work directory was used and cleaned
    assert ov.main([*common, "--min-names", "10000", "--json", str(record)]) == 2
    empty = json.loads(record.read_text())["candidates"]
    assert all(c["sessions"] == 0 and c["spanned"]["mean"] is None for c in empty)


def test_the_snapshot_loader_gives_the_runner_a_read_only_database(family, monkeypatch) -> None:
    """The runner's loader refuses a total_return spec without a dsn (the distribution check)."""
    seen = []

    async def load_panel(spec, ctx):
        seen.append((ctx.dsn, ctx.snapshot))
        return "panel", "digest", "universe", None

    monkeypatch.setattr(ov.runner, "_load_panel", load_panel)
    assert asyncio.run(ov.load_snapshot(Path("s"), family, Path("."))) == ("panel", "digest")
    ((dsn, snapshot),) = seen
    assert snapshot == Path("s") and dsn.endswith("default_transaction_read_only=on")
