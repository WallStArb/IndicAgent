"""Unit tests of services/ic_measure.py, the fresh IC writer (phase 186 plan 14, D-17, D-20, D-23).

Fakes stand in for psycopg connections; the pure measure jobs run for real on a tiny panel so
the orchestration is exercised end to end without a database.

CI-clean: no DB, no network.
"""

from __future__ import annotations

import argparse
import dataclasses
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import structlog.testing

import services.ic_measure as ic_measure
from services.batch_support.bulk_load import BulkLoadResult
from src.intelligence.features.feature_vector import FeatureVector
from src.intelligence.measure import ic as measure_ic
from src.intelligence.measure.params import MeasureParams
from src.intelligence.measure.term_structure import TermStructure
from src.intelligence.research.panel import Panel, forward_returns
from tests.unit._responder_fakes import FakeConn, rows_responder

_REPO = Path(__file__).resolve().parents[2]
_OOS = datetime(2026, 3, 1, tzinfo=UTC)

# ---------------------------------------------------------------------------
# A fake APR holding exactly the mapped keys
# ---------------------------------------------------------------------------

_VALUES: dict[str, Any] = {
    "alpha.ic.subsample_min_stride": 5,
    "alpha.ic.bootstrap_block_size.1d": 10,
    "alpha.ic.bootstrap_resamples": 2000,
    "alpha.ic.bootstrap_seed": 42,
    "alpha.ic.fdr_alpha": 0.05,
    "alpha.ic.min_reliable_n": 100,
    "infra.ic_measure.symbol_chunk_size": 50,
    "infra.ic_measure.bootstrap_threads": 2,
    "infra.ic_measure.bootstrap_chunk_resamples": 250,
    "alpha.ic_measure.monitor_window_sessions": 63,
    "alpha.ic.hac_max_lag": 3,
    "alpha.ic_measure.degenerate_std": 1e-8,
    "alpha.ic_measure.monitor_degenerate_std": 1e-10,
}


class TestLoadParams:
    def test_load_params_maps_every_measure_param_field_to_its_apr_key(self) -> None:
        keys = ic_measure.param_keys("1d")
        assert set(keys) == {f.name for f in dataclasses.fields(MeasureParams)}
        apr = {keys[name]: _VALUES[keys[name]] for name in keys}  # only the mapped keys
        params = ic_measure.load_params(apr, "1d")
        for field in dataclasses.fields(MeasureParams):
            assert getattr(params, field.name) == _VALUES[keys[field.name]]

    def test_bootstrap_block_size_is_per_tf(self) -> None:
        apr = {k: v for k, v in _VALUES.items()}
        apr["alpha.ic.bootstrap_block_size.15m"] = 26
        assert ic_measure.load_params(apr, "15m").bootstrap_block_size == 26

    def test_a_missing_key_raises_instead_of_defaulting(self) -> None:
        keys = ic_measure.param_keys("1d")
        for name, key in keys.items():
            apr = {k: v for k, v in _VALUES.items() if k != key}
            with pytest.raises(KeyError, match=re.escape(key)):
                ic_measure.load_params(apr, "1d")

    def test_source_never_reads_the_retired_lookahead_keys(self) -> None:
        source = (_REPO / "services" / "ic_measure.py").read_text()
        code = "\n".join(line for line in source.splitlines() if not line.lstrip().startswith("#"))
        assert "alpha.ic.lookahead" not in code

    def test_seeded_apr_keys_match_load_params(self) -> None:
        migration = "\n".join(
            (_REPO / "production" / "migrations" / name).read_text()
            for name in ("414_ic_measure_apr.sql", "417_ic_measure_bootstrap_apr.sql")
        )
        seeded = set(re.findall(r"^\s*\('([a-z_.0-9]+)', '", migration, flags=re.M))
        read = set(ic_measure.param_keys("1d").values()) | {ic_measure.HORIZONS_KEY}
        must_be_seeded = {k for k in read if "ic_measure" in k}
        assert must_be_seeded <= seeded
        # every other key read exists live already (verified in the plan 14 summary)
        assert {k for k in read if "ic_measure" not in k} == {
            "alpha.ic.subsample_min_stride",
            "alpha.ic.bootstrap_block_size.1d",
            "alpha.ic.bootstrap_resamples",
            "alpha.ic.bootstrap_seed",
            "alpha.ic.fdr_alpha",
            "alpha.ic.min_reliable_n",
            "alpha.ic.hac_max_lag",
        }


class TestOperationalVersusComputational:
    """ic_engine's split (services/ic_engine.py _COMPUTATIONAL_CONFIG_FIELDS and
    _OPERATIONAL_CONFIG_FIELDS): operational keys never enter the identity."""

    _OOS_DT = datetime(2025, 12, 24, 5, 15, tzinfo=UTC)
    _HORIZONS = (1, 2, 5)

    def _apr(self) -> dict[str, Any]:
        apr = dict(_VALUES)
        apr.update(
            {
                "alpha.ic.feature_block_columns": 32,
                "infra.ic_measure.fetch_chunk_rows": 200000,
                "infra.ic_measure.time_chunk_rows.1d": 0,
                "infra.ic_measure.time_chunk_rows.15m": 52,
                "alpha.ic_measure.horizons": {"1d": [1, 2, 5], "15m": [2]},
            }
        )
        return apr

    def test_every_measure_param_field_is_classified_exactly_once(self) -> None:
        from src.intelligence.measure.params import COMPUTATIONAL, OPERATIONAL, fields_of_kind

        names = {f.name for f in dataclasses.fields(MeasureParams)}
        computational = set(fields_of_kind(COMPUTATIONAL))
        operational = set(fields_of_kind(OPERATIONAL))
        assert computational | operational == names
        assert not computational & operational
        assert operational == {
            "symbol_chunk_size",
            "bootstrap_threads",
            "bootstrap_chunk_resamples",
        }

    def test_an_unclassified_field_cannot_be_constructed(self) -> None:
        @dataclasses.dataclass(frozen=True)
        class Half(MeasureParams):
            extra: int = 3

        with pytest.raises(TypeError, match="extra is not classified"):
            Half(**dataclasses.asdict(_params()), extra=3)

    def test_param_types_come_from_the_dataclass_not_a_hand_kept_list(self) -> None:
        params = ic_measure.load_params(self._apr(), "1d")
        for field in dataclasses.fields(MeasureParams):
            assert type(getattr(params, field.name)) is ic_measure.field_type(field.name)
        assert "_INT_FIELDS" not in (_REPO / "services" / "ic_measure.py").read_text()

    def test_operational_keys_are_read_but_never_in_the_identity(self) -> None:
        snapshot = ic_measure.identity_snapshot(self._apr(), "1d", self._HORIZONS, self._OOS_DT)
        read = set(ic_measure.apr_keys_read("1d"))
        for key in ic_measure.operational_keys("1d"):
            assert key in read
            assert key not in snapshot
        assert ic_measure.param_keys("1d")["symbol_chunk_size"] in ic_measure.operational_keys("1d")
        assert "alpha.ic.feature_block_columns" in ic_measure.operational_keys("1d")
        assert "infra.ic_measure.fetch_chunk_rows" in ic_measure.operational_keys("1d")

    def test_changing_an_operational_key_leaves_the_identity_unchanged(self) -> None:
        base = ic_measure.identity_snapshot(self._apr(), "1d", self._HORIZONS, self._OOS_DT)
        for key in ic_measure.operational_keys("1d"):
            apr = self._apr()
            apr[key] = 7
            assert (
                ic_measure.identity_snapshot(apr, "1d", self._HORIZONS, self._OOS_DT) == base
            ), key

    def test_changing_a_computational_key_changes_the_identity(self) -> None:
        base = ic_measure.identity_snapshot(self._apr(), "1d", self._HORIZONS, self._OOS_DT)
        for key in ic_measure.computational_keys("1d"):
            apr = self._apr()
            apr[key] = apr[key] + 1
            changed = ic_measure.identity_snapshot(apr, "1d", self._HORIZONS, self._OOS_DT)
            assert changed != base, key

    def test_another_tfs_horizons_do_not_re_key_this_tf(self) -> None:
        base = ic_measure.identity_snapshot(self._apr(), "1d", self._HORIZONS, self._OOS_DT)
        apr = self._apr()
        apr["alpha.ic_measure.horizons"] = {"1d": [1, 2, 5], "15m": [2, 9]}
        assert ic_measure.identity_snapshot(apr, "1d", self._HORIZONS, self._OOS_DT) == base
        assert ic_measure.identity_snapshot(apr, "1d", (1, 2), self._OOS_DT) != base


class TestParseOos:
    def test_z_and_offset_forms_floor_to_the_utc_date(self) -> None:
        expected = datetime(2025, 12, 24, tzinfo=UTC)
        for text in ("2025-12-24T05:15:00Z", "2025-12-24T00:15:00-05:00"):
            assert ic_measure.parse_oos(text) == expected, text
            assert ic_measure.parse_oos(text).utcoffset().total_seconds() == 0, text

    @pytest.mark.parametrize("horizon", [1, 5, 21])
    def test_no_target_exits_on_or_after_the_oos_date(self, horizon: int) -> None:
        """1d bars are stamped 00:00Z and the panel read is `timestamp < end`: the end this
        function returns must keep the oos date's session out of every target (todo 439)."""
        oos_date = datetime(2025, 12, 24, tzinfo=UTC)
        days = [oos_date - timedelta(days=d) for d in range(40, -3, -1)]
        end = ic_measure.parse_oos("2025-12-24T05:15:00Z")
        loaded = [d for d in days if d < end]
        opens = np.arange(1.0, len(loaded) + 1.0).reshape(-1, 1)

        rows = np.flatnonzero(np.isfinite(forward_returns(opens, horizon)[:, 0]))

        exits = [loaded[row + 1 + horizon] for row in rows]
        assert max(exits) == oos_date - timedelta(days=1)

    def test_a_naive_timestamp_is_refused_naming_the_key(self) -> None:
        """The OOS guard is an enforcement point: a naive value is never reinterpreted as UTC
        (src.core.service_utils.parse_training_window_end refuses the same way)."""
        with pytest.raises(ValueError, match="alpha.validation.oos_start.*timezone"):
            ic_measure.parse_oos("2025-12-24T05:15:00")

    def test_a_missing_or_garbled_value_raises(self) -> None:
        with pytest.raises(ValueError, match="not set"):
            ic_measure.parse_oos(None)
        with pytest.raises(ValueError, match="alpha.validation.oos_start"):
            ic_measure.parse_oos("yesterday")

    def test_the_start_flag_follows_the_same_rule(self) -> None:
        def start(text: str) -> datetime:
            runner = ic_measure.IcMeasure(
                argparse.Namespace(start=text, dry_run=False, allow_absent_digests=False), "x"
            )
            return runner._start(None, "1d", [])

        assert start("2020-01-02T00:00:00Z") == datetime(2020, 1, 2, tzinfo=UTC)
        assert start("2020-01-01T19:00:00-05:00") == datetime(2020, 1, 2, tzinfo=UTC)
        with pytest.raises(ValueError, match="--start.*timezone"):
            start("2020-01-02")
        with pytest.raises(ValueError, match="--start"):
            start("not a date")


