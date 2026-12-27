"""The S0 grid producer (R12): same grid as S0's build_grid, readable by the mask extractor."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime

import numpy as np
import pytest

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
    sessions, symbols = producer.grid_axes(producer.grid_panel(_presence_rows(fixture)))
    assert list(symbols) == list(panel.symbols) == ["AAA", "BBB", "CCC"]
    expected = np.asarray(panel.timestamps).astype("datetime64[ns]")
    np.testing.assert_array_equal(sessions, expected)
    # first-to-last bar calendar axis, the non-bar weekday 2024-01-04 for BBB included
    assert sessions[0] == np.datetime64("2024-01-02", "ns")
    assert sessions[-1] == np.datetime64("2024-01-09", "ns")


def test_extractor_accepts_the_written_grid(tmp_path):
    fixture = _bars()
    sessions, symbols = producer.grid_axes(producer.grid_panel(_presence_rows(fixture)))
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
        producer.grid_panel([])


def test_produce_refuses_outside_its_guarded_stage(tmp_path, monkeypatch):
    """The bar read waits for the heavy slot: without GUARDED_STAGE=s0_grid nothing connects."""
    import argparse
    import asyncio

    import pytest

    import src.config.apr_read as apr_read
    import src.config.settings as settings
    import src.core.database_manager as database_manager

    class _Settings:
        database_url = "postgresql+asyncpg://x/y"
        guarded_stage = "member_set"

    def _no(*_a, **_k):
        raise AssertionError("the database was reached outside the heavy slot")

    monkeypatch.setattr(settings, "Settings", _Settings)
    monkeypatch.setattr(apr_read, "read_apr_value_async", _no)
    monkeypatch.setattr(database_manager, "connect_with_codecs", _no)
    args = argparse.Namespace(
        universe="universe_membership",
        universe_exclusion=None,
        eligibility=None,
        member_set=str(tmp_path / "m.json"),
        start="2024-01-02",
        end="2024-02-01",
        out=str(tmp_path / "g.npz"),
    )
    with pytest.raises(SystemExit, match="GUARDED_STAGE=s0_grid"):
        asyncio.run(producer.produce(args))


def test_produce_writes_s0_membership_and_memories(tmp_path, monkeypatch):
    """produce() makes runner._universe's membership call and build_panel's provenance call
    (the warmup fetch start to the end, over the membership symbols) and writes the grid with
    S0's member mask, each column's memory and the membership vintage."""
    import argparse
    import json

    import src.config.apr_read as apr_read
    import src.config.settings as settings
    import src.core.database_manager as database_manager
    from src.intelligence.research import feature_inputs, membership

    fixture = _bars()
    members = {
        date(2024, 1, 3): frozenset({"AAA", "CCC"}),
        date(2024, 1, 5): frozenset({"BBB"}),
    }
    calls: dict = {}

    async def _membership_inputs(dsn, universe, *, start, end_exclusive, exclusion, eligibility):
        calls["membership"] = (universe, start, end_exclusive, exclusion)
        calls["eligibility"] = eligibility.types
        return snapshot.MembershipInputs(
            ["CCC", "AAA", "BBB", "ZZZ"], members, {"membership": {"rule_id": "r1"}}
        )

    async def _source_configs(dsn, sources, start, end, *, symbols):
        calls["configs"] = (sources, start, end, symbols)
        return {"1d": {"config": "cfg"}}

    def _memory(column, config, registry, tf):
        assert config == "cfg" and tf == "1d"
        return {"a_col": 4, "b_col": 0}[column]

    class _Settings:
        database_url = "postgresql+asyncpg://x/y"
        guarded_stage = producer.GUARDED_STAGE

    async def _apr(conn, key, default=None):
        assert key == "infra.research.snapshot_feature_chunk_symbols"
        return 2

    class _Conn:
        async def fetch(self, sql, chunk, start, end):
            return [r for r in _presence_rows(fixture) if r[0] in chunk]

        async def close(self):
            pass

    async def _connect(dsn):
        return _Conn()

    monkeypatch.setattr(snapshot, "membership_inputs", _membership_inputs)
    monkeypatch.setattr(snapshot, "source_configs", _source_configs)
    monkeypatch.setattr(feature_inputs, "column_memory_bars", _memory)
    monkeypatch.setattr(settings, "Settings", _Settings)
    monkeypatch.setattr(apr_read, "read_apr_value_async", _apr)
    monkeypatch.setattr(database_manager, "connect_with_codecs", _connect)
    member_set = tmp_path / "m.json"
    member_set.write_text(
        json.dumps(
            {
                "columns": ["a_col", "b_col"],
                "config_projection_hash": "h",
                "members": 2,
                "max_member_memory": 2,
                "memory_sessions": {"a_col": 2, "b_col": 1},
                "origin": {"a_col": "x", "b_col": "x"},
            }
        )
    )
    args = argparse.Namespace(
        universe="universe_membership",
        universe_exclusion=None,
        eligibility=(
            '{"types": ["CS"], "dollar_volume_enter": 1e6, "dollar_volume_exit": 5e5, '
            '"min_close": 1}'
        ),
        member_set=str(member_set),
        start="2024-01-04",
        end="2024-01-10",
        out=str(tmp_path / "g.npz"),
    )
    asyncio.run(producer.produce(args))
    assert calls["eligibility"] == ["CS"]
    assert calls["membership"] == ("universe_membership", "2024-01-04", "2024-01-10", None)
    sources, lo, hi, symbols = calls["configs"]
    assert symbols == ["AAA", "BBB", "CCC", "ZZZ"]
    assert lo == "2024-01-02T00:00:00+00:00" and hi == "2024-01-10T00:00:00+00:00"
    assert sources[0].pinned_config_projection_hash == "h"
    assert [m.column for m in sources[0].members] == ["a_col", "b_col"]
    sessions, symbols, member, s0 = extractor.load_grid(tmp_path / "g.npz")
    panel = _s0_grid(fixture, ["AAA", "BBB", "CCC", "ZZZ"])
    expected = membership.member_mask(snapshot.session_dates(panel), panel.symbols, members)
    assert np.array_equal(member, expected) and member.any() and not member.all()
    assert s0["memory_bars"] == {"a_col": 4, "b_col": 0}
    assert s0["membership"] == {"rule_id": "r1"} and s0["config_projection_hash"] == "h"
    # the prefix is the longest member memory (2 sessions before 2024-01-04), not typed
    assert s0["warmup_sessions"] == 2 and s0["fetch_start"] == "2024-01-02T00:00:00+00:00"
    assert extractor.column_memory(s0, ["a_col"]) == {"a_col": 4}
    with pytest.raises(extractor.MaskExtractionRefused, match="no warmup memory"):
        extractor.column_memory(s0, ["c_col"])


def test_a_grid_without_s0_rules_is_refused(tmp_path):
    """A grid written before B2 (sessions and symbols only) cannot give S0's availability."""
    fixture = _bars()
    sessions, symbols = producer.grid_axes(producer.grid_panel(_presence_rows(fixture)))
    producer.write_grid(tmp_path / "old.npz", sessions, symbols)
    with pytest.raises(extractor.MaskExtractionRefused, match="member"):
        extractor.load_grid(tmp_path / "old.npz")
