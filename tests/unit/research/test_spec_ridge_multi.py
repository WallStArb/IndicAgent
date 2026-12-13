"""Plan 2 T6 (todo 442): the multi-input ridge combiner of the combined-feature book in the spec.

Its three new fields (lambda_grid, inner_blocks, min_obs_fraction) are optional combiner fields,
left out of the canonical form while unset, so every recorded spec keeps its hash
(test_spec_hashes_pinned enumerates research/specs/*.yaml by glob against its pinned hashes)."""

import json

import pytest

from tests.unit.research.test_spec import _RIDGE, _book

_RIDGE_MULTI = {
    "kind": "ridge_multi",
    "window_sessions": "252",
    "refit_sessions": "21",
    "lambda_grid": "[0.1, 0.3, 1, 3, 10, 30, 100]",
    "inner_blocks": "5",
    "min_obs_fraction": "0.08",
    "min_members": "2",  # the fixture family has two members
    "refit_anchor": "'2004-01-02'",
}
_GRID = [0.1, 0.3, 1.0, 3.0, 10.0, 30.0, 100.0]


def _line(**overrides: str | None) -> str:
    fields = {**_RIDGE_MULTI, **overrides}
    return "combiner: {" + ", ".join(f"{k}: {v}" for k, v in fields.items() if v is not None) + "}"


def test_a_ridge_multi_combiner_loads_from_yaml_with_its_settings(tmp_path):
    loaded = _book(tmp_path, _line())
    c = loaded.model.combiner
    assert c.kind == "ridge_multi" and list(c.lambda_grid) == _GRID
    assert (c.window_sessions, c.refit_sessions) == (252, 21)
    assert (c.inner_blocks, c.min_obs_fraction, c.min_members) == (5, 0.08, 2)
    assert c.refit_anchor == "2004-01-02"
    canonical = json.loads(loaded.canonical)["book"]["combiner"]
    assert set(canonical) == set(_RIDGE_MULTI)
    assert canonical["lambda_grid"] == _GRID


def test_the_new_fields_stay_out_of_an_older_books_canonical_form(tmp_path):
    combiner = json.loads(_book(tmp_path, _RIDGE).canonical)["book"]["combiner"]
    assert combiner == {
        "window_sessions": 252,
        "refit_sessions": 21,
        "penalty": 1.0,
        "min_obs": 10000,
    }


def test_every_recorded_spec_keeps_its_pinned_hash_with_the_new_fields():
    """The recorded specs (globbed, not listed) against their pinned hashes, here beside the
    fields that could have moved them."""
    from src.intelligence.research.spec import load_spec_from_file
    from tests.unit.research.test_spec_hashes_pinned import PINNED, ROOT

    files = sorted(p.name for p in (ROOT / "research/specs").glob("*.yaml"))
    assert files == sorted(PINNED)
    for name in files:
        assert load_spec_from_file(ROOT / "research/specs" / name, root=ROOT).spec_hash == (
            PINNED[name]
        ), name


@pytest.mark.parametrize(
    "missing",
    [
        "window_sessions",
        "refit_sessions",
        "lambda_grid",
        "inner_blocks",
        "min_obs_fraction",
        "min_members",
        "refit_anchor",
    ],
)
def test_a_ridge_multi_combiner_refuses_each_missing_field(tmp_path, missing):
    with pytest.raises(ValueError, match="ridge_multi"):
        _book(tmp_path, _line(**{missing: None}))


@pytest.mark.parametrize(
    "foreign",
    [
        {"penalty": "1.0"},
        {"min_obs": "100"},
        {"signs": "{fam_one.x: 1}"},
        {"sign_window_sessions": "252"},
        {"sign_refit_sessions": "21"},
    ],
)
def test_a_ridge_multi_combiner_refuses_each_foreign_field(tmp_path, foreign):
    with pytest.raises(ValueError, match="ridge_multi"):
        _book(tmp_path, _line(**foreign))


@pytest.mark.parametrize(
    "bad",
    [
        {"lambda_grid": "[]"},
        {"lambda_grid": "[0.1, -1]"},
        {"lambda_grid": "[0.1, 0]"},
        {"inner_blocks": "0"},
        {"min_obs_fraction": "0"},
        {"min_obs_fraction": "1.5"},
        {"refit_anchor": "'2004-02-30'"},
    ],
)
def test_a_ridge_multi_combiner_refuses_out_of_range_settings(tmp_path, bad):
    with pytest.raises(ValueError):
        _book(tmp_path, _line(**bad))


@pytest.mark.parametrize(
    "line",
    [
        _RIDGE.replace("}", ", inner_blocks: 5}"),
        _RIDGE.replace("}", ", lambda_grid: [1.0]}"),
        _RIDGE.replace("}", ", min_obs_fraction: 0.08}"),
        "combiner: {kind: equal_weight, signs: {fam_one.x: 1}, min_obs_fraction: 0.08}",
    ],
)
def test_the_ridge_multi_fields_are_refused_on_another_kind(tmp_path, line):
    with pytest.raises(ValueError):
        _book(tmp_path, line)
