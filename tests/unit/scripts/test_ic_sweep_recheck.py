"""The post-IC determinism re-check (ledger 2026-11-27a): the sample rule, the refusals, and a
fixture record re-checked equal, and unequal on exactly a one-ulp change."""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import hashlib
import json
from datetime import UTC, datetime
from types import SimpleNamespace

import numpy as np
import pytest

from scripts.research.determinism import ic_sweep_recheck as rc
from services import ic_sweep_recorder as rec
from src.intelligence.measure.session_ic import session_rank_ic
from tests.unit.measure.conftest import SLOTS
from tests.unit.test_ic_sweep_recorder import _intraday

OOS = datetime(2025, 12, 24, 5, 15, tzinfo=UTC)
HORIZONS = (1, 5)


class _Ledger:
    def __init__(self):
        self.blocks: list[tuple] = []

    async def has_real_run(self, digest):
        return False

    async def record_sweep_block(self, request, cells):
        self.blocks.append((request, cells))
        return {name: "run" for name in cells}


def _session(k=7, width=2):
    rng = np.random.default_rng(11)
    n, m = 12, 40
    feats = rng.standard_normal((n, m, k))
    feats[3, :5, 1] = np.nan  # a column with holes: ranked on its own finite names
    targets = {h: 0.1 * h * feats[:, :, 0] + rng.standard_normal((n, m)) for h in HORIZONS}
    exists = np.ones((n, m), dtype=bool)
    grid = SimpleNamespace(
        timestamps=np.arange("2020-01-01", "2020-01-13", dtype="datetime64[D]").astype(
            "datetime64[ns]"
        ),
        valid_grid=lambda: exists,
    )
    ctx = SimpleNamespace(
        panels=[SimpleNamespace(bars_per_session=1)],
        grid=grid,
        present=exists,
        stack=lambda h: SimpleNamespace(targets=targets[h]),
    )
    names = [f"f{i}" for i in range(k)]
    return SimpleNamespace(
        ctx=ctx,
        names=names,
        run=SimpleNamespace(apr={rec._BLOCK_COLUMNS_KEY: width}, horizons=HORIZONS),
        fetch=lambda block: feats[:, :, [int(b[1:]) for b in block]],
    )


@pytest.fixture
def recorded(monkeypatch):
    """A fixture record through the recorder's own measure and record_blocks, read back as the
    ledger would hold it."""
    monkeypatch.setattr(rec, "panels_digest", lambda grid, panels: "p")
    session = _session()
    m = rec.measure(session, set(session.names), min_names=5)
    ledger = _Ledger()
    asyncio.run(
        rec.record_blocks(
            ledger,
            m,
            tf="1d",
            horizons=HORIZONS,
            min_names=5,
            oos_start=OOS,
            vintage="v",
            code_commit="c" * 40,
            declared_n_looks=2 * len(session.names) * len(HORIZONS),
            dry_run=False,
            earlier=(),
        )
    )
    return session, _read_back(ledger)


def _read_back(ledger):
    """The ledger's blocks as `read_recorded` would return them."""
    blocks = []
    for i, (request, cells) in enumerate(ledger.blocks):
        blob = json.loads(request.spec_blob)
        blocks.append(
            rc.RecordedBlock(
                horizon=blob["horizon"],
                direction=blob["direction"],
                spec_hash=request.spec_hash,
                blob=blob,
                code_commit=request.code_commit,
                run_group=f"group-{i}",
                cells={n: (s.sessions.copy(), s.values.copy()) for n, (s, _ev) in cells.items()},
            )
        )
    return blocks


def _run(session, blocks, k=2):
    return rc.recheck(rec, session, blocks, session.names, k, OOS, announce=lambda *_: None)


def test_the_sample_is_a_pure_function_of_the_run_group():
    a = rc.sample_blocks(15, "g1", 3)
    assert a == rc.sample_blocks(15, "g1", 3) and a == sorted(a) and len(set(a)) == 3
    assert any(rc.sample_blocks(15, f"g{i}", 3) != a for i in range(2, 12))
    assert rc.sample_blocks(4, "g", 4) == [0, 1, 2, 3]
    for k in (0, 16):
        with pytest.raises(ValueError):
            rc.sample_blocks(15, "g", k)


