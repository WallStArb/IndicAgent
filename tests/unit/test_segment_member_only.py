import dataclasses
from types import SimpleNamespace

import numpy as np
import pytest

from scripts.research import segment_member_only as mo
from src.intelligence.research import runner
from src.intelligence.research import segments as seg

N, M = 300, 45


def _inputs(member: np.ndarray) -> mo.SegmentInputs:
    rng = np.random.default_rng(747)
    weights = np.where(member, rng.standard_normal((N, M)), 0.0)
    return mo.SegmentInputs(
        config=seg.SegmentConfig(20, 20, 9, 30),
        close=np.exp(rng.standard_normal((N, M))),
        volume=np.exp(rng.standard_normal((N, M)) + np.arange(M) / 10.0),
        residual_bar=rng.standard_normal((N, M)) * 0.01,
        weights=weights,
        fwd=rng.standard_normal((N, M)) * 0.02,
        has_position=np.ones(N, dtype=bool),
        trade=np.ones(N, dtype=bool),
        member=member,
        warmup_sessions=20,
        memory_sessions=20,
        rule=seg.HacRule("influence", overlap_lags=4, persistence_lags=3),
    )


def _as_built(x: mo.SegmentInputs) -> dict:
    return seg.attempt_segments(
        x.config,
        close=x.close,
        volume=x.volume,
        residual_bar=x.residual_bar,
        weights=x.weights,
        fwd=x.fwd,
        has_position=x.has_position,
        trade=x.trade,
        bars_per_session=1,
        warmup_sessions=x.warmup_sessions,
        memory_sessions=x.memory_sessions,
        rule=x.rule,
    )


def test_equals_the_run_record_table_when_every_name_is_a_member() -> None:
    x = _inputs(np.ones((N, M), dtype=bool))
    assert mo.member_only_record(x) == _as_built(x)


def test_non_members_leave_the_split_and_segments_still_add_to_the_pooled() -> None:
    member = np.ones((N, M), dtype=bool)
    member[:, 30:] = False
    x = _inputs(member)
    record, built = mo.member_only_record(x), _as_built(x)
    for table, built_table in zip(record["axes"], built["axes"], strict=True):
        rows = table["rows"]
        assert sum(r["mean"] for r in rows) == pytest.approx(table["pooled_mean"])
        assert table["pooled_mean"] == pytest.approx(built_table["pooled_mean"])
        terciles = [r["name_days"] for r in rows if r["label"] != seg.UNCLASSIFIED]
        assert max(terciles) - min(terciles) <= table["tested_sessions"]
    liquidity = record["axes"][0]["rows"]
    assert liquidity != built["axes"][0]["rows"]


def test_a_weight_on_a_non_member_refuses() -> None:
    member = np.ones((N, M), dtype=bool)
    x = _inputs(member)
    member = member.copy()
    member[:, 0] = False
    with pytest.raises(ValueError, match="non-member"):
        mo.member_only_record(dataclasses.replace(x, member=member))


def test_capture_takes_the_runner_call_and_leaves_its_result() -> None:
    x = _inputs(np.ones((N, M), dtype=bool))
    ctx = SimpleNamespace(segments=x.config)
    panel = SimpleNamespace(close=x.close, volume=x.volume, member=x.member, bars_per_session=1)
    residuals = SimpleNamespace(bar=x.residual_bar, fwd=x.fwd)
    cfg = SimpleNamespace(warmup_sessions=x.warmup_sessions)
    original = runner._segments_block
    args = (ctx, panel, residuals, x.weights, x.has_position, x.trade, cfg)
    kwargs = {"memory_sessions": x.memory_sessions, "rule": x.rule}
    expected = original(*args, **kwargs)
    with mo.capture_segment_inputs() as captured:
        assert runner._segments_block(*args, **kwargs) == expected
    assert runner._segments_block is original
    assert mo.member_only_record(captured[0]) == expected
