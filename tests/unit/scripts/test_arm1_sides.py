"""Arm 1 base against head: identical code and data give equal side reports, and one planted value
in the panel, the mask, a feature or a cell makes them differ (lead ruling 2027-01-02)."""

from __future__ import annotations

import copy
from datetime import UTC, datetime
from types import SimpleNamespace

import numpy as np
import pytest

from scripts.research.determinism import arm1_sides as a1
from services import ic_sweep_recorder as rec
from src.intelligence.research.panel import Panel

OOS = datetime(2025, 12, 24, 5, 15, tzinfo=UTC)
HORIZONS = (1, 5)
N, M, K = 12, 40, 5
NAMES = [f"f{i}" for i in range(K)]


def _session(*, close=None, present=None, feature=None, target=None, chunks=1):
    rng = np.random.default_rng(3)
    feats = rng.standard_normal((N, M, K))
    targets = {h: 0.1 * h * feats[:, :, 0] + rng.standard_normal((N, M)) for h in HORIZONS}
    prices = {f: rng.standard_normal((N, M)) for f in ("open", "close", "volume")}
    mask = np.ones((N, M), dtype=bool)
    if close is not None:
        prices["close"][close] += 1e-9
    if present is not None:
        mask[present] = False
    if feature is not None:
        feats[feature] += 1e-9
    if target is not None:
        targets[5][target] += 1.0
    stamps = np.arange("2020-01-01", "2020-01-13", dtype="datetime64[D]")
    symbols = tuple(f"s{i:02d}" for i in range(M))
    size = M // chunks
    panels = [
        Panel(
            tf="1d",
            symbols=symbols[i : i + size],
            timestamps=stamps,
            bars_per_session=1,
            valid=np.ones(N, dtype=bool),
            **{f: v[:, i : i + size] for f, v in prices.items()},
        )
        for i in range(0, M, size)
    ]
    grid = SimpleNamespace(
        tf="1d",
        bars_per_session=1,
        timestamps=stamps.astype("datetime64[ns]"),
        symbols=symbols,
        session=np.arange(N),
        valid=np.ones(N, dtype=bool),
        end_exclusive=np.datetime64("2020-01-13"),
        chunk_rows=tuple(np.arange(N) for _ in panels),
        valid_grid=lambda: np.ones((N, M), dtype=bool),
    )
    ctx = SimpleNamespace(
        panels=panels,
        grid=grid,
        present=mask,
        stack=lambda h: SimpleNamespace(targets=targets[h]),
    )
    return SimpleNamespace(
        ctx=ctx,
        names=NAMES,
        fetch=lambda block: feats[:, :, [int(b[1:]) for b in block]],
    )


def _side(tmp_path, name, session=None, head="a" * 40, picked=None, comparator="c"):
    blocks = rec.feature_blocks(NAMES, 2)
    header = {
        "worktree_head": head,
        "comparator_sha": comparator,
        "scope": a1.scope(
            blocks,
            list(range(len(blocks))) if picked is None else picked,
            horizons=HORIZONS,
            min_names=5,
            oos_start=OOS,
            code_commit="r" * 40,
        ),
    }
    return a1.side_report(
        rec, session or _session(), header, OOS, tmp_path / f"{name}.json", announce=lambda *_: None
    )


def test_identical_code_and_data_give_no_difference(tmp_path):
    base = _side(tmp_path, "base")
    head = _side(tmp_path, "head", head="b" * 40)
    assert a1.differences(base, head) == []


def test_how_the_symbols_are_chunked_is_not_a_difference_in_the_panel(tmp_path):
    base = _side(tmp_path, "base")
    head = _side(tmp_path, "head", _session(chunks=4))
    assert a1.differences(base, head) == []


@pytest.mark.parametrize(
    ("planted", "where"),
    [
        ({"close": (3, 7)}, "panel"),
        ({"present": (3, 7)}, "present"),
        ({"feature": (3, 7, 3)}, "block 1 feature f3"),
        ({"target": (3, 7)}, "targets"),
    ],
)
def test_one_planted_value_is_a_difference_that_names_its_place(tmp_path, planted, where):
    found = a1.differences(_side(tmp_path, "base"), _side(tmp_path, "head", _session(**planted)))
    assert any(where in line for line in found), found


def test_a_code_map_that_changes_meaning_is_a_difference(tmp_path):
    session, other = _session(), _session()
    for panel in session.ctx.panels:
        panel.manifest["sector_codes"] = ["energy", "utilities"]
    for panel in other.ctx.panels:
        panel.manifest["sector_codes"] = ["utilities", "energy"]
    found = a1.differences(_side(tmp_path, "base", session), _side(tmp_path, "head", other))
    assert found == ["panel manifest differs"]


