"""The book rehearsal (design 2026-12-24, parts 1 to 3): it runs the real `run_book` in real mode,
changes behaviour only through one pinned substitution list, lets no real return reach a statistic,
and fails on each defect that reached the 442 book after its batteries had certified the code.

The run here is a small ridge_multi book on a generated panel, with S0, the provenance gate and the
pre-ledger reads replaced by the test: everything from the admission to S8 is the runner's own.
"""

from __future__ import annotations

import asyncio
import dataclasses
import datetime as dt
import json
from types import SimpleNamespace

import numpy as np
import pytest
from threadpoolctl import threadpool_limits

from scripts.research import rehearse_book as rb
from scripts.research import run_spec
from scripts.research import write_book_smoke_panel as wp
from src.intelligence.research import null_battery_combined_features as nb
from src.intelligence.research import panel as panel_mod
from src.intelligence.research import recipe as recipe_mod
from src.intelligence.research import runner, snapshot
from src.intelligence.research.ledger import LedgerRefusal, PinnedRun, jsonable
from src.intelligence.research.spec import (
    LoadedSpec,
    PowerSpec,
    TargetWindow,
    load_spec_from_file,
)
from src.intelligence.statistics.feature_coverage import SymbolCounts
from tests.unit.research.test_run_spec_book import _real_ctx
from tests.unit.research.test_runner_feature_spec import BLOCK, CONFIG
from tests.unit.research.test_runner_ridge_multi import _book, _combiner
from tests.unit.research.test_write_book_smoke_panel import NAMES, family  # noqa: F401

REPO = rb.ROOT
BOOK_442 = "research/specs/combined_features_book_h5.yaml"


@pytest.fixture
def loaded(family) -> LoadedSpec:  # noqa: F811 - the fixture
    power = PowerSpec(
        planted_rank_ic=0.02,
        participation_ratio=60.0,
        n_common_factors=10,
        plant_lags_sessions=40,
        replicates=100,
        seed=6_442_000,
        calibration_panels=1,
        calibration_seed=6_443_000,
        calibration_tolerance=0.01,
        signal_share=0.5,
    )
    # the battery certifies min_members 100; four members need a floor they can reach
    window = TargetWindow(**nb.TARGET_WINDOW, max_late_exit_share=1.0, max_unpriced_share=1.0)
    family = family.model_copy(
        update={"panel": family.panel.model_copy(update={"target_window": window})}
    )
    book = _book(family, combiner=_combiner(min_members=2)).model_copy(update={"power": power})
    fam = LoadedSpec("f.yaml", family, "", "f" * 64, "0" * 40)
    return LoadedSpec("b.yaml", book, "", "b" * 64, "0" * 40, families=(fam,))


class MemoryLedger:
    """A ledger in memory, holding what the scratch database would."""

    def __init__(self) -> None:
        self.request = None
        self.run: PinnedRun | None = None

    async def start_runs(self, request, identities, run_concepts):
        self.request = request
        return {name: "run-0" for name in run_concepts}

    async def finish_run(
        self, run_id, *, status, snapshot_hash, evidence, series=None, universe_hash=None
    ):
        evidence = json.loads(json.dumps(jsonable(evidence), allow_nan=False))
        self.run = PinnedRun(run_id, "book_test", status, "b" * 64, "v", evidence, series)

    async def pinned_run(self, run_id):
        return self.run


def _split_first(panel):
    """The panel total_return makes when it splits the first name halfway: the name's column ends
    there and `<name>~1` starts, both read from the one S0 column of the name."""
    half, name = len(panel.timestamps) // 2, f"{panel.symbols[0]}~1"

    def cut(values):
        if values is None:
            return None
        tail = values[:, :1].copy()
        tail[:half] = np.nan
        out = np.hstack([values, tail])
        out[half:, 0] = np.nan
        return out

    fields = {
        f: cut(getattr(panel, f))
        for f in ("open", "close", "volume", "high", "low", "window_price")
    }
    splits = [[name, str(panel.timestamps[half])[:10]]]
    manifest = panel.manifest | {"total_return": {"splits": splits}}
    return dataclasses.replace(panel, symbols=(*panel.symbols, name), manifest=manifest, **fields)