class TestHorizons:
    _APR = {
        "alpha.ic_measure.horizons": {"1d": [1, 2], "15m": [2, 26], "1h": [1]},
        "alpha.ic.broadcast_max_bars_per_day.15m": 26,
    }

    def test_returns_the_configured_horizons(self) -> None:
        assert ic_measure.horizons_for(self._APR, "1d") == (1, 2)

    def test_cross_session_intraday_horizon_aborts_before_any_fetch(self) -> None:
        with pytest.raises(ValueError, match="crosses a session"):
            ic_measure.horizons_for(self._APR, "15m")

    def test_tf_without_horizons_raises(self) -> None:
        with pytest.raises(KeyError):
            ic_measure.horizons_for(self._APR, "5m")


class TestFeatureNames:
    def test_schema_types_decide_featurevector_order_first_then_other_numeric_columns(self) -> None:
        fv_names = [f.name for f in dataclasses.fields(FeatureVector)]
        present = [fv_names[2], fv_names[0]]  # schema order must not matter
        rows = [(n, "real") for n in present] + [
            (fv_names[1], "text"),
            ("zeta_new_feature", "real"),
            ("alpha_new_feature", "double precision"),
            ("a_label", "text"),
        ]
        conn = FakeConn(rows_responder(rows))
        with structlog.testing.capture_logs() as logs:
            names = ic_measure.feature_names(conn, "feature_vectors")
        # a column the rebuild adds is measured (sorted, after the FeatureVector order); a text column
        # and a FeatureVector field held as text are not
        assert names == [fv_names[0], fv_names[2], "alpha_new_feature", "zeta_new_feature"]
        # the warnings name what is missing and what is beyond FeatureVector, sorted, never a count
        events = {log["event"]: log for log in logs}
        missing = events["ic_measure.feature_names_missing"]["missing"]
        assert missing == sorted(set(fv_names) - {fv_names[0], fv_names[2]})
        assert fv_names[1] in missing
        beyond = events["ic_measure.feature_names_beyond_feature_vector"]["extra"]
        assert beyond == ["alpha_new_feature", "zeta_new_feature"]

    def test_no_warning_when_the_table_holds_every_featurevector_field(self) -> None:
        rows = [(f.name, "real") for f in dataclasses.fields(FeatureVector)]
        with structlog.testing.capture_logs() as logs:
            ic_measure.feature_names(FakeConn(rows_responder(rows)), "feature_vectors")
        assert not [log for log in logs if log["event"].startswith("ic_measure.feature_names_")]

    def test_the_default_feature_table_is_feature_vectors(self) -> None:
        assert ic_measure._parse_args([]).feature_table == "feature_vectors"

    def test_a_missing_table_raises(self) -> None:
        with pytest.raises(ValueError, match="feature_nope does not exist"):
            ic_measure.feature_names(FakeConn(rows_responder([])), "feature_nope")

    def test_feature_fetch_selects_named_columns_never_star(self) -> None:
        stmt = ic_measure.feature_block_sql("feature_vectors", ["momentum_z_fast", "hurst"])
        text = stmt.as_string(None)
        assert "*" not in text
        assert '"momentum_z_fast"' in text and '"hurst"' in text
        assert '"symbol"' in text and '"bar_ts"' in text
        for needle in ("tf = %s", "symbol = ANY(%s)", "bar_ts >= %s", "bar_ts < %s"):
            assert needle in text


# ---------------------------------------------------------------------------
# A tiny real panel
# ---------------------------------------------------------------------------

_SYMBOLS = ("AAA", "BBB", "CCC")
_N = 40


def _panel() -> Panel:
    rng = np.random.default_rng(3)
    days = np.arange(np.datetime64("2026-01-05"), np.datetime64("2026-01-05") + _N)
    open_ = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, (_N, len(_SYMBOLS))), axis=0))
    return Panel(
        tf="1d",
        symbols=_SYMBOLS,
        timestamps=days.astype("datetime64[D]"),
        bars_per_session=1,
        valid=np.ones(_N, dtype=bool),
        open=open_,
        close=open_,
        volume=np.ones_like(open_),
    )


def _params() -> MeasureParams:
    return MeasureParams(
        min_stride=1,
        bootstrap_block_size=2,
        bootstrap_resamples=20,
        rng_seed=1,
        fdr_alpha=0.05,
        min_obs=5,
        symbol_chunk_size=50,
        bootstrap_threads=1,
        bootstrap_chunk_resamples=7,
        monitor_window_sessions=10,
        hac_max_lag=1,
        degenerate_std=1e-8,
        monitor_degenerate_std=1e-10,
    )


def _keys(skip: tuple[int, int] | None = None):
    """Long-form (bar_ts, symbol) rows for every slot, minus one if `skip`."""
    panel = _panel()
    ts, sym = [], []
    for i, day in enumerate(panel.timestamps):
        for j, name in enumerate(_SYMBOLS):
            if skip == (i, j):
                continue
            ts.append(day.astype("datetime64[ns]"))
            sym.append(name)
    return np.array(ts), np.array(sym)


def _context(skip: tuple[int, int] | None = None) -> ic_measure.TfContext:
    ts, sym = _keys(skip)
    return ic_measure.make_tf_context([_panel()], "2026-03-01T00:00:00", ts, sym)


def _features(ctx: ic_measure.TfContext, k: int = 2) -> np.ndarray:
    rng = np.random.default_rng(5)
    return rng.normal(size=(len(ctx.grid.timestamps), len(ctx.grid.symbols), k))


def _source(features: np.ndarray, names: tuple[str, ...], block_size: int):
    """An in-memory FeatureSource: the blocks of `names`, each a column slice of `features`."""
    index = {n: i for i, n in enumerate(names)}
    blocks = tuple(ic_measure.feature_blocks(names, block_size))
    return ic_measure.FeatureSource(blocks, lambda block: features[:, :, [index[n] for n in block]])


def _scan(ctx, source, params, *, labels: np.ndarray | None = None):
    from src.intelligence.measure.regime_disclosure import label_row_masks

    existing = measure_ic.existing_rows(ctx.grid.valid_grid(), ctx.present)
    row_sets = {ic_measure.ALL_ROWS: existing}
    if labels is not None:
        masks, _ = label_row_masks(existing, labels)
        row_sets.update({f"label:{label}": m for label, m in masks.items()})
    return ic_measure.scan_family(source, ctx, params, row_sets)


def _proposer(ctx, features, names, params, horizons, block_size):
    source = _source(features, names, block_size)
    inputs = _scan(ctx, source, params)
    return ic_measure.compute_proposer_rows(ctx, source, inputs, params, horizons)


