"""The construction spec's optional keep and trade_slots (todo 457, design 2026-12-22 tests 1 and 2).

Unset, they leave every spec hash and every battery input hash byte-identical; set, they change
both, so a gated spec can never match an ungated pass.
"""

import copy
import json

import pytest
import yaml
from pydantic import ValidationError

from src.intelligence.research import battery_pass
from src.intelligence.research.spec import (
    _OPTIONAL_CONSTRUCTION_FIELDS,
    BookSpec,
    ConstructionSpec,
    FamilySpec,
    family_spec_hash,
    load_spec_from_file,
    parse_spec_text,
)
from tests.unit.research.test_spec_hashes_pinned import PINNED, ROOT

FAMILY1 = ROOT / "research/specs/family1_h2.yaml"
BOOK = ROOT / "research/specs/combined_features_book_h5.yaml"


def _family_dict() -> dict:
    return copy.deepcopy(load_spec_from_file(FAMILY1, root=ROOT).model.model_dump(mode="json"))


def _family(**construction) -> FamilySpec:
    data = _family_dict()
    data["construction"].update(construction)
    return FamilySpec.model_validate(data)


def test_optional_fields_are_named():
    assert _OPTIONAL_CONSTRUCTION_FIELDS == ("keep", "trade_slots")


def test_unset_fields_leave_every_pinned_hash_and_dump_unchanged():
    for name, expected in PINNED.items():
        loaded = load_spec_from_file(ROOT / "research/specs" / name, root=ROOT)
        assert loaded.spec_hash == expected, name
    construction = _family().construction
    assert "keep" not in construction.model_dump()
    assert "trade_slots" not in construction.model_dump(mode="json")
    assert (
        "keep" not in json.loads(load_spec_from_file(FAMILY1, root=ROOT).canonical)["construction"]
    )
    book = json.loads(load_spec_from_file(BOOK, root=ROOT).canonical)["book"]
    assert "keep" not in book["construction"] and "trade_slots" not in book["construction"]


def test_set_fields_enter_the_dump_and_move_the_hash():
    base = load_spec_from_file(FAMILY1, root=ROOT).spec_hash
    gated = _family(keep=0.1, trade_slots=[0, 12])
    dump = gated.construction.model_dump(mode="json")
    assert dump["keep"] == 0.1 and dump["trade_slots"] == [0, 12]
    assert family_spec_hash(gated) != base
    assert family_spec_hash(_family(keep=0.1)) != family_spec_hash(_family(keep=0.3))
    assert family_spec_hash(_family(trade_slots=[0])) != family_spec_hash(_family(trade_slots=[12]))


@pytest.mark.parametrize("keep", [0.0, 0.5, 0.7, -0.1])
def test_keep_outside_zero_to_half_is_refused(keep):
    with pytest.raises(ValidationError, match="keep"):
        _family(keep=keep)


def test_keep_needs_the_rank_rule():
    with pytest.raises(ValidationError, match="rank_vol_neutral"):
        _family(keep=0.1, name="fixed_sign")


@pytest.mark.parametrize("slots", [[], [-1], [13], [26], [3, 3], [5, 2]])
def test_bad_trade_slots_are_refused(slots):
    with pytest.raises(ValidationError):
        _family(trade_slots=slots)


def test_trade_slots_bounds_follow_the_panel():
    assert _family(trade_slots=[0, 12]).construction.trade_slots == (0, 12)
    data = _family_dict()
    data["panel"]["bars_per_session"] = 8
    data["construction"]["trade_slots"] = [4]
    with pytest.raises(ValidationError, match="bars_per_session"):
        FamilySpec.model_validate(data)
    data["construction"]["trade_slots"] = [3]
    assert FamilySpec.model_validate(data).construction.trade_slots == (3,)


@pytest.mark.parametrize("field", [{"keep": 0.1}, {"trade_slots": [0]}])
def test_a_book_spec_refuses_both_fields(field):
    data = copy.deepcopy(load_spec_from_file(BOOK, root=ROOT).model.model_dump(mode="json"))
    data["construction"].update(field)
    with pytest.raises(
        ValidationError, match="neither construction.keep nor trade_slots|takes neither"
    ):
        BookSpec.model_validate(data)


def test_construction_spec_alone_dumps_without_unset_fields():
    c = ConstructionSpec(
        name="rank_vol_neutral",
        direction=1,
        coverage_floor=5,
        vol_window_sessions=20,
        vol_min_finite_fraction=0.5,
    )
    assert set(c.model_dump()) == {
        "name",
        "direction",
        "coverage_floor",
        "vol_window_sessions",
        "vol_min_finite_fraction",
    }


def _bound_hashes():
    records = battery_pass.load_records()
    assert records, "no stored battery passes under research/battery_passes/"
    return [(r["binding"]["family"], r["binding"]) for r in records]


def test_battery_input_hash_is_unchanged_for_every_stored_pass():
    by_hash = {}
    for path in sorted((ROOT / "research/specs").glob("*.yaml")):
        loaded = load_spec_from_file(path, root=ROOT)
        if isinstance(loaded.model, FamilySpec):
            by_hash[loaded.spec_hash] = loaded.model
    for family, binding in _bound_hashes():
        specs = [by_hash[h] for h in binding["spec_hashes"] if h in by_hash]
        assert specs, f"{family}: no committed spec carries a bound spec hash"
        for spec in specs:
            assert battery_pass.battery_input_hash(spec) == binding["battery_input_hash"], family


def test_battery_input_hash_differs_when_keep_or_slots_are_set():
    plain = battery_pass.battery_input_hash(_family())
    assert plain == battery_pass.battery_input_hash(_family())
    assert battery_pass.battery_input_hash(_family(keep=0.1)) != plain
    assert battery_pass.battery_input_hash(_family(trade_slots=[0])) != plain


def test_yaml_lists_load_as_slot_tuples():
    data = yaml.safe_load(FAMILY1.read_text())
    data["construction"].update({"keep": 0.1, "trade_slots": [0, 12]})
    model = parse_spec_text(yaml.safe_dump(data))
    assert isinstance(model, FamilySpec)
    assert model.construction.trade_slots == (0, 12) and model.construction.keep == 0.1