@pytest.fixture
def rehearse_once(loaded, monkeypatch, tmp_path):
    """rehearse_once(price seed) -> (step, ledger): the narrow run on one set of prices. Masks and
    member arrays never change with the seed."""
    fam = loaded.families[0].model
    panel, arrays = wp.build(fam, BLOCK["projection"], names=NAMES)
    # the certified settings, at this book's own reachable member floor
    config = rb.certificate.ridge_multi_config
    monkeypatch.setattr(
        rb.certificate, "ridge_multi_config", lambda battery: config(battery) | {"min_members": 2}
    )

    async def gate(loaded_, ctx):
        return tmp_path, "c" * 40

    async def preflight(spec, ctx):
        return {"1d": CONFIG}

    async def shape(spec, ctx, memories):
        n, m = len(panel.timestamps), len(panel.symbols)
        return n, m, {"universe": m, "chunk": 100, "column_block": 16}

    monkeypatch.setattr(runner, "_gate", gate)
    monkeypatch.setattr(runner, "preflight_member_memory", preflight)
    monkeypatch.setattr(runner, "_preflight_book_shape", shape)
    monkeypatch.setattr(runner, "mem_available_bytes", lambda: 2**50)

    def go(seed: int = 0, ledger=None, split=False):
        rng = np.random.default_rng(seed)
        returns = rng.normal(0, 0.01, panel.close.shape)
        close = 50 * np.exp(np.cumsum(returns, axis=0))
        priced = dataclasses.replace(
            panel,
            close=np.where(np.isfinite(panel.close), close, np.nan),
            open=np.where(np.isfinite(panel.open), close * np.exp(-0.4 * returns), np.nan),
        )
        priced = dataclasses.replace(
            priced,
            window_price=priced.close,
            manifest={**priced.manifest, "target_window": fam.panel.target_window.model_dump()},
        )
        path = panel_mod.save(priced, tmp_path / f"panel{seed}", arrays)
        sources = runner.InputSources(path, tuple(priced.symbols), {})

        async def load(spec, ctx):
            analysis = _split_first(priced) if split else priced
            return runner._attach_sources(analysis, sources), "d" * 64, "e" * 64, None

        monkeypatch.setattr(runner, "_load_panel", load)
        ledger = ledger or MemoryLedger()
        ctx = runner.RunContext(
            root=tmp_path,
            budget=runner.BudgetConfig("v", 1, 0.05),
            ledger=ledger,
            dsn="unused",
            member_store_dir=tmp_path,
            mem_floor_gib=1e6,
            term_structure_min_band_shifts=1,
        )
        with threadpool_limits(1):
            step = asyncio.run(rb.run_step(loaded, ctx, list(priced.symbols)))
        return step, ledger

    return go


# --- the leak ---------------------------------------------------------------------------------

# What may differ between two sets of prices: the raw-return static sizes (recorded pass or fail
# only), the wall clock, and the hashes. The segment table is off in these runs (it buckets noise
# P&L by real close and volume).
_MAY_DIFFER = ("static_sizes", "hashes")


def _statistics(ledger: MemoryLedger) -> bytes:
    evidence = {k: v for k, v in ledger.run.evidence.items() if k not in _MAY_DIFFER}
    evidence["power"] = {k: v for k, v in evidence["power"].items() if k != "seconds"}
    series = ledger.run.series
    arrays = (series.sessions, series.values, series.influence_sessions, series.influence)
    return json.dumps(evidence, sort_keys=True).encode() + b"".join(a.tobytes() for a in arrays)


def test_no_real_return_reaches_a_statistic(rehearse_once) -> None:
    (one, first), (two, second) = rehearse_once(1), rehearse_once(2)
    assert one.failures == two.failures == []
    assert {"decision", "power", "shift_null", "diagnostics"} <= set(first.run.evidence)
    assert "term_structure" in json.dumps(first.run.evidence)
    assert _statistics(first) == _statistics(second)
    # and what the tool reports holds no statistic, noise or not
    text, decision = json.dumps(one.info), first.run.evidence["decision"]
    assert repr(decision["t"]) not in text and repr(decision["p"]) not in text
    assert one.info["power"] == [
        {"replicates": rb.POWER_REPLICATES, "forced": True, "declared_replicates": 100}
    ]


def test_the_leak_test_sees_a_real_bar_residual(rehearse_once, monkeypatch) -> None:
    noise = rb.noise_residuals
    monkeypatch.setattr(
        rb, "noise_residuals", lambda real: dataclasses.replace(noise(real), bar=real.bar)
    )
    assert _statistics(rehearse_once(1)[1]) != _statistics(rehearse_once(2)[1])


def test_the_noise_keeps_each_mask_and_reads_no_value() -> None:
    rng = np.random.default_rng(0)
    bar, fwd = rng.normal(size=(2, 50, 8))
    bar[:5], fwd[-6:] = np.nan, np.nan
    noise = rb.noise_residuals(runner.Residuals(bar=bar, fwd=fwd))
    again = rb.noise_residuals(runner.Residuals(bar=bar * 7, fwd=fwd - 3))
    for name, real in (("bar", bar), ("fwd", fwd)):
        np.testing.assert_array_equal(np.isfinite(getattr(noise, name)), np.isfinite(real))
        np.testing.assert_array_equal(getattr(noise, name), getattr(again, name))
    both = np.isfinite(noise.bar) & np.isfinite(noise.fwd)
    assert abs(np.corrcoef(noise.bar[both], noise.fwd[both])[0, 1]) < 0.3


