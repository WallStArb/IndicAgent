"""The S0 grid producer (R12): same grid as S0's build_grid, readable by the mask extractor."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import numpy as np

from scripts.ops import build_s0_grid as producer
from scripts.ops import extract_member_masks as extractor
from src.intelligence.research import snapshot


def _bars() -> dict[str, list[tuple[datetime, float, float, float]]]:
    rng = np.random.default_rng(442)
    days = {
        "BBB": ["2024-01-02", "2024-01-03", "2024-01-05", "2024-01-08"],
        "AAA": ["2024-01-03", "2024-01-04", "2024-01-09"],
        "CCC": ["2024-01-04"],
    }
    return {
        s: [(datetime.fromisoformat(d).replace(tzinfo=UTC), *rng.uniform(10, 20, 3)) for d in ds]
        for s, ds in days.items()
    }


def _s0_grid(fixture, requested):
    """What build_panel does: sorted request, names with no bar dropped, values passed."""
    bars = {}
    for s in sorted(requested):
        rows = fixture.get(s)
        if not rows:
            continue
        ts, o, c, v = zip(*rows, strict=True)
        stamps = np.array([t.replace(tzinfo=None) for t in ts], dtype="datetime64[ns]")
        bars[s] = (stamps, np.array(o), np.array(c), np.array(v))
    return snapshot.build_grid(bars, "1d")


def _presence_rows(fixture):
    return [(s, r[0]) for s, rows in fixture.items() for r in rows]


def test_grid_equals_s0_build_grid_on_the_same_fixture():
    fixture = _bars()
    requested = ["CCC", "AAA", "ZZZ", "BBB"]  # ZZZ has no bar and is dropped, as in S0
    panel = _s0_grid(fixture, requested)
    sessions, symbols = producer.grid_from_presence(_presence_rows(fixture))
    assert list(symbols) == list(panel.symbols) == ["AAA", "BBB", "CCC"]
    expected = np.asarray(panel.timestamps).astype("datetime64[ns]")
    np.testing.assert_array_equal(sessions, expected)
    # first-to-last bar calendar axis, the non-bar weekday 2024-01-04 for BBB included
    assert sessions[0] == np.datetime64("2024-01-02", "ns")
    assert sessions[-1] == np.datetime64("2024-01-09", "ns")


def test_extractor_accepts_the_written_grid(tmp_path):
    fixture = _bars()
    sessions, symbols = producer.grid_from_presence(_presence_rows(fixture))
    path = tmp_path / "grid.npz"
    producer.write_grid(path, sessions, symbols)
    grid = np.load(path, allow_pickle=False)
    read_sessions = np.asarray(grid["sessions"], dtype="datetime64[ns]")
    read_symbols = [str(s) for s in grid["symbols"]]
    # the extractor's own acceptance rule (extract_member_masks.extract)
    assert read_symbols == sorted(set(read_symbols))
    assert np.all(np.diff(read_sessions.astype(np.int64)) > 0)
    rows = _presence_rows(fixture)

    class _Conn:
        async def fetch(self, sql, chunk, start, end):
            return [r for r in rows if r[0] in chunk]

    mask = asyncio.run(
        extractor._read_presence(_Conn(), "sql", read_sessions, read_symbols, None, None, 2)
    )
    assert mask.shape == (len(read_sessions), len(read_symbols))
    assert int(mask.sum()) == sum(len(v) for v in fixture.values())
    assert extractor.grid_hash(read_sessions, read_symbols) == extractor.grid_hash(
        sessions, list(symbols)
    )


def test_no_bar_at_all_refuses():
    import pytest

    with pytest.raises(ValueError, match="no tradeable 1d bar"):
        producer.grid_from_presence([])


def test_produce_refuses_outside_its_guarded_stage(tmp_path, monkeypatch):
    """The bar read waits for the heavy slot: without GUARDED_STAGE=s0_grid nothing connects."""
    import argparse
    import asyncio

    import pytest

    import src.config.config_service as config_service
    import src.config.settings as settings
    import src.core.database_manager as database_manager

    class _Settings:
        database_url = "postgresql+asyncpg://x/y"
        guarded_stage = "member_set"

    def _no(*_a, **_k):
        raise AssertionError("the database was reached outside the heavy slot")

    monkeypatch.setattr(settings, "Settings", _Settings)
    monkeypatch.setattr(config_service, "ConfigService", _no)
    monkeypatch.setattr(database_manager, "connect_with_codecs", _no)
    args = argparse.Namespace(
        symbols=str(tmp_path / "s.json"),
        start="2024-01-02",
        end="2024-02-01",
        warmup_sessions=0,
        out=str(tmp_path / "g.npz"),
    )
    with pytest.raises(SystemExit, match="GUARDED_STAGE=s0_grid"):
        asyncio.run(producer.produce(args))