class TestSlotPresentMask:
    def test_every_job_receives_the_slot_present_mask(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        ctx = _context(skip=(7, 1))
        n, m = len(ctx.grid.timestamps), len(ctx.grid.symbols)
        expected = ctx.slots.present(n, m)
        assert expected.sum() == n * m - 1 and not expected[7, 1]
        seen: dict[str, np.ndarray] = {}

        def spy(name: str, real):
            def wrapper(*args: Any, **kwargs: Any):
                seen[name] = kwargs["present"]
                return real(*args, **kwargs)

            return wrapper

        for name in (
            "term_structure",
            "regime_volatility_disclosure",
            "member_ic_over_time",
        ):
            monkeypatch.setattr(ic_measure, name, spy(name, getattr(ic_measure, name)))
        features = _features(ctx)
        names = ("f0", "f1")
        labels = np.full((n, m), "low", dtype="<U8")
        params = _params()
        source = _source(features, names, 2)
        inputs = _scan(ctx, source, params, labels=labels)
        ic_measure.compute_proposer_rows(ctx, source, inputs, params, (1, 2))
        ic_measure.compute_disclosure_rows(ctx, source, inputs, labels, params, (1,))
        member = _source(features[:, :, :1], ("f0",), 2)
        ic_measure.compute_monitoring_rows(ctx, member, _scan(ctx, member, params), params, 1)
        assert set(seen) == {
            "term_structure",
            "regime_volatility_disclosure",
            "member_ic_over_time",
        }
        for name, mask in seen.items():
            assert np.array_equal(mask, expected), name


# ---------------------------------------------------------------------------
# Row building
# ---------------------------------------------------------------------------


def _term(ic: list[float], p: list[float], cell: measure_ic.IcCell) -> TermStructure:
    return TermStructure(
        features=("f0", "f1"),
        horizons=(1,),
        ic=np.array(ic).reshape(2, 1),
        n_obs=np.array([[30], [30]]),
        p_value=np.array(p).reshape(2, 1),
        peak_horizon=np.array([1, 0]),
        proposer_cell=cell,
    )


class TestRows:
    def test_nan_ic_is_written_as_null_not_nan_and_not_zero(self) -> None:
        from src.intelligence.measure.ic import IcCell

        nan = float("nan")
        cell = IcCell(
            features=("f0", "f1"),
            ic=np.array([0.1, nan]),
            n_obs=np.array([30, 30]),
            n_independent=np.array([30, 30]),
            p_value=np.array([0.02, nan]),
            ci_lower=np.array([0.01, nan]),
            ci_upper=np.array([0.2, nan]),
            reliable=np.array([True, False]),
            n_degenerate=0,
            stride=1,
            bar_stride=1,
        )
        end = datetime(2026, 2, 1, tzinfo=UTC)
        rows = ic_measure.proposer_rows(
            "1d",
            _term([0.1, nan], [0.02, nan], cell),
            np.array([0.04, nan]),
            np.array([True, False]),
            {1: end},
        )
        cols = {name: i for i, name in enumerate(ic_measure.COLUMNS)}
        by_feature = {r[cols["feature_name"]]: r for r in rows}
        bad = by_feature["f1"]
        for name in ("ic_value", "p_value", "ic_ci_lower", "ic_ci_upper", "bh_adjusted_p"):
            assert bad[cols[name]] is None, name
        assert bad[cols["reliable"]] is False
        good = by_feature["f0"]
        assert good[cols["ic_value"]] == 0.1 and good[cols["passes_ci_gate"]] is True
        assert good[cols["regime_scope"]] == "unstratified" and good[cols["regime"]] == "_all"
        assert good[cols["symbol"]] == "POOLED" and good[cols["is_pooled"]] is True
        assert good[cols["vector_domain"]] == "quant"
        for row in rows:
            assert not any(isinstance(v, float) and v != v for v in row)

    def test_proposer_rows_cover_every_feature_and_horizon_sorted_by_window_end(self) -> None:
        ctx = _context()
        rows = _proposer(ctx, _features(ctx), ("f0", "f1"), _params(), (1, 2), 2)
        cols = {name: i for i, name in enumerate(ic_measure.COLUMNS)}
        assert len(rows) == 4
        assert {(r[cols["feature_name"]], r[cols["lookahead_bars"]]) for r in rows} == {
            ("f0", 1),
            ("f0", 2),
            ("f1", 1),
            ("f1", 2),
        }
        ends = [r[cols["training_window_end"]] for r in rows]
        assert ends == sorted(ends)
        assert all(e < datetime(2026, 3, 1, tzinfo=UTC) for e in ends)
        # CI and FDR only at the proposer horizon (the first)
        for r in rows:
            if r[cols["lookahead_bars"]] == 2:
                assert r[cols["bh_adjusted_p"]] is None and r[cols["ic_ci_lower"]] is None

    def test_disclosure_rows_one_per_label_feature_horizon(self) -> None:
        ctx = _context()
        n, m = len(ctx.grid.timestamps), len(ctx.grid.symbols)
        labels = np.where(np.arange(n)[:, None] % 2 == 0, "low", "high").astype("<U8")
        labels = np.broadcast_to(labels, (n, m)).copy()
        source = _source(_features(ctx, 1), ("f0",), 2)
        inputs = _scan(ctx, source, _params(), labels=labels)
        rows = ic_measure.compute_disclosure_rows(ctx, source, inputs, labels, _params(), (1,))
        cols = {name: i for i, name in enumerate(ic_measure.COLUMNS)}
        assert {r[cols["regime"]] for r in rows} == {"low", "high"}
        assert {r[cols["regime_scope"]] for r in rows} == {"regime_volatility"}
        assert {r[cols["regime_label_source"]] for r in rows} == {
            "feature_vectors.regime_volatility"
        }

    def test_member_rows_one_per_window(self) -> None:
        ctx = _context()
        source = _source(_features(ctx, 1), ("f0",), 2)
        rows = ic_measure.compute_monitoring_rows(
            ctx, source, _scan(ctx, source, _params()), _params(), 1
        )
        cols = {name: i for i, name in enumerate(ic_measure.COLUMNS)}
        assert len(rows) == 4  # 40 sessions in windows of 10
        assert {r[cols["regime_scope"]] for r in rows} == {"member_window"}
        assert len({r[cols["training_window_end"]] for r in rows}) == 4

    def test_a_unit_reaching_oos_start_raises_before_any_write(self) -> None:
        cols = {name: i for i, name in enumerate(ic_measure.COLUMNS)}
        row = [None] * len(ic_measure.COLUMNS)
        row[cols["training_window_end"]] = _OOS
        with pytest.raises(ValueError, match="oos_start"):
            ic_measure.refuse_reaching_oos([tuple(row)], _OOS)


# ---------------------------------------------------------------------------
# Block digest and alignment
# ---------------------------------------------------------------------------


class TestColumnDigests:
    def test_one_changed_value_moves_the_column_digest_fetch_order_does_not(self) -> None:
        ctx = _context()
        ts, sym = _keys()
        values = np.random.default_rng(1).normal(size=(len(ts), 2))
        grid, _ = measure_ic.scatter_features(ctx.grid, ctx.slots, values)
        base = ic_measure.column_digest("f0", grid[:, :, 0])
        perm = np.random.default_rng(2).permutation(len(ts))
        slots2 = measure_ic.map_slots(ctx.grid, ts[perm], sym[perm])
        grid2, _ = measure_ic.scatter_features(ctx.grid, slots2, values[perm])
        assert ic_measure.column_digest("f0", grid2[:, :, 0]) == base
        values[5, 0] += 1e-9
        grid3, _ = measure_ic.scatter_features(ctx.grid, ctx.slots, values)
        assert ic_measure.column_digest("f0", grid3[:, :, 0]) != base

    def test_the_name_is_part_of_the_column_digest(self) -> None:
        column = _features(_context())[:, :, 0]
        assert ic_measure.column_digest("a", column) != ic_measure.column_digest("b", column)

    def test_features_digest_covers_every_column_and_the_present_mask(self) -> None:
        ctx = _context()
        cols = {"a": "1" * 64, "b": "2" * 64}
        base = ic_measure.features_digest(cols, ctx.present)
        assert ic_measure.features_digest({"b": cols["b"], "a": cols["a"]}, ctx.present) == base
        assert ic_measure.features_digest({**cols, "b": "3" * 64}, ctx.present) != base
        assert ic_measure.features_digest({"a": cols["a"]}, ctx.present) != base
        assert ic_measure.features_digest(cols, _context(skip=(3, 1)).present) != base


class TestPanelsDigest:
    def _panels(self, split: bool) -> tuple[ic_measure.StackGrid, list[Panel]]:
        whole = _panel()
        short = Panel(
            tf="1d",
            symbols=("CCC",),
            timestamps=whole.timestamps[5:],
            bars_per_session=1,
            valid=whole.valid[5:],
            open=np.asarray(whole.open)[5:, 2:3],
            close=np.asarray(whole.close)[5:, 2:3],
            volume=np.asarray(whole.volume)[5:, 2:3],
        )
        head = Panel(
            tf="1d",
            symbols=("AAA", "BBB"),
            timestamps=whole.timestamps,
            bars_per_session=1,
            valid=whole.valid,
            open=np.asarray(whole.open)[:, :2],
            close=np.asarray(whole.close)[:, :2],
            volume=np.asarray(whole.volume)[:, :2],
        )
        panels = [head, short] if split else [head, short]
        return ic_measure.stack_grid(panels, "2026-03-01T00:00:00"), panels

    def test_the_digest_is_independent_of_how_symbols_are_split_into_panels(self) -> None:
        grid, panels = self._panels(True)
        first = ic_measure.panels_digest(grid, panels)
        # the same three series in three one-symbol panels
        whole = _panel()
        singles = [
            Panel(
                tf="1d",
                symbols=(name,),
                timestamps=whole.timestamps[(5 if name == "CCC" else 0) :],
                bars_per_session=1,
                valid=whole.valid[(5 if name == "CCC" else 0) :],
                open=np.asarray(whole.open)[(5 if name == "CCC" else 0) :, j : j + 1],
                close=np.asarray(whole.close)[(5 if name == "CCC" else 0) :, j : j + 1],
                volume=np.asarray(whole.volume)[(5 if name == "CCC" else 0) :, j : j + 1],
            )
            for j, name in enumerate(_SYMBOLS)
        ]
        other = ic_measure.stack_grid(singles, "2026-03-01T00:00:00")
        assert ic_measure.panels_digest(other, singles) == first

    def test_a_changed_price_or_volume_moves_it(self) -> None:
        grid, panels = self._panels(True)
        base = ic_measure.panels_digest(grid, panels)
        for field in ("open", "close", "volume"):
            changed = np.array(getattr(panels[1], field))
            changed[3, 0] *= 1.01
            edited = [panels[0], dataclasses.replace(panels[1], **{field: changed})]
            assert ic_measure.panels_digest(grid, edited) != base, field

    def test_targets_never_request_the_dividend_grid(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import asyncio

        from src.intelligence.measure import targets

        seen: list[dict[str, Any]] = []

        async def fake_build_panel(dsn, out_dir, **kwargs):
            seen.append(kwargs)
            return Path(out_dir) / "panel"

        monkeypatch.setattr(targets.snapshot, "build_panel", fake_build_panel)
        asyncio.run(
            targets.build_target_panels(
                "dsn",
                Path("/tmp"),
                ["AAA"],
                "1d",
                "2020-01-01T00:00:00+00:00",
                "2026-03-01T00:00:00+00:00",
                "2026-03-01T00:00:00+00:00",
                _params(),
            )
        )
        assert seen and not any(kwargs.get("dividends") for kwargs in seen)


class TestFeatureBlocks:
    def test_blocks_cover_every_name_in_order(self) -> None:
        names = tuple(f"f{i}" for i in range(10))
        blocks = ic_measure.feature_blocks(names, 4)
        assert [n for b in blocks for n in b] == list(names)
        assert [len(b) for b in blocks] == [4, 4, 2]

    def test_a_trailing_single_column_joins_the_previous_block(self) -> None:
        blocks = ic_measure.feature_blocks(tuple(f"f{i}" for i in range(9)), 4)
        assert [len(b) for b in blocks] == [4, 5]
        assert [len(b) for b in ic_measure.feature_blocks(("a", "b", "c"), 10)] == [3]
        assert [len(b) for b in ic_measure.feature_blocks(("a",), 4)] == [1]

    def test_size_below_one_raises(self) -> None:
        with pytest.raises(ValueError):
            ic_measure.feature_blocks(("a", "b"), 0)


_FAMILY = tuple(f"f{i}" for i in range(11))


def _family_features(ctx: ic_measure.TfContext) -> np.ndarray:
    """11 features with the things that make blocking matter: NaNs in different columns (row
    completeness), ties, a constant column (degenerate) and a fully missing one."""
    n, m = len(ctx.grid.timestamps), len(ctx.grid.symbols)
    rng = np.random.default_rng(17)
    target_like = rng.normal(size=(n, m))
    feats = rng.normal(size=(n, m, len(_FAMILY)))
    feats[:, :, 0] += 0.4 * target_like  # some signal, a spread of p-values
    feats[:, :, 1] = np.round(feats[:, :, 1], 1)
    feats[:, :, 3] = 5.0
    feats[:, :, 4] = np.nan
    feats[rng.random((n, m)) < 0.06, 7] = np.nan
    feats[rng.random((n, m)) < 0.06, 10] = np.nan
    return feats


class TestBlockingNeverReachesAValue:
    """Memory blocking is operational: any block size gives the same rows, bit for bit."""

    def _ctx(self) -> ic_measure.TfContext:
        return _context()

    def test_proposer_rows_are_identical_for_every_block_size(self) -> None:
        ctx = self._ctx()
        features = _family_features(ctx)
        reference = _proposer(ctx, features, _FAMILY, _params(), (1, 2), 32)
        assert reference
        for size in (2, 4, 5, 7):
            assert _proposer(ctx, features, _FAMILY, _params(), (1, 2), size) == reference, size

    def test_bh_columns_match_across_block_sizes_and_are_not_vacuous(self) -> None:
        ctx = self._ctx()
        features = _family_features(ctx)
        cols = {name: i for i, name in enumerate(ic_measure.COLUMNS)}
        rows4 = _proposer(ctx, features, _FAMILY, _params(), (1,), 4)
        rows32 = _proposer(ctx, features, _FAMILY, _params(), (1,), 32)
        adjusted = [r[cols["bh_adjusted_p"]] for r in rows4]
        assert adjusted == [r[cols["bh_adjusted_p"]] for r in rows32]
        assert [r[cols["passes_fdr"]] for r in rows4] == [r[cols["passes_fdr"]] for r in rows32]
        assert any(a is not None for a in adjusted)
        # per-block BH (what a block-local family would do) is a different answer on this data
        from src.intelligence.measure.proposer import propose

        stack = ctx.stack(1)
        per_block = []
        for block in ic_measure.feature_blocks(_FAMILY, 4):
            idx = [_FAMILY.index(n) for n in block]
            per_block.extend(
                propose(
                    features[:, :, idx], block, stack, _params(), present=ctx.present
                ).bh_adjusted_p.tolist()
            )
        family = [a if a is not None else float("nan") for a in adjusted]
        assert not np.allclose(per_block, family, equal_nan=True)

    def test_disclosure_rows_are_identical_for_every_block_size(self) -> None:
        ctx = self._ctx()
        features = _family_features(ctx)
        n, m = len(ctx.grid.timestamps), len(ctx.grid.symbols)
        labels = np.where(np.arange(n)[:, None] % 3 == 0, "high", "low").astype("<U8")
        labels = np.broadcast_to(labels, (n, m)).copy()
        out = []
        for size in (32, 4, 7):
            source = _source(features, _FAMILY, size)
            inputs = _scan(ctx, source, _params(), labels=labels)
            out.append(
                ic_measure.compute_disclosure_rows(ctx, source, inputs, labels, _params(), (1, 2))
            )
        assert out[0] == out[1] == out[2] and out[0]

    def test_monitoring_rows_are_identical_for_every_block_size(self) -> None:
        ctx = self._ctx()
        features = _family_features(ctx)
        members = (_FAMILY[0], _FAMILY[2], _FAMILY[5], _FAMILY[7])
        index = [_FAMILY.index(x) for x in members]
        out = []
        for size in (2, 3, 32):
            source = _source(features[:, :, index], members, size)
            inputs = _scan(ctx, source, _params())
            out.append(ic_measure.compute_monitoring_rows(ctx, source, inputs, _params(), 1))
        assert out[0] == out[1] == out[2] and out[0]

    def test_the_identity_inputs_do_not_depend_on_the_block_size(self) -> None:
        ctx = self._ctx()
        features = _family_features(ctx)
        first = _scan(ctx, _source(features, _FAMILY, 2), _params())
        second = _scan(ctx, _source(features, _FAMILY, 32), _params())
        assert first.column_digests == second.column_digests
        assert first.features_key == second.features_key
        assert np.array_equal(first.complete["all"], second.complete["all"])

    def test_a_changed_column_moves_the_features_key(self) -> None:
        ctx = self._ctx()
        features = _family_features(ctx)
        base = _scan(ctx, _source(features, _FAMILY, 4), _params()).features_key
        features[3, 1, 6] += 1e-6
        assert _scan(ctx, _source(features, _FAMILY, 4), _params()).features_key != base

    def test_a_block_that_changed_between_passes_is_refused(self) -> None:
        ctx = self._ctx()
        features = _family_features(ctx)
        source = _source(features, _FAMILY, 4)
        inputs = _scan(ctx, source, _params())
        features[3, 1, 6] += 1e-6
        with pytest.raises(ValueError, match="changed between fetches"):
            ic_measure.compute_proposer_rows(ctx, source, inputs, _params(), (1,))


class TestSkippedBootstrapsKeepStoredRows:
    """The term structure bootstraps only its first horizon and monitoring bootstraps nothing;
    the stored rows are the rows of cells that were bootstrapped everywhere."""

    def test_proposer_rows_equal_those_built_from_fully_bootstrapped_cells(self) -> None:
        from src.intelligence.measure.proposer import propose

        ctx = _context()
        features = _family_features(ctx)
        horizons = (2, 1, 5)
        params = _params()
        rows = _proposer(ctx, features, _FAMILY, params, horizons, 4)
        full = {
            h: propose(features, _FAMILY, ctx.stack(h), params, present=ctx.present)
            for h in horizons
        }
        first = full[horizons[0]]
        term = TermStructure(
            features=_FAMILY,
            horizons=horizons,
            ic=np.stack([full[h].cell.ic for h in horizons], axis=1),
            n_obs=np.stack([full[h].cell.n_independent for h in horizons], axis=1),
            p_value=np.stack([full[h].cell.p_value for h in horizons], axis=1),
            peak_horizon=np.zeros(len(_FAMILY), dtype=int),
            proposer_cell=first.cell,
        )
        ends = {h: ic_measure._window_end(ctx.stack(h)) for h in horizons}
        reference = ic_measure._sorted_rows(
            ic_measure.proposer_rows("1d", term, first.bh_adjusted_p, first.passes_fdr, ends)
        )
        assert rows == reference and rows

    def test_monitoring_rows_equal_those_built_from_bootstrapped_cells(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from src.intelligence.measure import monitoring as measure_monitoring

        ctx = _context()
        features = _family_features(ctx)
        members = (_FAMILY[0], _FAMILY[2], _FAMILY[5])
        index = [_FAMILY.index(x) for x in members]
        source = _source(features[:, :, index], members, 2)
        rows = ic_measure.compute_monitoring_rows(
            ctx, source, _scan(ctx, source, _params()), _params(), 1
        )
        real = measure_monitoring.pooled_rank_ic

        def with_bootstrap(*args: Any, **kwargs: Any):
            kwargs["bootstrap"] = True
            return real(*args, **kwargs)

        monkeypatch.setattr(measure_monitoring, "pooled_rank_ic", with_bootstrap)
        reference = ic_measure.compute_monitoring_rows(
            ctx, source, _scan(ctx, source, _params()), _params(), 1
        )
        assert rows == reference and rows


class TestFamilyDigest:
    def test_adding_or_removing_a_feature_changes_it_and_order_does_not(self) -> None:
        params = _params()
        base = ic_measure.family_digest(("a", "b", "c"), params)
        assert ic_measure.family_digest(("c", "b", "a"), params) == base
        assert ic_measure.family_digest(("a", "b", "c", "d"), params) != base
        assert ic_measure.family_digest(("a", "b"), params) != base

    def test_a_computational_param_moves_it_and_an_operational_one_does_not(self) -> None:
        params = _params()
        base = ic_measure.family_digest(("a", "b"), params)
        assert (
            ic_measure.family_digest(("a", "b"), dataclasses.replace(params, symbol_chunk_size=3))
            == base
        )
        assert (
            ic_measure.family_digest(("a", "b"), dataclasses.replace(params, fdr_alpha=0.1)) != base
        )


def _tf_run(start: datetime = datetime(2026, 1, 1, tzinfo=UTC)) -> ic_measure.TfRun:
    apr = {"alpha.ic_measure.horizons": {"1d": [1, 2]}}
    horizons = (1, 2)
    return ic_measure.TfRun(
        tf="1d",
        apr=apr,
        params=_params(),
        horizons=horizons,
        start=start,
        oos_start=_OOS,
        chunk_rows=1000,
        bar_digests={"AAA": "1" * 64},
        snapshot={"k": 1},
    )


class TestUnitOwnsItsScope:
    def test_the_unit_names_no_feature_and_no_symbol_and_its_writer_has_no_block_index(
        self,
    ) -> None:
        ctx = _context()
        for job in ic_measure._ALL_JOBS:
            spec = ic_measure._spec(job, _tf_run(), ctx, ic_measure._identity(job, {}, {}, {}))
            assert spec.writer == f"ic_measure.{job}"
            assert set(spec.replace_where) == {"tf", "symbol", "regime_scope"}

    def test_the_unit_key_ignores_symbols_and_window_but_not_scope(self) -> None:
        ctx = _context()
        identity = ic_measure._identity("proposer", {}, {}, {})
        one = ic_measure._spec("proposer", _tf_run(), ctx, identity)
        other = ic_measure._spec(
            "proposer", _tf_run(datetime(2026, 1, 5, tzinfo=UTC)), ctx, identity
        )
        assert one.unit_key == other.unit_key
        assert one.batch_key != other.batch_key  # the window is part of the batch identity
        scope = ic_measure._spec(
            "regime_volatility",
            _tf_run(),
            ctx,
            ic_measure._identity("regime_volatility", {}, {}, {}),
        )
        assert scope.unit_key != one.unit_key

    def test_the_run_id_reaches_every_jobs_spec_outside_its_identity(self) -> None:
        """186-30: the run object carries --run-id onto every unit's spec; the unit and batch
        keys are the same with and without it, so a resumed unit keeps its identity."""
        ctx = _context()
        run_id = "1b4e28ba-2fa1-11d2-883f-0016d3cca427"
        tagged_run = dataclasses.replace(_tf_run(), run_id=run_id)
        for job in ic_measure._ALL_JOBS:
            identity = ic_measure._identity(job, {}, {}, {})
            tagged = ic_measure._spec(job, tagged_run, ctx, identity)
            plain = ic_measure._spec(job, _tf_run(), ctx, identity)
            assert tagged.run_id == run_id and plain.run_id is None
            assert (tagged.unit_key, tagged.batch_key) == (plain.unit_key, plain.batch_key)

    def test_the_unit_key_is_job_writer_and_job_replace_where(self) -> None:
        """The canary gate resolves a cell's unit from these two functions; they are the unit."""
        ctx = _context()
        for job in ic_measure._ALL_JOBS:
            spec = ic_measure._spec(job, _tf_run(), ctx, ic_measure._identity(job, {}, {}, {}))
            assert spec.writer == ic_measure.job_writer(job)
            assert dict(spec.replace_where) == ic_measure.job_replace_where(job, "1d")

    def test_the_cli_takes_a_canonical_run_id_and_refuses_anything_else(self) -> None:
        run_id = "1b4e28ba-2fa1-11d2-883f-0016d3cca427"
        assert ic_measure._parse_args([]).run_id is None
        assert ic_measure._parse_args(["--run-id", run_id.upper()]).run_id == run_id
        with pytest.raises(SystemExit):
            ic_measure._parse_args(["--run-id", "run-7"])

    def test_the_identity_holds_the_job_the_shared_inputs_and_the_jobs_own(self) -> None:
        identity = ic_measure._identity(
            "regime_volatility", {"bars": {"A": "x"}}, {"family": "f"}, {"labels": "l"}
        )
        assert identity == {
            "job": "regime_volatility",
            "bars": {"A": "x"},
            "family": "f",
            "labels": "l",
        }


# ---------------------------------------------------------------------------
# Unit execution: skip, replace, dry run
# ---------------------------------------------------------------------------


def _spec() -> Any:
    from services.batch_support.bulk_load import BulkLoadSpec

    return BulkLoadSpec(
        writer="ic_measure.proposer",
        target_table="feature_ic_scores",
        time_column="training_window_end",
        tf="1d",
        range_start=datetime(2026, 1, 1, tzinfo=UTC),
        range_end=_OOS,
        symbols=_SYMBOLS,
        code_key="a" * 64,
        apr_snapshot={"k": 1},
        input_digest="b" * 64,
        replace_where={
            "tf": "1d",
            "symbol": "POOLED",
            "regime_scope": "unstratified",
            "feature_name": ["f0"],
        },
    )


def _good_row() -> tuple:
    cols = {name: i for i, name in enumerate(ic_measure.COLUMNS)}
    row: list[Any] = [None] * len(ic_measure.COLUMNS)
    row[cols["training_window_end"]] = datetime(2026, 2, 1, tzinfo=UTC)
    return tuple(row)


class _Write:
    def connection(self) -> object:
        return object()


class TestExecuteUnit:
    def _unit(self, compute) -> ic_measure.UnitPlan:
        return ic_measure.UnitPlan(job="proposer", spec=_spec(), compute=compute)

    def test_completed_identity_skips_before_any_ic_is_computed(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls: list[str] = []
        monkeypatch.setattr(
            ic_measure, "completed_provenance_batch", lambda conn, spec: {"row_count": 7}
        )
        outcome = ic_measure.execute_unit(
            self._unit(lambda: calls.append("compute") or []), FakeConn(), None, _OOS, dry_run=False
        )
        assert outcome.status == "skipped" and calls == []
        spec = _spec()
        assert (outcome.batch_key, outcome.unit_key) == (spec.batch_key, spec.unit_key)

    def test_a_unit_completed_by_another_session_mid_window_is_not_reported_as_skipped(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path
    ) -> None:
        """The corpus rerun adopts only `skipped` (186-31): a unit another writer completed
        between this run's check and its lock is `skipped_concurrent`."""
        import json as _json

        monkeypatch.setattr(ic_measure, "completed_provenance_batch", lambda conn, spec: None)
        monkeypatch.setattr(ic_measure, "prior_completed_unit", lambda conn, spec: False)
        monkeypatch.setattr(
            ic_measure,
            "bulk_load",
            lambda conn, spec, columns, rows, **kw: BulkLoadResult(spec.batch_key, "skipped", 0, 0),
        )
        outcome = ic_measure.execute_unit(
            self._unit(lambda: [_good_row()]), FakeConn(), _Write(), _OOS, dry_run=False
        )
        assert outcome.status == "skipped_concurrent"
        path = tmp_path / "report.json"
        ic_measure.write_outcome_report(path, [outcome], ["x: boom"])
        report = _json.loads(path.read_text())
        assert report["outcomes"][0]["status"] == "skipped_concurrent"
        assert report["outcomes"][0]["batch_key"] == _spec().batch_key
        assert report["failures"] == ["x: boom"]

    def test_changed_identity_with_a_prior_completed_unit_replaces(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        captured: dict[str, Any] = {}
        monkeypatch.setattr(ic_measure, "completed_provenance_batch", lambda conn, spec: None)
        monkeypatch.setattr(ic_measure, "prior_completed_unit", lambda conn, spec: True)

        def fake_bulk_load(conn, spec, columns, rows, **kwargs):
            captured.update(kwargs, spec=spec, rows=list(rows))
            return BulkLoadResult(
                spec.batch_key, "loaded", len(captured["rows"]), 0, rows_replaced=3
            )

        monkeypatch.setattr(ic_measure, "bulk_load", fake_bulk_load)
        outcome = ic_measure.execute_unit(
            self._unit(lambda: [_good_row()]), FakeConn(), _Write(), _OOS, dry_run=False
        )
        assert outcome.status == "replaced" and outcome.rows == 1
        assert captured["spec"].replace_where["regime_scope"] == "unstratified"

    def test_a_unit_with_no_prior_batch_is_loaded_through_the_same_replace_path(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        captured: dict[str, Any] = {}
        monkeypatch.setattr(ic_measure, "completed_provenance_batch", lambda conn, spec: None)
        monkeypatch.setattr(ic_measure, "prior_completed_unit", lambda conn, spec: False)

        def fake_bulk_load(conn, spec, columns, rows, **kwargs):
            captured.update(kwargs)
            return BulkLoadResult(spec.batch_key, "loaded", 1, 0)

        monkeypatch.setattr(ic_measure, "bulk_load", fake_bulk_load)
        outcome = ic_measure.execute_unit(
            self._unit(lambda: [_good_row()]), FakeConn(), _Write(), _OOS, dry_run=False
        )
        assert outcome.status == "loaded"
        assert "replace_where" not in captured and "compress_before" not in captured

    def test_dry_run_reports_without_calling_bulk_load(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(ic_measure, "completed_provenance_batch", lambda conn, spec: None)
        monkeypatch.setattr(ic_measure, "prior_completed_unit", lambda conn, spec: True)
        monkeypatch.setattr(
            ic_measure, "bulk_load", lambda *a, **k: pytest.fail("bulk_load called in a dry run")
        )
        outcome = ic_measure.execute_unit(
            self._unit(lambda: [_good_row(), _good_row()]), FakeConn(), None, _OOS, dry_run=True
        )
        assert outcome.status == "would_replace" and outcome.rows == 2

    def test_dry_run_skip_and_load_statuses(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            ic_measure, "completed_provenance_batch", lambda conn, spec: {"row_count": 1}
        )
        assert (
            ic_measure.execute_unit(
                self._unit(lambda: []), FakeConn(), None, _OOS, dry_run=True
            ).status
            == "would_skip"
        )
        monkeypatch.setattr(ic_measure, "completed_provenance_batch", lambda conn, spec: None)
        monkeypatch.setattr(ic_measure, "prior_completed_unit", lambda conn, spec: False)
        assert (
            ic_measure.execute_unit(
                self._unit(lambda: [_good_row()]), FakeConn(), None, _OOS, dry_run=True
            ).status
            == "would_load"
        )

    def test_a_row_reaching_oos_start_writes_nothing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(ic_measure, "completed_provenance_batch", lambda conn, spec: None)
        monkeypatch.setattr(ic_measure, "prior_completed_unit", lambda conn, spec: False)
        monkeypatch.setattr(
            ic_measure,
            "bulk_load",
            lambda *a, **k: pytest.fail("bulk_load called for a refused unit"),
        )
        cols = {name: i for i, name in enumerate(ic_measure.COLUMNS)}
        row = list(_good_row())
        row[cols["training_window_end"]] = _OOS
        with pytest.raises(ValueError, match="oos_start"):
            ic_measure.execute_unit(
                self._unit(lambda: [tuple(row)]), FakeConn(), _Write(), _OOS, dry_run=False
            )


class TestBarDigestBracket:
    def test_changed_symbols_refuse_the_tf_naming_them(self) -> None:
        before = {"AAA": "1" * 64, "BBB": "2" * 64}
        after = {"AAA": "1" * 64, "BBB": "3" * 64}
        with pytest.raises(ValueError, match="BBB"):
            ic_measure.check_bar_digests(before, after, ("AAA", "BBB"), allow_absent=False)

    def test_absent_symbols_refuse_a_real_run_but_not_when_allowed(self) -> None:
        from services.batch_support.digests import BAR_DIGEST_ABSENT_SYMBOL

        same = {"AAA": BAR_DIGEST_ABSENT_SYMBOL, "BBB": "2" * 64}
        used = ("AAA", "BBB")
        with pytest.raises(ValueError, match="AAA"):
            ic_measure.check_bar_digests(same, same, used, allow_absent=False)
        assert ic_measure.check_bar_digests(same, same, used, allow_absent=True) == ["AAA"]

    def test_unchanged_present_digests_pass(self) -> None:
        same = {"AAA": "1" * 64}
        assert ic_measure.check_bar_digests(same, dict(same), ("AAA",), allow_absent=False) == []

    def test_only_symbols_the_panels_used_can_block_a_real_run(self) -> None:
        """A universe symbol with no tradeable bars has no panel column and no digest row; it
        cannot affect an IC, so it must not refuse the run. A used symbol with no row still does."""
        from services.batch_support.digests import BAR_DIGEST_ABSENT_SYMBOL

        digests = {"NOBARS": BAR_DIGEST_ABSENT_SYMBOL, "AAA": "1" * 64}
        assert ic_measure.check_bar_digests(digests, digests, ("AAA",), allow_absent=False) == []
        with pytest.raises(ValueError, match="NOBARS"):
            ic_measure.check_bar_digests(digests, digests, ("AAA", "NOBARS"), allow_absent=False)

    def test_a_change_in_an_unused_symbol_is_not_the_panels_concern(self) -> None:
        before = {"AAA": "1" * 64, "NOBARS": "2" * 64}
        after = {"AAA": "1" * 64, "NOBARS": "3" * 64}
        assert ic_measure.check_bar_digests(before, after, ("AAA",), allow_absent=False) == []


class TestBlockFetchCounts:
    """The family is streamed once per run to build the identity and once more inside a unit that
    computes (the concurrent-change guard); a run that skips every unit streams it once."""

    def _units(self, monkeypatch: pytest.MonkeyPatch, jobs: list[str], members: list[str]):
        from collections import Counter

        ctx = _context()
        features = _family_features(ctx)
        ts, sym = _keys()
        n, m = len(ctx.grid.timestamps), len(ctx.grid.symbols)
        flat = features.reshape(n * m, len(_FAMILY))
        keys = ic_measure.LongForm(ts, sym, np.zeros((len(ts), 0)))
        fetched: Counter = Counter()

        def fake_fetch(conn, table, tf, symbols, start, end, columns, chunk_rows, *, text=False):
            if text:
                label = np.where(np.arange(n)[:, None] % 3 == 0, "high", "low")
                labels = np.broadcast_to(label, (n, m)).reshape(-1, 1).astype("<U8")
                return ic_measure.LongForm(ts, sym, labels)
            fetched.update(columns)
            index = [_FAMILY.index(c) for c in columns]
            return ic_measure.LongForm(ts, sym, flat[:, index])

        monkeypatch.setattr(ic_measure, "fetch_long_form", fake_fetch)
        args = argparse.Namespace(
            feature_table="feature_vectors",
            members=members,
            dry_run=True,
            allow_absent_digests=True,
        )
        runner = ic_measure.IcMeasure(args, "x")
        run = dataclasses.replace(
            _tf_run(),
            params=_params(),
            apr={"alpha.ic.feature_block_columns": 4, "alpha.ic_measure.horizons": {"1d": [1, 2]}},
            horizons=(1, 2),
        )
        units = list(runner._units(None, run, ctx, list(_FAMILY), keys, jobs))
        return units, fetched

    @staticmethod
    def _execute(units, monkeypatch: pytest.MonkeyPatch, *, completed: bool) -> None:
        monkeypatch.setattr(
            ic_measure, "completed_provenance_batch", lambda conn, spec: {} if completed else None
        )
        monkeypatch.setattr(ic_measure, "prior_completed_unit", lambda conn, spec: False)
        for unit in units:
            ic_measure.execute_unit(unit, FakeConn(), None, _OOS, dry_run=True)

    def test_a_run_that_skips_every_unit_fetches_each_column_once(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        members = [_FAMILY[0], _FAMILY[2]]
        units, fetched = self._units(monkeypatch, ["proposer", "monitoring"], members)
        self._execute(units, monkeypatch, completed=True)
        assert set(fetched) == set(_FAMILY) and set(fetched.values()) == {1}, fetched

    def test_monitoring_alone_fetches_its_members_once_when_it_skips(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        members = [_FAMILY[0], _FAMILY[2]]
        units, fetched = self._units(monkeypatch, ["monitoring"], members)
        self._execute(units, monkeypatch, completed=True)
        assert dict(fetched) == {m: 1 for m in members}

    def test_the_monitoring_identity_is_the_same_whether_or_not_the_family_was_scanned(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        members = [_FAMILY[0], _FAMILY[2]]
        with_family, _ = self._units(monkeypatch, ["proposer", "monitoring"], members)
        alone, _ = self._units(monkeypatch, ["monitoring"], members)
        a = next(u for u in with_family if u.job == "monitoring")
        b = next(u for u in alone if u.job == "monitoring")
        assert a.spec.input_digest == b.spec.input_digest
        assert a.spec.batch_key == b.spec.batch_key

    def test_a_computing_unit_fetches_each_of_its_columns_at_most_twice(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        units, fetched = self._units(monkeypatch, ["proposer"], [])
        self._execute(units, monkeypatch, completed=False)
        assert set(fetched) == set(_FAMILY) and set(fetched.values()) == {2}, fetched

    def test_computing_units_add_one_verifying_fetch_each_and_monitoring_adds_no_scan(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        members = [_FAMILY[0], _FAMILY[2]]
        units, fetched = self._units(monkeypatch, ["proposer", "monitoring"], members)
        self._execute(units, monkeypatch, completed=False)
        # family scan + proposer compute + monitoring compute for a member, never a member scan
        assert {fetched[m] for m in members} == {3}
        assert {fetched[n] for n in _FAMILY if n not in members} == {2}


class TestAbsentDigestTolerance:
    """A real run refuses symbols with no bar digest; a dry run and the explicit flag accept them.
    The rule lives in one place."""

    @staticmethod
    def _allows(**flags: bool) -> bool:
        args = argparse.Namespace(dry_run=False, allow_absent_digests=False)
        for name, value in flags.items():
            setattr(args, name, value)
        return ic_measure.IcMeasure(args, "postgresql://unused").allow_absent_digests

    def test_only_a_dry_run_or_the_flag_tolerates_absent_digests(self) -> None:
        assert self._allows() is False
        assert self._allows(dry_run=True) is True
        assert self._allows(allow_absent_digests=True) is True

    def test_the_sentinel_is_the_one_bar_content_digests_returns(self) -> None:
        from services.batch_support.digests import BAR_DIGEST_ABSENT_SYMBOL, bar_content_digests

        conn = FakeConn(rows_responder([]))
        digests = bar_content_digests(conn, "1d", ["SPY"], _OOS.replace(year=2025), _OOS)
        assert digests == {"SPY": BAR_DIGEST_ABSENT_SYMBOL}


class TestTfContext:
    def test_a_context_is_immutable_and_built_once_from_the_grid(self) -> None:
        ctx = _context()
        with pytest.raises(dataclasses.FrozenInstanceError):
            ctx.present = np.zeros((0, 0), dtype=bool)
        n, m = len(ctx.grid.timestamps), len(ctx.grid.symbols)
        assert ctx.present.shape == (n, m) and ctx.present.all()
        assert "slot_horizon" not in ic_measure.make_tf_context.__code__.co_varnames
        assert ctx.stack(1) is ctx.stack(1)  # the stack cache still works on a frozen context


class TestSourceIdentifiers:
    def test_the_label_source_is_derived_from_the_label_column(self) -> None:
        assert ic_measure._LABEL_SOURCE == f"feature_vectors.{ic_measure._LABEL_COLUMN}"

    def test_a_tf_run_is_a_frozen_bundle_of_what_the_units_share(self) -> None:
        names = {f.name for f in dataclasses.fields(ic_measure.TfRun)}
        assert {"tf", "apr", "params", "horizons", "start", "oos_start", "chunk_rows"} <= names
        assert {"bar_digests", "snapshot"} <= names
        assert ic_measure.TfRun.__dataclass_params__.frozen


class TestMonitoringNeedsMembers:
    def test_monitoring_without_members_has_no_units(self) -> None:
        assert ic_measure.active_jobs(["proposer", "monitoring"], []) == ["proposer"]
        assert ic_measure.active_jobs(["monitoring"], []) == []
        assert ic_measure.active_jobs(["monitoring"], ["f0"]) == ["monitoring"]

    def test_unknown_job_raises(self) -> None:
        with pytest.raises(ValueError, match="nope"):
            ic_measure.active_jobs(["nope"], [])


class TestSourceLints:
    def test_no_direct_writes_or_star_selects(self) -> None:
        source = (_REPO / "services" / "ic_measure.py").read_text()
        assert not re.search(
            r"INSERT INTO feature_ic_scores|UPDATE feature_ic_scores|executemany", source
        )
        assert "bulk_load(" in source
        assert "SELECT *" not in source


# ---------------------------------------------------------------------------
# Code key: the hashed modules equal an independently computed import closure
# ---------------------------------------------------------------------------


def _bytecode_closure(entries: tuple[str, ...], own: tuple[str, ...]) -> set[str]:
    """Slow independent walk: IMPORT_NAME instructions of the compiled code (a different
    mechanism from the ast walk in src.core.code_identity), following modules, hashing a package
    as its __init__ without following it, adding every ancestor package. A name taken from a
    package resolves to the module that defines it (`obj.__module__`, again a different
    mechanism from the ast read of the __init__), and an I/O-boundary module is not followed."""
    import dis
    import importlib.util
    import types

    from src.core.code_identity import IO_BOUNDARY_MODULES as io_boundary

    roots = ("src", "services")

    def spec(name: str):
        return importlib.util.find_spec(name)

    def imports_of(name: str) -> set[str]:
        origin = spec(name).origin
        code = compile(Path(origin).read_text(), origin, "exec")
        package = (
            name if spec(name).submodule_search_locations is not None else name.rpartition(".")[0]
        )
        found: set[str] = set()
        stack: list[types.CodeType] = [code]
        while stack:
            current = stack.pop()
            consts: list[Any] = []
            for ins in dis.get_instructions(current):
                if ins.opname in ("LOAD_CONST", "LOAD_SMALL_INT"):  # 3.14 loads small ints apart
                    consts.append(ins.argval)
                    if isinstance(ins.argval, types.CodeType):
                        stack.append(ins.argval)
                elif ins.opname == "IMPORT_NAME":
                    level, fromlist = consts[-2], consts[-1]
                    base = (
                        importlib.util.resolve_name("." * level + ins.argval, package)
                        if level
                        else ins.argval
                    )
                    if base.partition(".")[0] not in roots:
                        continue
                    found.add(base)
                    if spec(base).submodule_search_locations is not None:
                        for item in fromlist or ():
                            try:
                                sub = spec(f"{base}.{item}")
                            except (ModuleNotFoundError, ValueError):
                                sub = None
                            if sub is not None:
                                found.add(f"{base}.{item}")
                                continue
                            defined_in = getattr(
                                getattr(importlib.import_module(base), item, None), "__module__", ""
                            )
                            if defined_in.partition(".")[0] in roots and defined_in != base:
                                found.add(defined_in)
        return found

    seen: set[str] = set()
    todo = list(entries)
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        if spec(name).submodule_search_locations is None and name not in io_boundary:
            todo.extend(imports_of(name))
    out = seen | set(own)
    for name in list(out):
        parts = name.split(".")
        out.update(".".join(parts[:i]) for i in range(1, len(parts)) if parts[0] in roots)
    return {n for n in out if spec(n).origin is not None}  # a namespace package has no file


class TestCodeKeyClosure:
    @pytest.mark.parametrize("job", ic_measure._ALL_JOBS)
    def test_hashed_modules_equal_the_independently_walked_import_closure(self, job: str) -> None:
        entries = (*ic_measure._COMMON_ENTRIES, *ic_measure._JOB_ENTRIES[job])
        expected = _bytecode_closure(entries, ic_measure._OWN_MODULES)
        assert set(ic_measure.job_code_modules(job)) == expected

    def test_every_batch_support_import_is_hashed_or_reviewed(self) -> None:
        """A batch_support module that decides what a unit is (its batch key, adoption and input
        digests) must be in the key; any other must be named in _UNHASHED_BATCH_SUPPORT with its
        reason, so a new import cannot silently stay outside both."""
        import ast

        tree = ast.parse(Path(ic_measure.__file__).read_text())
        imported = {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
            and node.module
            and node.module.startswith("services.batch_support")
        }
        classified = set(ic_measure._OWN_MODULES) | set(ic_measure._UNHASHED_BATCH_SUPPORT)
        assert imported <= classified, sorted(imported - classified)
        assert set(ic_measure._UNHASHED_BATCH_SUPPORT) <= imported
        assert all(r.strip() for r in ic_measure._UNHASHED_BATCH_SUPPORT.values())
        for job in ic_measure._ALL_JOBS:
            assert {
                "services.batch_support.bulk_load",
                "services.batch_support.digests",
            } <= set(ic_measure.job_code_modules(job)), job

    def test_infrastructure_that_cannot_reach_a_value_is_not_in_a_compute_key(self) -> None:
        for job in ic_measure._ALL_JOBS:
            mods = set(ic_measure.job_code_modules(job))
            assert "src.core.database_manager" in mods  # registered by name
            assert not {"src.observability.metrics", "src.core.tier_aliases"} & mods, job

    def test_the_target_path_modules_the_hand_list_missed_are_hashed(self) -> None:
        for job in ic_measure._ALL_JOBS:
            mods = set(ic_measure.job_code_modules(job))
            assert {
                "src.intelligence.research.store",
                "src.intelligence.research.dividends",
                "src.core.market_calendar",
                "src.intelligence.statistics.ic_math",
            } <= mods, job

    def test_jobs_are_scoped_a_proposer_module_is_not_in_the_monitoring_key(self) -> None:
        assert "src.intelligence.measure.proposer" in ic_measure.job_code_modules("proposer")
        assert "src.intelligence.measure.proposer" not in ic_measure.job_code_modules("monitoring")
        assert "src.intelligence.measure.monitoring" not in ic_measure.job_code_modules("proposer")

    def test_editing_a_closure_module_moves_the_key_and_an_outside_module_does_not(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from src.core import code_identity

        real = code_identity.source_path
        edited: dict[str, bytes] = {}

        def patched(name: str) -> Path:
            if name in edited:
                path = Path(__file__).parent / f"_edit_{name}.py"
                path.write_bytes(edited[name])
                created.append(path)
                return path
            return real(name)

        created: list[Path] = []
        monkeypatch.setattr(code_identity, "source_path", patched)
        try:
            base = ic_measure.job_code_key("proposer")
            for name, moves in (
                ("src.intelligence.research.store", True),
                ("src.core.market_calendar", True),
                ("src.intelligence.measure.monitoring", False),  # outside the proposer closure
                ("src.core.database_manager", False),  # an I/O boundary: hashed by name only
                ("src.observability.metrics", False),  # telemetry
            ):
                edited.clear()
                edited[name] = real(name).read_bytes() + b"\nEDIT = 1\n"
                assert (ic_measure.job_code_key("proposer") != base) is moves, name
        finally:
            for path in created:
                path.unlink(missing_ok=True)


class TestCellSpool:
    """Todo 668: a unit's finished cells survive a kill and give the same rows as a clean run."""

    def _setup(self):
        ctx = _context()
        features = _family_features(ctx)
        n, m = len(ctx.grid.timestamps), len(ctx.grid.symbols)
        labels = np.where(np.arange(n)[:, None] % 3 == 0, "high", "low").astype("<U8")
        labels = np.broadcast_to(labels, (n, m)).copy()
        return ctx, features, labels

    def _jobs(self, ctx, features, labels, spool, fetch_hook=None):
        """The three jobs' rows over blocks of 4 (three blocks for the family, one for members)."""
        from services.batch_support.cell_spool import CellSpool  # noqa: F401  (type of spool)

        def source(feats, names, size):
            base = _source(feats, names, size)
            if fetch_hook is None:
                return base
            return ic_measure.FeatureSource(
                base.blocks, lambda block: (fetch_hook(block), base.fetch(block))[1]
            )

        fam = source(features, _FAMILY, 4)
        fam_inputs = _scan(ctx, _source(features, _FAMILY, 4), _params(), labels=labels)
        members = (_FAMILY[0], _FAMILY[2], _FAMILY[5])
        idx = [_FAMILY.index(x) for x in members]
        mem = source(features[:, :, idx], members, 2)
        mem_inputs = _scan(ctx, _source(features[:, :, idx], members, 2), _params())
        return {
            "proposer": ic_measure.compute_proposer_rows(
                ctx, fam, fam_inputs, _params(), (1, 2), spool
            ),
            "disclosure": ic_measure.compute_disclosure_rows(
                ctx, fam, fam_inputs, labels, _params(), (1, 2), spool
            ),
            "monitoring": ic_measure.compute_monitoring_rows(
                ctx, mem, mem_inputs, _params(), 1, spool
            ),
        }

    def test_a_rerun_on_the_spool_loads_every_cell_and_gives_identical_rows(self, tmp_path) -> None:
        from services.batch_support.cell_spool import CellSpool

        ctx, features, labels = self._setup()
        reference = self._jobs(ctx, features, labels, None)
        assert all(reference.values())
        spool = CellSpool(tmp_path, "a" * 64)
        assert self._jobs(ctx, features, labels, spool) == reference  # computes and stores
        fetched: list[tuple] = []
        again = self._jobs(ctx, features, labels, spool, fetch_hook=fetched.append)
        assert again == reference  # element for element, floats bit for bit
        assert fetched == []  # every cell came from the spool: no block was fetched

    def test_a_kill_mid_unit_resumes_to_the_uninterrupted_rows(self, tmp_path) -> None:
        from services.batch_support.cell_spool import CellSpool

        ctx, features, labels = self._setup()
        reference = self._jobs(ctx, features, labels, None)
        spool = CellSpool(tmp_path, "b" * 64)
        seen: list[tuple] = []

        def die_on_third_block(block) -> None:
            seen.append(tuple(block))
            if len(seen) == 3:
                raise KeyboardInterrupt("killed")

        with pytest.raises(KeyboardInterrupt):
            self._jobs(ctx, features, labels, spool, fetch_hook=die_on_third_block)
        stored = len(list(spool.directory.glob("*.npz")))
        assert stored == 2  # the two finished blocks are on disk
        resumed: list[tuple] = []
        assert self._jobs(ctx, features, labels, spool, fetch_hook=resumed.append) == reference
        assert len(resumed) < 9  # fewer block fetches than a clean run needs

    def test_a_partial_write_is_a_miss_and_recomputes(self, tmp_path) -> None:
        from services.batch_support.cell_spool import CellSpool

        ctx, features, labels = self._setup()
        reference = self._jobs(ctx, features, labels, None)
        spool = CellSpool(tmp_path, "c" * 64)
        spool.directory.mkdir(parents=True)
        (spool.directory / "deadbeef.npz.4242.tmp").write_bytes(b"half a file")  # a killed write
        assert self._jobs(ctx, features, labels, spool) == reference
        for path in spool.directory.glob("*.npz"):  # now corrupt every final file
            path.write_bytes(path.read_bytes()[:40])
        assert self._jobs(ctx, features, labels, spool) == reference

    def test_another_unit_or_other_names_never_read_a_cell(self, tmp_path) -> None:
        from services.batch_support.cell_spool import CellSpool

        spool = CellSpool(tmp_path, "d" * 64)
        spool.store("proposer-0", ("f0", "f1"), {"x": np.arange(3.0)})
        assert spool.load("proposer-0", ("f0", "f1"))["x"].tolist() == [0.0, 1.0, 2.0]
        assert spool.load("proposer-0", ("f0", "f2")) is None  # a different block
        assert spool.load("proposer-1", ("f0", "f1")) is None  # a different cell
        assert CellSpool(tmp_path, "e" * 64).load("proposer-0", ("f0", "f1")) is None  # a unit
        with pytest.raises(ValueError):
            spool.store("proposer-0", ("f0",), {"__names__": np.zeros(1)})
        with pytest.raises(ValueError):
            CellSpool(tmp_path, "../x")

    def test_a_loaded_unit_removes_its_spool_and_a_failed_one_keeps_it(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path
    ) -> None:
        from services.batch_support.cell_spool import CellSpool

        spool = CellSpool(tmp_path, _spec().batch_key)
        spool.store("proposer-0", ("f0",), {"x": np.zeros(1)})
        unit = ic_measure.UnitPlan(
            job="proposer", spec=_spec(), compute=lambda: [_good_row()], spool=spool
        )
        monkeypatch.setattr(ic_measure, "completed_provenance_batch", lambda conn, spec: None)
        monkeypatch.setattr(ic_measure, "prior_completed_unit", lambda conn, spec: False)

        def boom(*args, **kwargs):
            raise RuntimeError("write failed")

        monkeypatch.setattr(ic_measure, "bulk_load", boom)
        with pytest.raises(RuntimeError):
            ic_measure.execute_unit(unit, FakeConn(), _Write(), _OOS, dry_run=False)
        assert spool.directory.exists()  # a failed write keeps the cells for the resume
        monkeypatch.setattr(
            ic_measure,
            "bulk_load",
            lambda conn, spec, columns, rows, **kw: BulkLoadResult(spec.batch_key, "loaded", 1, 0),
        )
        ic_measure.execute_unit(unit, FakeConn(), _Write(), _OOS, dry_run=False)
        assert not spool.directory.exists()
        spool.store("proposer-0", ("f0",), {"x": np.zeros(1)})  # a unit another session finished
        monkeypatch.setattr(
            ic_measure,
            "bulk_load",
            lambda conn, spec, columns, rows, **kw: BulkLoadResult(spec.batch_key, "skipped", 0, 0),
        )
        outcome = ic_measure.execute_unit(unit, FakeConn(), _Write(), _OOS, dry_run=False)
        assert outcome.status == "skipped_concurrent" and not spool.directory.exists()

    def test_a_cell_that_reads_back_but_does_not_decode_is_recomputed(self, tmp_path) -> None:
        from services.batch_support.cell_spool import CellSpool

        spool = CellSpool(tmp_path, "f" * 64)
        spool.store("cell-0", ("f0",), {"unrelated": np.zeros(2)})  # right names, wrong fields
        value = ic_measure._cached(
            spool,
            "cell-0",
            ("f0",),
            lambda: "built",
            lambda v: {"x": np.zeros(1)},
            lambda a: a["x"],
        )
        assert value == "built" and spool.load("cell-0", ("f0",))["x"].tolist() == [0.0]


class TestChunkedProposer:
    """todo 667: the proposer unit over time chunks equals the dense unit, rows and digests."""

    @pytest.mark.parametrize("rows", [2, 7, 1000])
    def test_rows_and_digests_equal_the_dense_path(self, rows):
        ctx = _context(skip=(5, 1))
        names = ("a", "b", "c", "d", "e")
        rng = np.random.default_rng(11)
        features = rng.normal(size=(len(ctx.grid.timestamps), len(ctx.grid.symbols), len(names)))
        features[rng.random(features.shape) < 0.05] = np.nan
        params = _params()
        horizons = (1, 2)
        dense = _source(features, names, 3)
        dense_inputs = _scan(ctx, dense, params)
        want = ic_measure.compute_proposer_rows(ctx, dense, dense_inputs, params, horizons)
        index = {n: i for i, n in enumerate(names)}
        chunked_source = ic_measure.ChunkedFeatureSource(
            dense.blocks,
            lambda block, a, b: features[a:b][:, :, [index[n] for n in block]],
            rows,
        )
        inputs = ic_measure.scan_family_chunked(chunked_source, ctx, params)
        assert inputs.column_digests == dense_inputs.column_digests
        assert inputs.features_key == dense_inputs.features_key
        assert np.array_equal(
            inputs.complete[ic_measure.ALL_ROWS], dense_inputs.complete[ic_measure.ALL_ROWS]
        )
        got = ic_measure.compute_proposer_rows_chunked(
            ctx, chunked_source, inputs, params, horizons
        )
        assert got == want

    def test_a_column_that_moves_between_passes_stops_the_run(self):
        ctx = _context()
        names = ("a", "b")
        features = np.random.default_rng(1).normal(
            size=(len(ctx.grid.timestamps), len(ctx.grid.symbols), 2)
        )
        moved = {"on": False}

        def fetch(block, a, b):
            out = features[a:b].copy()
            if moved["on"]:  # after the scan, a value changes
                out[0, 0, 0] += 1.0
            return out

        source = ic_measure.ChunkedFeatureSource((names,), fetch, 5)
        params = _params()
        inputs = ic_measure.scan_family_chunked(source, ctx, params)
        moved["on"] = True
        with pytest.raises(ValueError, match="changed between fetches"):
            ic_measure.compute_proposer_rows_chunked(ctx, source, inputs, params, (1,))


class TestChunkedDisclosure:
    """todo 667: the regime_volatility unit over time chunks equals the dense unit."""

    @pytest.mark.parametrize("rows", [2, 9, 1000])
    def test_rows_scan_and_label_digest_equal_the_dense_path(self, rows):
        ctx = _context(skip=(4, 2))
        names = ("a", "b", "c", "d")
        n, m = len(ctx.grid.timestamps), len(ctx.grid.symbols)
        rng = np.random.default_rng(21)
        features = rng.normal(size=(n, m, len(names)))
        features[rng.random(features.shape) < 0.05] = np.nan
        labels = rng.choice(np.array(["high", "low", "mid", ""]), size=(n, m)).astype("<U4")
        params = _params()
        horizons = (1, 2)
        dense = _source(features, names, 2)
        dense_inputs = _scan(ctx, dense, params, labels=labels)
        want = ic_measure.compute_disclosure_rows(
            ctx, dense, dense_inputs, labels, params, horizons
        )
        index = {n_: i for i, n_ in enumerate(names)}
        source = ic_measure.ChunkedFeatureSource(
            dense.blocks, lambda block, a, b: features[a:b][:, :, [index[x] for x in block]], rows
        )
        chunk_labels = ic_measure.read_labels_chunked(ctx, lambda a, b: labels[a:b], rows)
        assert chunk_labels.key == ic_measure.labels_digest(labels)
        inputs = ic_measure.scan_family_chunked(source, ctx, params, chunk_labels, proposer=False)
        assert inputs.column_digests == dense_inputs.column_digests
        assert set(inputs.complete) == {k for k in dense_inputs.complete if k.startswith("label:")}
        for key, mask in inputs.complete.items():
            assert np.array_equal(mask, dense_inputs.complete[key]), key
        got = ic_measure.compute_disclosure_rows_chunked(
            ctx, source, inputs, chunk_labels, params, horizons
        )
        assert got == want


class TestChunkedMonitoring:
    """todo 667: the monitoring unit over windows streamed one at a time equals the dense unit."""

    @pytest.mark.parametrize("rows", [2, 1000])
    def test_rows_equal_the_dense_path(self, rows):
        ctx = _context(skip=(6, 0))
        names = ("a", "b", "c")
        n, m = len(ctx.grid.timestamps), len(ctx.grid.symbols)
        rng = np.random.default_rng(33)
        features = rng.normal(size=(n, m, len(names)))
        features[rng.random(features.shape) < 0.05] = np.nan
        params = _params()
        dense = _source(features, names, 3)
        inputs = _scan(ctx, dense, params)
        want = ic_measure.compute_monitoring_rows(ctx, dense, inputs, params, 1)
        index = {x: i for i, x in enumerate(names)}
        source = ic_measure.ChunkedFeatureSource(
            dense.blocks, lambda block, a, b: features[a:b][:, :, [index[x] for x in block]], rows
        )
        chunk_inputs = ic_measure.scan_family_chunked(source, ctx, params)
        got = ic_measure.compute_monitoring_rows_chunked(ctx, source, chunk_inputs, params, 1)
        assert got == want
        assert len(want) > 0


class TestTimeChunkRowsFor:
    def test_1d_may_hold_the_whole_grid(self) -> None:
        assert ic_measure.time_chunk_rows_for({"infra.ic_measure.time_chunk_rows.1d": 0}, "1d") == 0

    def test_an_intraday_tf_refuses_zero_and_names_the_key(self) -> None:
        with pytest.raises(ValueError, match=r"time_chunk_rows\.5m is 0"):
            ic_measure.time_chunk_rows_for({"infra.ic_measure.time_chunk_rows.5m": 0}, "5m")

    def test_a_negative_value_is_refused_at_any_tf(self) -> None:
        with pytest.raises(ValueError, match="is -1"):
            ic_measure.time_chunk_rows_for({"infra.ic_measure.time_chunk_rows.1d": -1}, "1d")

    def test_a_positive_intraday_value_passes(self) -> None:
        assert (
            ic_measure.time_chunk_rows_for({"infra.ic_measure.time_chunk_rows.1h": 700}, "1h")
            == 700
        )


class TestUnpinnedKeys:
    def test_every_unpinned_key_names_identity_tests_that_exist(self) -> None:
        root = Path(__file__).resolve().parents[2]
        assert ic_measure.UNPINNED_IDENTITY_TESTS
        for template, tests in ic_measure.UNPINNED_IDENTITY_TESTS.items():
            assert tests, f"{template} is unpinned with no identity test"
            for node in tests:
                path, *names = node.split("::")
                source = (root / path).read_text()
                assert f"def {names[-1]}(" in source, f"{template}: {node} does not exist"
                for cls in names[:-1]:
                    assert f"class {cls}" in source, f"{template}: {node} does not exist"

    def test_unpinned_keys_are_operational_and_read(self) -> None:
        for tf in ("1d", "1h", "15m", "5m"):
            unpinned = set(ic_measure.unpinned_keys(tf))
            assert unpinned <= set(ic_measure.operational_keys(tf))
            assert not unpinned & set(ic_measure.pinned_keys_read(tf))
            assert set(ic_measure.pinned_keys_read(tf)) | unpinned == set(
                ic_measure.apr_keys_read(tf)
            )