def test_a_fixture_record_rechecks_equal(recorded):
    session, blocks = recorded
    report = _run(
        session, blocks, k=3
    )  # every fetch block: 7 columns at width 2 are blocks of 2, 2 and 3
    assert report["ok"], report["mismatches"]
    assert report["cells_compared"] == 7 * len(HORIZONS) * 2
    assert report["sample"] == {"blocks": [0, 1, 2], "of": 3, "width": 2}


def test_one_ulp_in_one_stored_value_fails_that_cell_only(recorded):
    session, blocks = recorded
    target = next(b for b in blocks if b.horizon == 5 and b.direction == "short")
    days, values = target.cells["f2"]
    values[4] = np.nextafter(values[4], np.inf)
    report = _run(session, blocks, k=3)
    assert not report["ok"]
    assert [
        (c["feature"], c["horizon"], c["direction"], c["verdict"]) for c in report["mismatches"]
    ] == [("f2", 5, "short", "differs")]


def test_a_cell_on_one_side_only_is_a_mismatch(recorded):
    session, blocks = recorded
    target = next(b for b in blocks if b.horizon == 1 and b.direction == "long")
    del target.cells["f0"]
    report = _run(session, blocks, k=3)
    assert [(c["feature"], c["verdict"]) for c in report["mismatches"]] == [
        ("f0", "recomputed_only")
    ]


def test_a_panels_difference_fails_with_every_cell_equal(recorded, monkeypatch):
    session, blocks = recorded
    monkeypatch.setattr(rec, "panels_digest", lambda grid, panels: "other")
    report = _run(session, blocks, k=3)
    assert not report["ok"] and not report["mismatches"]


def test_recorded_blocks_must_agree_and_be_one_per_horizon_and_direction(recorded):
    session, blocks = recorded
    with pytest.raises(rc.Refusal, match="code_commit"):
        rc.recorded_identity([*blocks[:-1], rc.dataclasses.replace(blocks[-1], code_commit="x")])
    with pytest.raises(rc.Refusal, match="one per"):
        rc.recorded_identity(blocks[:-1])
    with pytest.raises(rc.Refusal, match="not in the admitted"):
        rc.recheck(rec, session, blocks, session.names[1:], 2, OOS, announce=lambda *_: None)


def test_an_admitted_column_the_record_lacks_is_refused(recorded):
    session, blocks = recorded
    trimmed = [
        rc.dataclasses.replace(
            b,
            blob={**b.blob, "feature_names": [n for n in b.blob["feature_names"] if n != "f6"]},
            cells={n: v for n, v in b.cells.items() if n != "f6"},
        )
        for b in blocks
    ]
    with pytest.raises(rc.Refusal, match="not recorded"):
        rc.recheck(rec, session, trimmed, session.names, 2, OOS, announce=lambda *_: None)


def _with_unmeasurable_column(session):
    """The session plus one admitted column the recorder could not measure (all NaN)."""
    nan = np.full(session.fetch(["f0"]).shape[:2] + (1,), np.nan)

    def fetch(block):
        return np.concatenate([nan if b == "f7" else session.fetch([b]) for b in block], axis=2)

    return SimpleNamespace(**{**vars(session), "names": [*session.names, "f7"], "fetch": fetch})


def test_an_unmeasurable_admitted_column_is_accepted_only_at_the_recorded_count(recorded):
    session, blocks = recorded
    wider = _with_unmeasurable_column(session)
    recheck = lambda count: rc.recheck(  # noqa: E731
        rec, wider, blocks, wider.names, 4, OOS, announce=lambda *_: None, admitted_count=count
    )
    report = recheck(len(session.names) + 1)
    assert report["ok"], report["mismatches"]
    with pytest.raises(rc.Refusal, match="not recorded"):
        recheck(None)  # the strict default
    with pytest.raises(rc.Refusal, match="not recorded"):
        recheck(len(session.names) + 2)  # a real added column: the count differs