# --- the substitution list --------------------------------------------------------------------


def test_the_substitution_list_is_pinned() -> None:
    """Adding an entry is a reviewed change: each one is a place the rehearsal is not the run."""
    assert {(s.name, tuple(sorted(s.steps))) for s in rb.SUBSTITUTIONS} == {
        ("runner.compute_residuals", ("narrow",)),
        ("runner.static_gate", ("narrow",)),
        ("runner.static_precondition", ("narrow",)),
        ("certificate.admission_refusal", ("narrow",)),
        ("power.estimate_power", ("narrow",)),
        ("runner._universe", ("narrow",)),
        ("snapshot._coverage", ("full", "narrow")),
        ("select_books._load", ("read",)),
        ("select_books.run_stepm", ("read",)),
    }


def test_substitutions_replace_exactly_the_list_and_are_undone() -> None:
    before = {s.name: getattr(s.module, s.attribute) for s in rb.SUBSTITUTIONS}
    make = {s.name: (lambda: None) for s in rb.SUBSTITUTIONS if "narrow" in s.steps}
    with pytest.raises(RuntimeError, match="boom"):
        with rb.substituted("narrow", make):
            for s in rb.SUBSTITUTIONS:
                assert (getattr(s.module, s.attribute) is make.get(s.name)) == (s.name in make)
            raise RuntimeError("boom")
    assert before == {s.name: getattr(s.module, s.attribute) for s in rb.SUBSTITUTIONS}
    with pytest.raises(ValueError, match="substitutions"):
        with rb.substituted("narrow", make | {"runner._vol": lambda: None}):
            pass
    with pytest.raises(ValueError, match="substitutions"):
        with rb.substituted("full", {}):
            pass


def test_a_book_off_the_batterys_settings_is_still_refused(rehearse_once, monkeypatch) -> None:
    config = rb.certificate.ridge_multi_config
    monkeypatch.setattr(
        rb.certificate, "ridge_multi_config", lambda b: config(b) | {"window_sessions": 126}
    )
    with pytest.raises(runner.RunRefused, match="ridge settings"):
        rehearse_once(1)


# --- the planted defects ----------------------------------------------------------------------


def _book_442() -> LoadedSpec:
    return load_spec_from_file(REPO / BOOK_442, root=REPO)


class _VocabularyConn:
    """The live database's vocabulary read, without the codes named in `missing`."""

    def __init__(self, missing=()) -> None:
        self.missing = missing

    async def fetch(self, sql, *args):
        assert "controlled_vocabulary" in sql
        codes = [
            ("research_combiner", "ridge_multi"),
            ("research_construction_rule", "rank_vol_neutral"),
            ("research_timeframe", "1d"),
        ]
        return [{"namespace": n, "code": c} for n, c in codes if c not in self.missing]

    async def close(self) -> None:
        pass


@pytest.fixture
def live(monkeypatch):
    def use(missing=()):
        async def connect(dsn):
            return _VocabularyConn(missing)

        monkeypatch.setattr(rb, "connect_with_codecs", connect)

    use()
    return use


def _records(loaded: LoadedSpec) -> list[str]:
    return asyncio.run(rb.records_step(loaded, REPO, {}, "live")).failures


def test_the_442_book_passes_the_record_checks(live) -> None:
    assert _records(_book_442()) == []


def test_a_missing_recipe_pointer_fails(live, monkeypatch) -> None:
    monkeypatch.delitem(recipe_mod._COMBINER_POINTERS, "ridge_multi")
    with pytest.raises(ValueError, match="no recipe pointer"):
        _records(_book_442())


def test_a_missing_vocabulary_row_fails(live) -> None:
    live(missing=("ridge_multi",))
    with pytest.raises(LedgerRefusal, match="not registered"):
        _records(_book_442())


def test_identical_member_recipes_fail(live, monkeypatch) -> None:
    """The 0470dc76e defect: a member recipe that records neither its column nor its input."""
    real = recipe_mod.family_recipes

    def without_input(loaded):
        return {
            name: dataclasses.replace(
                r, params={k: v for k, v in r.params.items() if k not in ("input", "column")}
            )
            for name, r in real(loaded).items()
        }

    monkeypatch.setattr(recipe_mod, "family_recipes", without_input)
    failures = _records(_book_442())
    assert any("identical once their names are removed" in f for f in failures)
    assert any("do not record their input column" in f for f in failures)


