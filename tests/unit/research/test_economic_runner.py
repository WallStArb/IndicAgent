"""Economic members in the runner (plan 184-14, first half): the request S0 builds, the snapshot
match, the book-clock dispatch, S3's alignment check, the declared memory and the real-mode
refusal. The one-session shift test is not built yet."""

from datetime import UTC, datetime

import numpy as np
import pytest

from src.intelligence.research import align
from src.intelligence.research import runner as runner_mod
from src.intelligence.research.guards import GuardFailure
from tests.unit.research.test_runner_feature_members import (
    attach,
    book_panel,
    fn_of,
)
from tests.unit.research.test_runner_feature_spec import make_spec, member_text

CUTOFF = "2024-06-01T00:00:00Z"
ROWS = np.array([30, 45, 60, 75])


def econ_in(series="DGS10", max_age=5, cutoff=CUTOFF):
    return (
        f"    input: {{kind: economic, column: {series}, tf: 1d, max_age_rows: 0, "
        f"max_age_sessions: {max_age}, knowledge_cutoff: {cutoff}}}\n"
    )


def econ_spec(series="DGS10", max_age=5, rows=None):
    """The member's declared rows are the memory the runner derives for it, so build twice."""
    first = make_spec([member_text("e1", econ_in(series, max_age), 99)])
    want = runner_mod._member_memory(first, first.members[0], None).rows
    return make_spec([member_text("e1", econ_in(series, max_age), want if rows is None else rows)])


def release_times(n_sessions=4):
    """One release per 20 sessions at the close of that session, so the series ages and expires."""
    book = book_panel("1d", ())
    closes = book.closes_at
    at = [20 * (i + 1) for i in range(n_sessions)]
    return book, np.array([float(i + 1) for i in range(n_sessions)]), closes[at]


def snapshot_with_series(tmp_path, series="DGS10", n=4):
    book, values, released = release_times(n)
    panel = attach(
        book,
        tmp_path,
        {f"econ__{series}__value": values, f"econ__{series}__available_at": released},
    )
    return panel, values, released


def test_the_request_is_the_sorted_series_and_the_spec_cutoff():
    spec = econ_spec()
    assert runner_mod._economic_request(spec) == (
        ("DGS10",),
        datetime(2024, 6, 1, tzinfo=UTC),
    )
    assert runner_mod._economic_members(spec) and not runner_mod._input_members(spec)


def test_the_snapshot_must_carry_the_spec_cutoff_and_series():
    spec = econ_spec()
    good = {"economic": {"series": ["DGS10"], "knowledge_cutoff": "2024-06-01T00:00:00+00:00"}}
    match = runner_mod._economic_match(spec, good)
    assert all(a == b for a, b in match.values())
    late = {"economic": {"series": ["DGS10"], "knowledge_cutoff": "2024-07-01T00:00:00+00:00"}}
    assert any(a != b for a, b in runner_mod._economic_match(spec, late).values())
    assert any(a != b for a, b in runner_mod._economic_match(spec, {}).values())


def test_declared_memory_must_match_the_derived_rows():
    spec = econ_spec()
    assert (
        spec.members[0].declared_memory_rows
        == runner_mod._member_memory(spec, spec.members[0], None).rows
    )
    with pytest.raises(runner_mod.RunRefused, match="declared_memory_rows"):
        runner_mod._check_spec(econ_spec(rows=1), mode="synthetic")


def test_real_and_exploration_modes_refuse_an_economic_member_but_synthetic_runs():
    spec = econ_spec()
    runner_mod._check_spec(spec, mode="synthetic")
    for mode in ("real", "exploration"):
        with pytest.raises(runner_mod.RunRefused, match="economic E17 battery cell"):
            runner_mod._check_spec(spec, mode=mode)


def test_dispatch_reads_the_latest_release_and_expires_it_after_max_age(tmp_path):
    spec = econ_spec(max_age=3)
    panel, values, released = snapshot_with_series(tmp_path)
    m = spec.members[0]
    x = runner_mod.member_input(spec, m, panel, panel.close)
    assert x.shape == panel.close.shape
    first_row = int(np.searchsorted(panel.closes_at, released[0], side="left"))
    assert np.isnan(x[first_row - 1, 0])
    assert x[first_row, 0] == values[0] and np.all(x[first_row, :] == values[0])
    assert x[first_row + 3, 0] == values[0]
    assert np.isnan(x[first_row + 4, 0])  # older than max_age_sessions 3
    assert x[int(np.searchsorted(panel.closes_at, released[1], side="left")), 0] == values[1]


def test_s3_passes_on_the_real_index_and_fails_on_a_planted_lookahead(tmp_path):
    spec = econ_spec()
    panel, _, released = snapshot_with_series(tmp_path)
    m = spec.members[0]
    reach, report = runner_mod._guard_input_member(spec, m, panel, fn_of(spec, m, panel), ROWS)
    assert report["kind"] == "economic" and report["alignment_rows_checked"] > 0
    index = runner_mod.member_index(spec, m, panel)
    early = index.src_idx.copy()
    early[5, :] = 0  # row 5 closes before the first release
    assert panel.closes_at[5] < released[0]
    with pytest.raises(GuardFailure, match="lookahead"):
        align.check_alignment(
            early, index.src_closes, panel.closes_at, len(released), np.arange(10)
        )