def test_an_unrecorded_column_that_measures_today_fails_even_outside_the_sample(recorded):
    session, blocks = recorded
    wider = _with_unmeasurable_column(session)
    rng = np.random.default_rng(5)
    live = rng.standard_normal(session.fetch(["f0"]).shape[:2] + (1,))
    plain = wider.fetch
    wider.fetch = lambda block: np.where(
        np.array([b == "f7" for b in block])[None, None, :], live, plain(block)
    )
    report = rc.recheck(
        rec, wider, blocks, wider.names, 1, OOS, announce=lambda *_: None, admitted_count=8
    )
    assert not report["ok"]
    assert {(c["feature"], c["verdict"]) for c in report["mismatches"]} == {
        ("f7", "recomputed_only")
    }


def test_the_reference_run_group_is_the_first_horizons_long_block(recorded):
    _session_, blocks = recorded
    ref = next(b for b in blocks if b.horizon == 1 and b.direction == "long")
    assert rc.recorded_identity(blocks)["run_group"] == ref.run_group


def test_a_module_outside_the_worktree_is_refused(tmp_path):
    rc.require_inside([SimpleNamespace(__name__="m", __file__=str(tmp_path / "a.py"))], tmp_path)
    with pytest.raises(rc.Refusal, match="outside"):
        rc.require_inside([rec], tmp_path)


def test_a_column_inside_its_block_equals_the_whole_grid_at_any_width():
    # documents the block rule's premise on the fixture; the re-check does not rely on it
    session = _session()
    feats = session.fetch(session.names)
    exists = session.ctx.present
    whole = session_rank_ic(feats, session.ctx.stack(1).targets, exists, min_names=5)
    for width in (1, 3):
        for block in rec.feature_blocks(session.names, width):
            got = session_rank_ic(
                session.fetch(block), session.ctx.stack(1).targets, exists, min_names=5
            )
            cols = [int(b[1:]) for b in block]
            np.testing.assert_array_equal(got, whole[:, cols])


def test_an_unexpected_error_exits_3_never_1(monkeypatch, capsys):
    monkeypatch.setattr(rc, "main", lambda: (_ for _ in ()).throw(RuntimeError("db down")))
    assert rc._entry() == 3
    assert "db down" in capsys.readouterr().err


# --- 1d output unchanged by --tf ---------------------------------------------------------------

# sha256 of the 1d report (compute_seconds dropped) on the `recorded` fixture, computed with the
# script as it was at a2d362cae, before --tf: the 1d path must stay byte for byte what it was.
_GOLDEN_1D = {
    1: "45054ca4b11d5c46b20777d3e70efd18427fd16617a0aee7bbc5ae7f215f5b5c",
    2: "7c53395325262efbd90ddf8db507380fa25056e6bd35b672c846f2218feeac78",
    3: "870e004f6d2fe179b786118493c9fb80fd981a0c827671bc046cb09951bd78f9",
}