def test_a_split_segment_runs_and_the_old_refusal_of_one_fails(rehearse_once, monkeypatch) -> None:
    step, _ = rehearse_once(1, split=True)
    assert step.failures == [] and step.info["split_columns"] == 1

    def by_symbol(self, symbols, segments=()):  # the rule before the segment fix (d89af426a)
        missing = [s for s in symbols if s not in self.symbols]
        if missing:
            raise runner.RunRefused(
                f"input members read S0 columns by symbol; {missing} is not one"
            )
        return slice(None)

    monkeypatch.setattr(runner.InputSources, "columns", by_symbol)
    assert rehearse_once(2)[0].failures == []  # without a segment the old rule passes
    with pytest.raises(runner.RunRefused, match="~1"):
        rehearse_once(3, split=True)


def test_a_total_return_run_without_a_split_segment_fails() -> None:
    observed = rb.Observed(split_columns=0)
    assert rb.split_failures(observed, total_return=True) == [
        "the narrow panel holds no split segment: its names do not test one"
    ]
    assert rb.split_failures(rb.Observed(split_columns=1), total_return=True) == []
    assert rb.split_failures(observed, total_return=False) == []


def test_a_nested_error_fails_the_run(rehearse_once, monkeypatch) -> None:
    def boom(*a, **k):
        raise ValueError("no origin")

    monkeypatch.setattr(runner.book_diagnostics, "origin_contribution", boom)
    step, ledger = rehearse_once(1)
    assert ledger.run.status == "completed"  # the runner swallows it
    assert step.failures == ["evidence.diagnostics.error: ValueError: no origin"]


def test_nested_errors_are_found_at_any_depth() -> None:
    found = rb.nested_errors(
        {"a": [{"error": "x"}], "b": {"status": "error"}, "c": {"error": None}, "error_rate": 1}
    )
    assert found == ["evidence.a[0].error: x", "evidence.b.status: error"]


def test_the_narrow_static_size_verdict_is_recorded_without_its_numbers(
    rehearse_once, monkeypatch
) -> None:
    """300 odd names are not the book's panel: the check must run, its verdict there is no refusal."""

    def beyond(spec, panel, gate):
        return {"passes": False, "exceeds": ["static sd 0.12345"], "battery": "b"}

    monkeypatch.setattr(runner, "static_precondition", beyond)
    step, ledger = rehearse_once(1)
    assert step.failures == [] and ledger.run.status == "completed"
    assert list(step.info["static_sizes"].values()) == ["exceeds the gate at narrow width"]
    assert "0.12345" not in json.dumps(step.info)

    def unmeasurable(spec, panel, gate):
        return {"passes": False, "exceeds": ["not measurable: 0.6789"], "battery": "b"}

    monkeypatch.setattr(runner, "static_precondition", unmeasurable)
    step, _ = rehearse_once(2)
    assert step.failures == ["the run ended refused: static-size precondition"]


# --- the coverage floors ----------------------------------------------------------------------


def _counts(populated: int, of: int) -> list[SymbolCounts]:
    from src.intelligence.research.feature_inputs import symbol_counts

    values = np.full((10, of), np.nan, dtype=np.float32)
    values[:, :populated] = 1.0
    return symbol_counts(values, [f"N{j}" for j in range(of)], present=np.ones((10, of), bool))


def test_a_coverage_shortfall_is_recorded_and_the_read_goes_on() -> None:
    observed = rb.Observed()
    judge = rb.recording_coverage(snapshot._coverage, observed)
    assert judge(_counts(9, 10), "good", "1d", 0.5)["symbol_coverage"] > 0.5
    assert judge(_counts(1, 10), "short", "1d", 0.5)["below_floor"] is True
    assert judge([], "empty", "1d", 0.5)["below_floor"] is True
    assert [s.split(" ")[0] for s in observed.shortfalls] == ["short", "empty"]


