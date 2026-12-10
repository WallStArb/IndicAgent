# ruff: noqa: F811  (fixtures imported from test_runner_book are used as arguments)
"""The runner writes the segment disclosure table (todo 747 Task 5): present when the run carries
settings, absent otherwise, and the pooled decision identical either way. The intraday panel here
(4 bars a session) takes the daily-label path."""

import asyncio

import pytest

from src.intelligence.research.runner import BudgetConfig, RunContext, run_book, run_family
from src.intelligence.research.segments import SegmentConfig
from src.intelligence.research.spec import load_spec_from_file
from tests.unit.research.test_runner_book import fast_power  # noqa: F401  (fixture)
from tests.unit.research.test_runner_contribution import repo1  # noqa: F401  (fixture)
from tests.unit.research.test_runner_order import _panel
from tests.unit.research.test_runner_order import repo as family_repo  # noqa: F401  (fixture)

CONFIG = SegmentConfig(
    liquidity_window_sessions=20, idio_vol_window_sessions=20, min_names=5, min_tested_sessions=30
)


def _ctx(repo, config):
    return RunContext(root=repo, budget=BudgetConfig("test", 1, 0.05), segments=config)


def _family(repo, config):
    from tests.unit.research.test_runner_order import SPEC_PATH as FAMILY_SPEC

    loaded = load_spec_from_file(repo / FAMILY_SPEC, root=repo)
    return asyncio.run(run_family(loaded, _ctx(repo, config), mode="synthetic", panel=_panel()))


def _book(repo, config):
    from tests.unit.research.test_runner_book import BOOK_PATH as BOOK

    loaded = load_spec_from_file(repo / BOOK, root=repo)
    return asyncio.run(
        run_book(loaded, _ctx(repo, config), mode="synthetic", panel=_panel(), power_replicates=2)
    )


def _additive(block):
    for table in block["axes"]:
        means = [row["mean"] for row in table["rows"]]
        assert sum(means) == pytest.approx(table["pooled_mean"], abs=1e-12)


def test_a_member_record_carries_the_table_and_the_decision_does_not_move(family_repo):
    plain = _family(family_repo, None)
    counted = _family(family_repo, CONFIG)
    for name, row in counted.items():
        record, base = row["evidence"], plain[name]["evidence"]
        assert "segments" not in base
        block = record["segments"]
        assert [t["axis"] for t in block["axes"]] == ["liquidity", "idio_vol"]
        assert block["config"]["min_names"] == 5
        assert block["overlap"] is not None
        _additive(block)
        assert record["decision"] == base["decision"]


def test_a_book_record_carries_the_table_and_the_decision_does_not_move(repo1, fast_power):
    plain = _book(repo1, None)["evidence"]
    counted = _book(repo1, CONFIG)["evidence"]
    assert "segments" not in plain
    _additive(counted["segments"])
    assert counted["decision"] == plain["decision"] and counted["screen"] == plain["screen"]