def _digest(report):
    body = {k: v for k, v in report.items() if k != "compute_seconds"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()


@pytest.mark.parametrize("k", sorted(_GOLDEN_1D))
def test_the_1d_report_is_byte_identical_to_the_pre_tf_script(recorded, k):
    session, blocks = recorded
    rc.require_tf(blocks, "1d", None)
    assert _digest(_run(session, blocks, k=k)) == _GOLDEN_1D[k]


# --- the intraday path ------------------------------------------------------------------------

FRACTION = 0.2
_INTRADAY_OOS = datetime(2027, 1, 5, tzinfo=UTC)


def _intraday_session(tf, feats_override=None, block=2):
    session, feats, *_rest = _intraday(time_chunk_rows=3 * SLOTS, block=block)
    session.run.tf = tf
    if feats_override is not None:
        source = feats_override(feats.copy())
        session.fetch_rows = lambda cols, a, b: source[a:b][:, :, [int(c[1:]) for c in cols]]
    return session


def _record_intraday(tf, fraction=FRACTION, block=2):
    session = _intraday_session(tf, block=block)
    m = rec.measure_chunked(session, set(session.names), 5, fraction)
    ledger = _Ledger()
    asyncio.run(
        rec.record_blocks(
            ledger,
            m,
            tf=tf,
            horizons=session.run.horizons,
            min_names=5,
            oos_start=_INTRADAY_OOS,
            vintage="v",
            code_commit="c" * 40,
            declared_n_looks=sum(
                len(rec.measured_cells(m, h, direction=d, oos_start=_INTRADAY_OOS)[0])
                for h in session.run.horizons
                for d in rec.DIRECTIONS
            ),
            dry_run=False,
            earlier=(),
            min_bar_fraction=fraction,
        )
    )
    return _read_back(ledger)


def _run_intraday(session, blocks, k=2, fraction=FRACTION):
    return rc.recheck_intraday(
        rec, session, blocks, session.names, k, _INTRADAY_OOS, fraction, announce=lambda *_: None
    )


@pytest.mark.parametrize("tf", rc.INTRADAY_TFS)
def test_an_intraday_record_rechecks_equal_on_every_cell(tf):
    blocks = _record_intraday(tf)
    rc.require_tf(blocks, tf, FRACTION)
    report = _run_intraday(_intraday_session(tf), blocks, k=2)
    assert report["ok"], report["mismatches"]
    assert report["identity"]["tf"] == tf
    assert report["sample"] == {"blocks": [0, 1], "of": 2, "width": 2}
    assert report["cells_compared"] == 4 * 2 * 2  # columns x horizons x directions
    assert any(b.cells for b in blocks)  # the fixture records real series, not only gaps


def test_an_intraday_recheck_recomputes_from_features_never_the_stored_series():
    """A changed feature column moves only that column's cells: the recheck reads features."""
    blocks = _record_intraday("15m")

    def nudge(feats):
        feats[:, :, 3] = -feats[:, :, 3]  # reversed ranks: the column's IC flips sign
        return feats

    report = _run_intraday(_intraday_session("15m", nudge), blocks, k=2)
    assert not report["ok"]
    assert {c["feature"] for c in report["mismatches"]} == {"f3"}


def test_one_ulp_in_one_stored_intraday_value_fails_that_cell_only():
    blocks = _record_intraday("5m")
    target = next(b for b in blocks if b.horizon == 3 and b.direction == "long" and "f1" in b.cells)
    _days, values = target.cells["f1"]
    i = int(np.flatnonzero(np.isfinite(values))[0])
    values[i] = np.nextafter(values[i], np.inf)
    report = _run_intraday(_intraday_session("5m"), blocks, k=2)
    assert [
        (c["feature"], c["horizon"], c["direction"], c["verdict"]) for c in report["mismatches"]
    ] == [("f1", 3, "long", "differs")]


def _group_sampling(picks, n_blocks=3):
    """A run_group whose sample of len(picks) of n_blocks blocks is exactly `picks`."""
    return next(
        g for i in range(1000) if rc.sample_blocks(n_blocks, g := f"g{i}", len(picks)) == picks
    )


def _regrouped(blocks, group):
    return [rc.dataclasses.replace(b, run_group=group) for b in blocks]


@pytest.mark.parametrize("picks", [[2], [0, 2], [1, 2]])
def test_a_partial_intraday_sample_rechecks_equal_and_compares_only_its_columns(picks):
    # width 1 over f0..f3: blocks [f0], [f1], [f2, f3] (the trailing one-name block merges)
    blocks = _regrouped(_record_intraday("1h", block=1), _group_sampling(picks))
    report = _run_intraday(_intraday_session("1h", block=1), blocks, k=len(picks))
    assert report["ok"], report["mismatches"]
    assert report["sample"] == {"blocks": picks, "of": 3, "width": 1}
    want = {"f0": 0, "f1": 1, "f2": 2, "f3": 2}
    assert {c["feature"] for c in report["cells"]} == {f for f, b in want.items() if b in picks}
    assert all(want[c["feature"]] == c["block"] for c in report["cells"])


def test_a_sample_that_would_not_re_split_into_itself_is_refused():
    # [f0] and [f1] at width 1 re-split as one merged block: their columns would rank together
    blocks = _regrouped(_record_intraday("1h", block=1), _group_sampling([0, 1]))
    with pytest.raises(rc.Refusal, match="re-split"):
        _run_intraday(_intraday_session("1h", block=1), blocks, k=2)


def test_a_tf_or_floor_mismatch_is_refused_before_compute(recorded):
    _session_, daily = recorded
    intraday = _record_intraday("1h")
    with pytest.raises(rc.Refusal, match="not the requested 15m"):
        rc.require_tf(intraday, "15m", FRACTION)
    with pytest.raises(rc.Refusal, match="not the requested 1h"):
        rc.require_tf(daily, "1h", FRACTION)  # a 1d record never rechecked as intraday
    with pytest.raises(rc.Refusal, match="not the requested 1d"):
        rc.require_tf(intraday, "1d", None)
    with pytest.raises(rc.Refusal, match="is not APR's 0.25"):
        rc.require_tf(intraday, "1h", 0.25)
    with pytest.raises(rc.Refusal, match="carries an intraday floor"):
        rc.require_tf(
            [rc.dataclasses.replace(b, blob={**b.blob, "min_bar_fraction": 0.2}) for b in daily],
            "1d",
            None,
        )


# --- main(): the --tf wiring -----------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class _Run:
    apr: dict
    horizons: tuple
    time_chunk_rows: int
    tf: str


@dataclasses.dataclass(frozen=True)
class _Session:
    ctx: object
    names: list
    run: _Run
    fetch_rows: object
    fetch: object = None


def _patch_main(monkeypatch, session, blocks, apr, seen):
    """main()'s database, worktree and session edges, fed from fixtures."""
    # `recorded` keeps the golden 05:15Z identity; a record main() accepts today holds what the
    # recorder's parse_oos returns for that key.
    raw = apr[rec._OOS_START_KEY]
    for block in blocks:
        if block.blob["oos_start"] == raw:
            block.blob["oos_start"] = rec.format_iso_ts(rec.parse_oos(raw))

    def read(conn, commit, prefix, tf_arg="1d"):
        seen["read"] = (prefix, tf_arg)
        return blocks

    @contextlib.contextmanager
    def conn_cm(dsn):
        yield SimpleNamespace(autocommit=False)

    class Runner:
        def __init__(self, *_a):
            pass

        @contextlib.contextmanager
        def open_tf(self, apr_arg, tf_arg, oos_arg):
            seen["open"] = (tf_arg, rec.MIN_BAR_FRACTION_KEY in apr_arg)
            yield session

    monkeypatch.setattr(rc, "require_inside", lambda *_a: None)
    monkeypatch.setattr(rc, "_require_worktree_at", lambda *_a: None)
    monkeypatch.setattr(rc, "read_recorded", read)
    monkeypatch.setattr(rec, "Settings", lambda: SimpleNamespace(database_url="postgresql://x"))
    monkeypatch.setattr(rec, "short_lived_conn", conn_cm)
    monkeypatch.setattr(
        rec, "load_config_service_sync", lambda _c: SimpleNamespace(get_sync=apr.get)
    )
    monkeypatch.setattr(rec, "_concept_names", lambda _c: set(session.names))
    monkeypatch.setattr(rec, "IcMeasure", Runner)
    monkeypatch.setattr(rec, "apr_keys_read", lambda _tf: ())


@pytest.mark.parametrize("tf", rc.TFS)
def test_main_reads_and_opens_the_requested_tf_only(tf, recorded, monkeypatch, tmp_path):
    seen = {}
    if tf == "1d":
        base, blocks = recorded
        session = _Session(
            base.ctx, base.names, _Run(base.run.apr, HORIZONS, 0, tf), None, base.fetch
        )
        oos, apr_extra = OOS, {}
    else:
        blocks = _record_intraday(tf)
        base = _intraday_session(tf)
        r = base.run
        session = _Session(
            base.ctx, base.names, _Run(r.apr, r.horizons, r.time_chunk_rows, tf), base.fetch_rows
        )
        oos, apr_extra = _INTRADAY_OOS, {rec.MIN_BAR_FRACTION_KEY: FRACTION}
    apr = {rec._OOS_START_KEY: rec.format_iso_ts(oos), rec._VINTAGE_KEY: "v", rec.MIN_NAMES_KEY: 5}
    apr |= apr_extra

    _patch_main(monkeypatch, session, blocks, apr, seen)
    monkeypatch.setattr(rc, "admitted_names", lambda _rec, names, _c: list(names))
    out = tmp_path / "r.json"
    argv = [
        "--worktree",
        str(tmp_path),
        "--code-commit",
        "c" * 40,
        "--blocks",
        "2",
        "--out",
        str(out),
    ]
    if tf != "1d":
        argv += ["--tf", tf]
    assert rc.main(argv) == 0
    assert seen["read"][1] == tf and seen["open"] == (tf, tf != "1d")
    report = json.loads(out.read_text())
    assert report["identity"]["tf"] == tf and report["ok"]
    assert ("min_bar_fraction" in report) == (tf != "1d")
    if tf != "1d":  # an intraday run whose APR lacks the floor is refused, never defaulted
        del apr[rec.MIN_BAR_FRACTION_KEY]
        assert rc.main(argv) == 2


# --- --features: a recheck of an increment record (todo 771) -----------------------------------

_SUBSET = ("f1", "f4", "f5")


def _record_subset(session, names):
    """The recorder's --features record: the same session, measured over `names` only."""
    m = rec.measure(session, set(names), min_names=5)
    ledger = _Ledger()
    asyncio.run(
        rec.record_blocks(
            ledger,
            m,
            tf="1d",
            horizons=HORIZONS,
            min_names=5,
            oos_start=OOS,
            vintage="v",
            code_commit="c" * 40,
            declared_n_looks=2 * len(names) * len(HORIZONS),
            dry_run=False,
            earlier=(),
        )
    )
    return _read_back(ledger)


def _main_on_increment(recorded, monkeypatch, tmp_path, *extra):
    """main() where the recorded commit holds a full record and an increment of `_SUBSET`."""
    base, full = recorded
    session = _Session(
        base.ctx, base.names, _Run(base.run.apr, HORIZONS, 0, "1d"), None, base.fetch
    )
    apr = {rec._OOS_START_KEY: rec.format_iso_ts(OOS), rec._VINTAGE_KEY: "v", rec.MIN_NAMES_KEY: 5}
    _patch_main(monkeypatch, session, [*full, *_record_subset(base, _SUBSET)], apr, {})
    out = tmp_path / "r.json"
    argv = ["--worktree", str(tmp_path), "--code-commit", "c" * 40, "--blocks", "1"]
    return rc.main([*argv, "--out", str(out), *extra]), out


def test_features_rechecks_the_increment_beside_another_record_at_the_commit(
    recorded, monkeypatch, tmp_path
):
    code, out = _main_on_increment(recorded, monkeypatch, tmp_path, "--features", "f1,f4,f5")
    report = json.loads(out.read_text())
    assert code == 0 and report["ok"], report["mismatches"]
    assert report["features"] == sorted(_SUBSET)
    stored = len(_SUBSET) * len(HORIZONS) * 2
    assert report["recorded_cells"] == report["recorded_cells_compared"] == stored
    assert {c["feature"] for c in report["cells"]} == set(_SUBSET)
    assert report["cells_compared"] == len(_SUBSET) * len(HORIZONS) * 2


def test_features_with_the_features_digest_keeps_both_report_keys(recorded, monkeypatch, tmp_path):
    code, out = _main_on_increment(
        recorded, monkeypatch, tmp_path, "--features", "f1,f4,f5", "--features-digest"
    )
    report = json.loads(out.read_text())
    assert code == 0 and report["ok"], report["mismatches"]
    assert report["features"] == sorted(_SUBSET)
    digest = report["features_digest"]
    assert digest["recorded"] and digest["recorded"] == digest["recomputed"]


def test_without_features_two_records_at_one_commit_refuse(recorded, monkeypatch, tmp_path, capsys):
    code, out = _main_on_increment(recorded, monkeypatch, tmp_path)
    assert code == 2 and not out.exists()
    assert "one per (horizon, direction)" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("features", "message"),
    [
        ("f1,f4,f5,nope", "no feature concept row"),
        ("f1,f4", "no recorded block lies within --features"),
    ],
)
def test_a_features_list_that_does_not_fit_the_record_refuses(
    recorded, monkeypatch, tmp_path, capsys, features, message
):
    code, out = _main_on_increment(recorded, monkeypatch, tmp_path, "--features", features)
    assert code == 2 and not out.exists()
    assert message in capsys.readouterr().err