def test_the_full_step_reports_every_shortfall_and_broken_input_then_fails(
    loaded, monkeypatch
) -> None:
    fam = loaded.families[0].model
    names = [m.name for m in fam.members]
    panel = SimpleNamespace(
        close=np.ones((5, 3)),
        timestamps=np.arange(5),
        symbols=("A", "B", "B~1"),
        manifest={"total_return": {"splits": [["B~1", "2010-01-04"]]}},
    )

    async def load(spec, ctx):
        for column in ("one", "two"):
            snapshot._coverage(_counts(1, 10), column, "1d", 0.5)
        return panel, "d" * 64, "e" * 64, None

    def read(spec, m, panel_, resid):
        assert resid is None  # inputs only: no return is computed or passed
        if m.name == names[0]:
            raise ValueError("broken")
        return np.full((5, 3), np.nan if m.name == names[1] else 1.0)

    async def fits(book, spec, ctx):
        return {"refused": False}

    monkeypatch.setattr(rb, "preflight_memory", fits)
    monkeypatch.setattr(runner, "_load_panel", load)
    monkeypatch.setattr(runner, "member_input", read)
    monkeypatch.setattr(runner, "_evict_member_index", lambda *a: None)
    step = asyncio.run(rb.full_step(loaded, SimpleNamespace()))
    assert len(step.failures) == 4
    assert step.failures[0].startswith("one ") and step.failures[1].startswith("two ")
    assert step.failures[2:] == [
        f"member {names[0]}: ValueError: broken",
        f"member {names[1]}: no finite input cell",
    ]
    assert step.info["split_columns"] == 1


def test_the_full_step_skips_a_blanked_member_and_names_it(loaded, monkeypatch) -> None:
    """Todo 846 option A: it reads nothing on purpose, so no finite cell is not a failure."""
    fam = loaded.families[0].model
    first, *others = fam.members
    fam = fam.model_copy(update={"members": [first.model_copy(update={"blanked": True}), *others]})
    book = dataclasses.replace(
        loaded, families=(dataclasses.replace(loaded.families[0], model=fam),)
    )
    panel = SimpleNamespace(
        close=np.ones((5, 3)), timestamps=np.arange(5), symbols=("A", "B", "C"), manifest={}
    )
    read = []

    async def load(spec, ctx):
        return panel, "d" * 64, "e" * 64, None

    async def fits(book, spec, ctx):
        return {"refused": False}

    def index(spec, m, panel_):
        read.append(m.name)
        rows = np.zeros((5, 3), dtype=np.int32)
        return runner.MemberIndex(np.ones((1, 3)), rows, rows, None)

    monkeypatch.setattr(rb, "preflight_memory", fits)
    monkeypatch.setattr(runner, "_load_panel", load)
    monkeypatch.setattr(runner, "member_index", index)
    monkeypatch.setattr(runner, "_evict_member_index", lambda *a: None)
    step = asyncio.run(rb.full_step(book, SimpleNamespace()))
    assert step.failures == []
    assert read == [m.name for m in others]
    assert step.info["members_read"] == len(others)
    assert step.info["members_blanked"] == [first.name]


def test_a_book_that_does_not_fit_at_the_runs_workers_fails_before_s0(loaded, monkeypatch) -> None:
    """The run's own shape bound and budget, at full width and the launcher's worker key."""

    async def preflight(spec, ctx):
        return {"1d": CONFIG}

    async def universe(dsn, spec):
        return [f"N{i}" for i in range(6000)], None

    async def read_sizes(dsn):
        return 100, 16

    async def s0(spec, ctx):
        raise LookupError("S0 ran")

    monkeypatch.setattr(runner, "preflight_member_memory", preflight)
    monkeypatch.setattr(runner, "_universe", universe)
    monkeypatch.setattr(runner, "_s0_read_sizes", read_sizes)
    monkeypatch.setattr(runner, "_load_panel", s0)
    monkeypatch.setattr(runner, "mem_available_bytes", lambda: 2**50)
    monkeypatch.setattr(runner, "process_rss_bytes", lambda: 2**30)

    def ctx(workers: int, floor: float):
        return runner.RunContext(
            root=REPO, budget=None, dsn="live", workers=workers, mem_floor_gib=floor
        )

    one = asyncio.run(rb.preflight_memory(loaded.model, loaded.families[0].model, ctx(1, 1e6)))
    assert one["workers"] == 1 and one["shape"][1] == 6000 and one["refused"] is False
    floor = one["estimated_peak_gib"] + 0.5  # one worker fits under it, eight do not
    with pytest.raises(LookupError, match="S0 ran"):
        asyncio.run(rb.full_step(loaded, ctx(1, floor)))
    step = asyncio.run(rb.full_step(loaded, ctx(8, floor)))
    assert len(step.failures) == 1 and "memory" in step.failures[0]
    memory = step.info["memory"]
    assert memory["refused"] is True and memory["workers"] == 8 and memory["floor_gib"] == floor


# --- the narrow names -------------------------------------------------------------------------