def test_a_changed_cell_alone_is_a_difference(tmp_path):
    base = _side(tmp_path, "base")
    head = copy.deepcopy(base)
    head["blocks"]["0"]["cells"]["f1|5|long"] = "0" * 64
    assert a1.differences(base, head) == ["block 0 cell f1|5|long differs"]


def test_a_block_or_a_scope_on_one_side_only_is_a_difference(tmp_path):
    base = _side(tmp_path, "base")
    head = _side(tmp_path, "head", picked=[0])
    found = a1.differences(base, head)
    assert "scope differs" in found and "block 1 is on one side only" in found


def test_different_comparators_are_a_difference(tmp_path):
    found = a1.differences(_side(tmp_path, "base"), _side(tmp_path, "head", comparator="d"))
    assert found == ["comparator_sha differs"]


def test_a_stopped_run_resumes_and_keeps_the_blocks_already_done(tmp_path):
    whole = _side(tmp_path, "whole")
    session = _session()
    fetched: list[tuple] = []
    plain = session.fetch

    def failing(block):
        if fetched:
            raise KeyboardInterrupt
        fetched.append(tuple(block))
        return plain(block)

    session.fetch = failing
    with pytest.raises(KeyboardInterrupt):
        _side(tmp_path, "cut", session)
    session = _session()
    again: list[tuple] = []
    session.fetch = lambda block: (again.append(tuple(block)), plain(block))[1]
    resumed = _side(tmp_path, "cut", session)
    assert tuple(fetched[0]) not in again
    assert a1.differences(whole, resumed) == []


def test_a_report_for_another_head_is_not_resumed(tmp_path):
    _side(tmp_path, "one")
    session = _session(feature=(3, 7, 0))
    redone = _side(tmp_path, "one", session, head="b" * 40)
    assert a1.differences(_side(tmp_path, "base"), redone) != []


def _pair(tmp_path):
    return (
        _side(tmp_path, "base", head="m" * 40),
        _side(tmp_path, "head", head="h" * 40),
    )


def _problem(base, head, **kwargs):
    want = {
        "merge_base": "m" * 40,
        "head_sha": "h" * 40,
        "comparator": "c",
        "code_commit": "r" * 40,
        "n_blocks": 2,
        "n_cells": K * len(HORIZONS) * 2,
    } | kwargs
    return a1.gate_problem(base, head, **want)


def test_the_gate_takes_two_equal_sides_at_the_merge_base_and_head(tmp_path):
    assert _problem(*_pair(tmp_path)) is None


@pytest.mark.parametrize(
    ("kwargs", "words"),
    [
        ({"merge_base": "x" * 40}, "merge base"),
        ({"head_sha": "x" * 40}, "HEAD"),
        ({"comparator": "x"}, "comparator"),
        ({"code_commit": "x" * 40}, "source"),
        ({"n_blocks": 15}, "blocks"),
        ({"n_cells": 1896}, "cells"),
    ],
)
def test_the_gate_refuses_a_stale_sha_or_a_short_scope(tmp_path, kwargs, words):
    assert words in _problem(*_pair(tmp_path), **kwargs)


def test_the_gate_refuses_a_missing_or_different_side(tmp_path):
    base, head = _pair(tmp_path)
    assert "report" in _problem(None, head)
    head["panel"]["close"] = "0" * 64
    assert "differ" in _problem(base, head)


def test_base_run_again_tells_moved_data_from_changed_code(tmp_path):
    base = _side(tmp_path, "base")
    head = _side(tmp_path, "head", _session(feature=(3, 7, 3)))
    assert a1.judge(base, head, copy.deepcopy(base))[0] == a1.CODE_DIFFERS
    moved = _side(tmp_path, "again", _session(feature=(3, 7, 3)))
    assert a1.judge(base, head, moved)[0] == a1.DATA_MOVED
    assert a1.judge(base, copy.deepcopy(base), None) == (a1.EQUAL, [])
    assert a1.judge(base, head, None)[0] == a1.UNJUDGED


def test_a_digest_covers_name_shape_dtype_and_bytes():
    a = np.arange(6, dtype=np.float64)
    seen = {
        a1.digest("x", a),
        a1.digest("y", a),
        a1.digest("x", a.reshape(2, 3)),
        a1.digest("x", a.astype(np.float32)),
        a1.digest("x", a + 1),
    }
    assert len(seen) == 5
    with pytest.raises(TypeError):
        a1.digest("x", np.array(["a", None], dtype=object))