def _wider_intraday(tf, extra):
    """The recorded intraday session plus one admitted column `f4` whose values come from `extra`."""
    session = _intraday_session(tf)
    narrow = session.fetch_rows
    session.names = [*session.names, "f4"]

    def fetch_rows(cols, a, b):
        base = narrow([c for c in cols if c != "f4"], a, b)
        if "f4" not in cols:
            return base
        shape = base.shape[:2] + (1,)
        return np.concatenate([base, extra(shape)], axis=2)

    session.fetch_rows = fetch_rows
    return session


@pytest.mark.parametrize("tf", ["1h", "5m"])
def test_an_unrecorded_intraday_column_is_accepted_only_at_the_recorded_count_and_only_if_it_measures_nothing(
    tf,
):
    blocks = _record_intraday(tf)
    recorded_count = len(_intraday_session(tf).names)
    wider = _wider_intraday(tf, lambda shape: np.ones(shape))  # constant: cannot be ranked
    run = lambda count, session=wider: rc.recheck_intraday(  # noqa: E731
        rec,
        session,
        blocks,
        session.names,
        2,
        _INTRADAY_OOS,
        FRACTION,
        announce=lambda *_: None,
        admitted_count=count,
    )
    assert run(recorded_count + 1)["ok"]
    with pytest.raises(rc.Refusal, match="not recorded"):
        run(None)  # the strict default
    live = _wider_intraday(tf, lambda shape: np.random.default_rng(7).standard_normal(shape))
    report = run(recorded_count + 1, live)
    assert not report["ok"]
    assert {(c["feature"], c["verdict"]) for c in report["mismatches"]} == {
        ("f4", "recomputed_only")
    }