def test_the_narrow_names_hold_every_class_and_are_fixed() -> None:
    symbols = [f"N{i}" for i in range(2000)]
    classes = {"split": ["N1"], "late": symbols[100:500]}
    names, counts = rb.pick_names(symbols, classes)
    assert (names, counts) == rb.pick_names(symbols[::-1], classes)
    assert len(names) == rb.NARROW_NAMES and names == sorted(set(names)) and "N1" in names
    assert counts["split"] == 1 and counts["late"] >= rb.NAMES_PER_CLASS
    with pytest.raises(ValueError, match="no split name"):
        rb.pick_names(symbols, {"split": []})


def test_the_narrow_classes_are_read_as_facts_of_the_span(monkeypatch, loaded) -> None:
    fam = loaded.families[0].model
    fam = fam.model_copy(
        update={
            "panel": fam.panel.model_copy(
                update={"total_return": SimpleNamespace(suspect_yield=0.1)}
            )
        }
    )
    start, end = (dt.date.fromisoformat(d) for d in (fam.panel.start, fam.panel.end_exclusive))
    months = {
        start - dt.timedelta(days=30): frozenset({"OLD"}),
        start: frozenset({"A", "B"}),
        start + dt.timedelta(days=31): frozenset({"A", "LATE"}),
        end: frozenset({"AFTER"}),  # past the span: not a late listing in it
    }
    answers = {rb._DELISTED_SQL: "B", rb._SUSPECT_YIELD_SQL: "A", rb._DIVIDEND_GAP_SQL: "OLD"}

    async def universe(dsn, spec):
        return ["A", "AFTER", "B", "LATE", "OLD"], SimpleNamespace(members_by_as_of=months)

    class Conn:
        async def fetch(self, sql, symbols, lo, hi, *rest):
            assert (lo, hi) == (start, end)
            return [{"symbol": answers[sql]}]

        async def close(self):
            pass

    async def connect(dsn):
        return Conn()

    picked = {}
    monkeypatch.setattr(runner, "_universe", universe)
    monkeypatch.setattr(rb, "connect_with_codecs", connect)
    monkeypatch.setattr(rb, "pick_names", lambda symbols, classes: picked.update(classes))
    asyncio.run(rb.narrow_names("live", fam))
    assert picked == {
        "delisted": ["B"],
        "split": ["A"],
        "dividend_gap": ["OLD"],
        "late_listed": ["LATE"],
    }


# --- the read ---------------------------------------------------------------------------------

DAYS = np.arange("2008-01-01", "2024-12-31", dtype="datetime64[D]")[:4200]


def _peer(k: int, days=DAYS) -> dict:
    """A row as PEER_SQL returns it: no statistic."""
    return dict.fromkeys(rb.PEER_NULLS) | {
        "run_id": f"r{k}",
        "concept": f"c{k}",
        "is_control": False,
        "control_expectation": None,
        "kind": "evidence",
        "status": "completed",
        "spec_path": f"{rb.select_books.SWEEP_SPEC_PATH_PREFIX}/x",
        "spec_blob": json.dumps({"tf": "1d", "horizon": 1 if k % 2 else 5}),
        "code_commit": "c",
        "mode": "real",
        "concept_id": str(k),
        "spec_hash": f"{k:064d}",
        "snapshot_hash": "s",
        "decision_t": 0.0,
        "decision_p": 0.0,
        "gross_sharpe": 0.0,
        "span_start": None,
        "sessions": days.tolist(),
        "influence_sessions": None,
        "influence_overlap_lags": None,
        "influence_persistence_lags": None,
        "statistic": None,
    }


@pytest.fixture
def read(monkeypatch):
    """read(peers, **book changes) -> (step, the rows that reached StepM)."""
    apr = {
        "alpha.selection.stepm.fwer": 0.05,
        "alpha.selection.stepm.block_mean_sessions": 126,
        "alpha.selection.stepm.reps": 10,
        "alpha.selection.stepm.seed": 1,
    }

    def go(peers, others=(), **changes):
        end = DAYS[-1] + 5  # past its horizon's peers, as the 442 book ends past the sweep's
        days = np.append(DAYS, [end])
        book = _peer(4, days) | {
            "kind": "book_test",
            "d_s": [0.1] * len(days),
            "influence": [0.1] * len(days),
            "influence_sessions": days.tolist(),
            "influence_overlap_lags": 4,
            "influence_persistence_lags": 60,
            "statistic": rb.select_books.PERSISTENT_STATISTIC,
        }

        async def load(dsn, vintage):
            assert dsn == "scratch"  # never the live rows through select_books' own query
            return [book | changes], [], {}, vintage

        async def live(dsn, vintage):
            assert dsn == "live"
            return peers, list(others), apr

        seen = []
        real = rb.fill_peers
        monkeypatch.setattr(rb, "fill_peers", lambda rows: seen.extend(real(rows)) or seen)
        monkeypatch.setattr(rb.select_books, "_load", load)
        monkeypatch.setattr(rb, "live_universe", live)
        return asyncio.run(rb.read_step(REPO, "scratch", "live", "v")), seen

    return go


