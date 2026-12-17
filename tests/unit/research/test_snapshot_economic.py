"""S0's economic block (plan 184-13): what it reads, what is stored, what the manifest records,
and that the knowledge cutoff K moves the hash."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime

import numpy as np
import pytest

from src.intelligence.research import economic_inputs, snapshot, store
from tests.unit.research.test_snapshot_mtf import SYMS, FakePool

K1 = datetime(2024, 12, 1, tzinfo=UTC)
K2 = datetime(2024, 11, 22, tzinfo=UTC)


def _row(sid, obs, value, avail, basis="release_record"):
    return (sid, obs, value, avail, basis)


ROWS = [
    _row("DGS10", date(2024, 11, 19), 4.4, datetime(2024, 11, 20, 21, tzinfo=UTC)),
    _row("DGS10", date(2024, 11, 20), 4.5, datetime(2024, 11, 21, 21, tzinfo=UTC)),
    _row("DGS10", date(2024, 11, 25), 4.3, datetime(2024, 11, 26, 21, tzinfo=UTC)),
]


class EconomicPool(FakePool):
    def __init__(self, rows):
        super().__init__("1d")
        self.rows = rows

    async def fetch(self, sql, *args):
        if sql == economic_inputs.ECONOMIC_SQL:
            series, cutoff, floor = args
            assert floor == date.min
            return [r for r in self.rows if r[0] in series and r[3] <= cutoff]
        return await super().fetch(sql, *args)


def _build(monkeypatch, tmp_path, rows=ROWS, economic=(("DGS10",), K1)):
    pool = EconomicPool(rows)

    async def fake_pool(dsn):
        return pool

    async def fake_label_inputs(conn, **_):
        return None

    monkeypatch.setattr(snapshot, "read_only_pool", fake_pool)
    monkeypatch.setattr(snapshot, "load_label_inputs", fake_label_inputs)
    monkeypatch.setattr(snapshot.data_quality, "snapshot_manifest", lambda *a, **k: {})
    out = tmp_path / f"e_{len(list(tmp_path.iterdir()))}"
    return asyncio.run(
        snapshot.build_panel(
            "dsn",
            out,
            symbols=SYMS,
            tf="1d",
            start="2024-11-21",
            end_exclusive="2024-12-06",
            economic=economic,
        )
    )


def test_the_series_is_stored_and_the_manifest_records_the_cutoff(monkeypatch, tmp_path):
    path = _build(monkeypatch, tmp_path)
    block = store.read_meta(path)["manifest"]["economic"]
    assert block == {
        "series": ["DGS10"],
        "knowledge_cutoff": K1.isoformat(),
        "rows": {"DGS10": 3},
        "bases": {"DGS10": {"release_record": 3}},
    }
    np.testing.assert_array_equal(store.read_array(path, "econ__DGS10__value"), [4.4, 4.5, 4.3])
    stamps = store.read_array(path, "econ__DGS10__available_at")
    assert stamps.dtype == np.dtype("datetime64[ns]") and len(stamps) == 3


def test_a_row_published_after_the_cutoff_is_never_stored_and_the_cutoff_moves_the_hash(
    monkeypatch, tmp_path
):
    late = _build(monkeypatch, tmp_path)
    early = _build(monkeypatch, tmp_path, economic=(("DGS10",), K2))
    assert store.read_meta(early)["manifest"]["economic"]["rows"] == {"DGS10": 2}
    assert early.name != late.name


def test_without_economic_the_manifest_has_no_block(monkeypatch, tmp_path):
    path = _build(monkeypatch, tmp_path, economic=None)
    assert "economic" not in store.read_meta(path)["manifest"]


def test_an_assumed_lag_row_is_refused_naming_b8a(monkeypatch, tmp_path):
    rows = [*ROWS, _row("DGS10", date(2024, 11, 26), 4.2, K2.replace(year=2024), "assumed_lag")]
    with pytest.raises(ValueError, match="B8a"):
        _build(monkeypatch, tmp_path, rows=rows)


def test_a_series_with_no_rows_is_refused(monkeypatch, tmp_path):
    with pytest.raises(ValueError, match="no rows"):
        _build(monkeypatch, tmp_path, economic=(("NOPE",), K1))


def test_a_cutoff_past_oos_start_is_refused(monkeypatch, tmp_path):
    with pytest.raises(ValueError, match="past oos_start"):
        _build(monkeypatch, tmp_path, economic=(("DGS10",), datetime(2025, 6, 1, tzinfo=UTC)))