@pytest.mark.parametrize("tf", ["1h", "5m"])
def test_an_unrecorded_intraday_column_outside_the_sample_is_still_recomputed(tf, monkeypatch):
    # k=1 with the sample pinned to block 0 (f1, f2): f4 sits in block 1, so only the extra
    # recompute of the unrecorded columns can see that it now measures.
    blocks = _record_intraday(tf)
    recorded_count = len(_intraday_session(tf).names)
    monkeypatch.setattr(rc, "sample_blocks", lambda n_blocks, run_group, k: [0])
    live = _wider_intraday(tf, lambda shape: np.random.default_rng(7).standard_normal(shape))
    report = rc.recheck_intraday(
        rec,
        live,
        blocks,
        live.names,
        1,
        _INTRADAY_OOS,
        FRACTION,
        announce=lambda *_: None,
        admitted_count=recorded_count + 1,
    )
    assert report["sample"]["blocks"] == [0]
    assert not report["ok"]
    assert {(c["block"], c["feature"], c["verdict"]) for c in report["mismatches"]} == {
        ("added", "f4", "recomputed_only")
    }


def test_an_intraday_panels_difference_fails_with_every_cell_equal(monkeypatch):
    blocks = _record_intraday("1h")
    session = _intraday_session("1h")
    monkeypatch.setattr(rec, "panels_digest", lambda *_a, **_k: "0" * 64)
    report = _run_intraday(session, blocks)
    assert not report["ok"]
    assert not report["mismatches"]
    assert report["panels"]["recomputed"] != report["panels"]["recorded"]