def test_the_read_reaches_stepm_and_never_runs_it(read) -> None:
    step, _ = read([_peer(k) for k in range(4)])
    assert step.failures == []
    assert step.info == {"attempts": 5, "persistent": 1, "horizons": {"1": 2, "5": 3}}


def test_the_read_fails_on_any_other_refusal(read) -> None:
    step, _ = read([_peer(k) for k in range(4)], others=["vintage_2"])
    assert any("vintage_2" in f for f in step.failures)
    step, _ = read([_peer(k) for k in range(3)] + [_peer(3) | {"sessions": None}])
    assert any("1 charged runs have no series" in f for f in step.failures)
    step, _ = read([_peer(k) for k in range(4)], influence=None, influence_sessions=None)
    assert any("lack their influence series" in f for f in step.failures)


def test_a_book_without_a_series_or_with_other_fields_fails(read) -> None:
    assert read([_peer(0)], sessions=None, d_s=None)[0].failures == [
        "the scratch ledger holds no stored series for the book"
    ]
    assert "fields" in read([_peer(0)], new_column=1)[0].failures[0]


def test_the_peer_query_selects_no_result() -> None:
    """`d_s` and `influence` are named only to be NULL; t, p and Sharpe only as null or zero."""
    sql = " ".join(rb.PEER_SQL.split())
    for column in rb.PEER_NULLS:
        assert f"NULL AS {column}" in sql
        assert f"s.{column}," not in sql and f"s.{column} " not in sql
    for column in ("decision_t", "decision_p", "gross_sharpe"):
        assert f"CASE WHEN r.{column} IS NULL THEN NULL ELSE 0.0 END AS {column}" in sql
        assert sql.count(f"r.{column}") == 1
    assert sql.count("r.evidence") == 1 and "->>'statistic' AS statistic" in sql


def test_a_peer_with_a_real_series_is_refused(read) -> None:
    for column in rb.PEER_NULLS:
        with pytest.raises(rb.RehearsalRefused, match="real series"):
            read([_peer(0), _peer(1) | {column: [0.5]}])


def test_peer_series_are_generated(read) -> None:
    _, seen = read([_peer(0), _peer(1)])
    a, b = (np.array(r["d_s"]) for r in seen[:2])
    assert len(a) == len(DAYS) and abs(np.corrcoef(a, b)[0, 1]) < 0.1


# --- the ledger and the context ---------------------------------------------------------------


def test_the_ledger_is_never_a_database_the_tool_did_not_create(monkeypatch) -> None:
    from tests.integration import db

    for dsn in (db.PRODUCTION_CATALOG_URL, db.MAINTENANCE_URL, "postgresql://h:5442/indicagent"):
        with pytest.raises(rb.RehearsalRefused, match="scratch"):
            rb.scratch_ledger(dsn)
    assert rb.scratch_ledger(db.url_for(f"{db.SESSION_PREFIX}0a1b2c3d"))


def test_the_command_takes_no_dsn() -> None:
    options = {o for a in rb._parser()._actions for o in a.option_strings}
    assert not any("dsn" in o or "ledger" in o or "database" in o for o in options)


def test_live_connections_are_read_only() -> None:
    assert rb.read_only("postgresql://h/x").endswith("?default_transaction_read_only=on")
    assert rb.read_only("postgresql://h/x?a=b").endswith("&default_transaction_read_only=on")


def test_the_context_is_the_one_run_spec_builds(monkeypatch, tmp_path, loaded) -> None:
    from tests.integration import db

    theirs, _ = _real_ctx(
        monkeypatch, loaded, "--member-store-dir", str(tmp_path), "--mem-floor-gib", "24"
    )
    apr = asyncio.run(run_spec._apr("x")) | {rb.MEM_FLOOR_KEY: 24}
    ours = rb.run_context(
        loaded,
        theirs.root,
        apr,
        live_dsn="postgresql://x",
        ledger=rb.scratch_ledger(db.url_for(f"{db.SESSION_PREFIX}0a1b2c3d")),
        work=tmp_path,
    )
    own = {"ledger", "workers", "snapshot_dir", "pool_factory"}  # one worker, its own volume
    for field in dataclasses.fields(runner.RunContext):
        if field.name not in own:
            assert getattr(ours, field.name) == getattr(theirs, field.name), field.name
    assert ours.workers == 1 and ours.pool_factory.keywords == theirs.pool_factory.keywords


# --- the record -------------------------------------------------------------------------------