# --- the replay at a later head (todo 746) ----------------------------------------------------


def _git(path, *args):
    import subprocess

    return subprocess.run(
        ["git", "-C", str(path), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def _repo(tmp_path):
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "t@t")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / "a").write_text("1")
    _git(tmp_path, "add", "a")
    _git(tmp_path, "commit", "-qm", "one")
    first = _git(tmp_path, "rev-parse", "HEAD")
    (tmp_path / "a").write_text("2")
    _git(tmp_path, "commit", "-qam", "two")
    return first, _git(tmp_path, "rev-parse", "HEAD")


def test_replay_head_accepts_a_descendant_and_refuses_the_rest(tmp_path):
    first, second = _repo(tmp_path)
    rc._require_worktree_at(tmp_path, second)  # exact: as before
    with pytest.raises(rc.Refusal, match="not at the recorded commit"):
        rc._require_worktree_at(tmp_path, first)
    rc._require_worktree_at(tmp_path, first, replay_head=True)  # an ancestor of HEAD
    _git(tmp_path, "checkout", "-q", first)
    with pytest.raises(rc.Refusal, match="not an ancestor"):
        rc._require_worktree_at(tmp_path, second, replay_head=True)  # HEAD is older


def test_replay_head_refuses_a_dirty_tree_and_an_unknown_commit(tmp_path):
    first, second = _repo(tmp_path)
    (tmp_path / "a").write_text("dirty")
    with pytest.raises(rc.Refusal, match="tracked changes"):
        rc._require_worktree_at(tmp_path, first, replay_head=True)
    _git(tmp_path, "checkout", "-q", "--", "a")
    with pytest.raises(rc.Refusal, match="cannot judge ancestry"):
        rc._require_worktree_at(tmp_path, "f" * 40, replay_head=True)


def test_modules_outside_checks_every_src_and_services_module(tmp_path):
    inside = SimpleNamespace(__file__=str(tmp_path / "src" / "x.py"))
    outside = SimpleNamespace(__file__="/elsewhere/services/y.py")
    namespace = SimpleNamespace(__file__=None)
    other = SimpleNamespace(__file__="/elsewhere/numpy.py")
    found = rc.modules_outside(
        tmp_path,
        {"src.x": inside, "services.y": outside, "src.ns": namespace, "numpy": other},
    )
    assert found == ["services.y (/elsewhere/services/y.py)"]


def test_an_exclusion_may_only_remove_an_admitted_column_the_record_lacks():
    names = ["a", "b", "c", "d"]
    assert rc.apply_exclusions(names, ["d", "b"], {"a", "c"}) == ["a", "c"]
    with pytest.raises(rc.Refusal, match="not among the admitted"):
        rc.apply_exclusions(names, ["z"], {"a"})
    with pytest.raises(rc.Refusal, match="the record holds"):
        rc.apply_exclusions(names, ["a"], {"a", "c"})


def test_the_features_digest_is_recomputed_and_a_changed_column_fails(recorded, monkeypatch):
    session, blocks = recorded
    ok = rc.recheck(
        rec, session, blocks, session.names, 1, OOS, announce=lambda *_: None, check_features=True
    )
    assert ok["ok"] and ok["features_digest"]["recorded"] == ok["features_digest"]["recomputed"]
    real_fetch = session.fetch

    def drifted(block):
        grid = np.array(real_fetch(block))
        if "f6" in block:
            grid[0, 0, block.index("f6")] += 1e-9
        return grid

    drift = (
        dataclasses.replace(session, fetch=drifted) if dataclasses.is_dataclass(session) else None
    )
    if drift is None:
        session.fetch = drifted
        drift = session
    bad = rc.recheck(
        rec, drift, blocks, session.names, 1, OOS, announce=lambda *_: None, check_features=True
    )
    assert (
        not bad["ok"] and bad["features_digest"]["recorded"] != bad["features_digest"]["recomputed"]
    )


def test_replay_head_flags_are_refused_without_replay_head_and_features_on_intraday(capsys):
    with pytest.raises(SystemExit):
        rc.main(["--worktree", ".", "--code-commit", "c", "--exclude-anchored"])
    assert "need --replay-head" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        rc.main(["--worktree", ".", "--code-commit", "c", "--tf", "5m", "--features-digest"])
    assert "1d only" in capsys.readouterr().err