def test_the_closure_covers_the_run_the_read_the_tool_and_the_battery() -> None:
    modules = rb.closure(_book_442())
    assert {
        "scripts.research.run_spec",
        "scripts.research.select_books",
        "scripts.research.rehearse_book",
        "scripts.ops.book_launch_check",
        "src.intelligence.research.families.combined_features",
        "src.intelligence.research.null_battery_combined_features",
        "src.intelligence.research.snapshot",
        "src.core.database_manager",
    } <= set(modules)


def _drive(monkeypatch, tmp_path, steps: list, through: str) -> dict:
    async def fake_steps(*a, **k):
        for step in steps:
            if isinstance(step, Exception):
                raise step
            yield step

    monkeypatch.setattr(rb, "_steps", fake_steps)
    return asyncio.run(rb.rehearse(REPO, _book_442(), tmp_path, tmp_path, "live", through))


def test_a_pass_needs_every_step(monkeypatch, tmp_path) -> None:
    every = [rb.Step(name) for name in rb.STEPS]
    record = _drive(monkeypatch, tmp_path, every, "full")
    assert record["passed"] is True and record["failures"] == []
    path = tmp_path / f"combined_features_book_h5_{record['closure_key'][:16]}.json"
    assert json.loads(path.read_text()) == json.loads(json.dumps(record))
    assert record["spec_hash"] == _book_442().spec_hash and record["peak_rss_gib"] > 0
    assert record["substitutions"] == [s.name for s in rb.SUBSTITUTIONS]
    partial = _drive(monkeypatch, tmp_path, every[:3], "narrow")
    assert partial["passed"] is False and partial["failures"] == []


def test_a_failed_step_stops_the_rehearsal_and_is_recorded(monkeypatch, tmp_path) -> None:
    failed = rb.Step("records", failures=["bad"])
    record = _drive(monkeypatch, tmp_path, [failed, rb.Step("narrow")], "full")
    assert record["passed"] is False and record["failures"] == ["records: bad"]
    assert list(record["steps"]) == ["records"]
    record = _drive(monkeypatch, tmp_path, [rb.Step("records"), ValueError("x")], "full")
    assert record["passed"] is False and record["failures"] == ["narrow: ValueError: x"]


@pytest.mark.parametrize(
    ("through", "ran"),
    [("records", 1), ("narrow", 3), ("full", 4)],
)
def test_the_steps_run_in_order_and_only_the_scratch_ledger_is_written(
    monkeypatch, tmp_path, through, ran
) -> None:
    from contextlib import nullcontext

    seen = []

    async def apr(dsn, *keys):
        assert dsn == "live"
        return {rb.WORKERS_KEY: 3}

    async def records(loaded, root, values, dsn):
        seen.append(("records", dsn))
        return rb.Step("records")

    async def names(dsn, spec):
        return ["A"], {"split": 1}

    async def narrow(loaded, ctx, names):
        seen.append(("narrow", ctx.dsn, ctx.ledger))
        return rb.Step("narrow")

    async def read(root, scratch, live, vintage):
        seen.append(("read", scratch, live))
        return rb.Step("read")

    async def full(loaded, ctx):
        assert ctx.ledger is None
        seen.append(("full", ctx.dsn, ctx.workers))
        return rb.Step("full")

    def context(loaded, root, apr, *, live_dsn, ledger, work, workers=1):
        budget = SimpleNamespace(vintage_id="v")
        return SimpleNamespace(dsn=live_dsn, ledger=ledger, budget=budget, workers=workers)

    monkeypatch.setattr(run_spec, "_apr", apr)
    monkeypatch.setattr(rb, "_apr_values", apr)
    monkeypatch.setattr(rb, "_recipe_apr", lambda apr: {})
    monkeypatch.setattr(rb, "scratch_database", lambda: nullcontext("scratch"))
    monkeypatch.setattr(rb, "scratch_ledger", lambda dsn: f"ledger on {dsn}")
    monkeypatch.setattr(rb, "run_context", context)
    for name, step in (("records", records), ("read", read), ("full", full)):
        monkeypatch.setattr(rb, f"{name}_step", step)
    monkeypatch.setattr(rb, "narrow_names", names)
    monkeypatch.setattr(rb, "run_step", narrow)
    record = asyncio.run(rb.rehearse(REPO, _book_442(), tmp_path, tmp_path, "live", through))
    assert record["failures"] == [] and record["passed"] is (through == "full")
    assert (
        seen
        == [
            ("records", "live"),
            ("narrow", "live", "ledger on scratch"),
            ("read", "scratch", "live"),
            ("full", "live", 3),
        ][:ran]
    )
