"""The economic member input in a spec (plan 184-13): optional, hash-neutral while unset, one
knowledge cutoff per family."""

import pytest
from pydantic import ValidationError

from src.intelligence.research.spec import _family_dump, parse_spec_text
from tests.unit.research.test_spec import FAMILY
from tests.unit.research.test_spec_member_inputs import FEATURE, _spec

ECONOMIC = """
    input:
      kind: economic
      column: DGS10
      tf: 1d
      max_age_rows: 0
      max_age_sessions: 5
      knowledge_cutoff: 2024-06-01T00:00:00Z"""


def test_an_economic_input_loads_and_enters_the_canonical_form():
    canon = _family_dump(_spec(ECONOMIC))
    inp = canon["members"][0]["input"]
    assert inp["kind"] == "economic" and inp["max_age_sessions"] == 5
    assert inp["config_projection_hash"] is None


def test_unset_economic_fields_leave_a_feature_input_canonical_form_unchanged():
    inp = _family_dump(_spec(FEATURE))["members"][0]["input"]
    assert "max_age_sessions" not in inp and "knowledge_cutoff" not in inp


@pytest.mark.parametrize(
    "edit",
    [
        lambda s: s.replace("\n      max_age_sessions: 5", ""),
        lambda s: s.replace("\n      knowledge_cutoff: 2024-06-01T00:00:00Z", ""),
        lambda s: s.replace("2024-06-01T00:00:00Z", "2024-06-01T00:00:00"),
        lambda s: s.replace("2024-06-01T00:00:00Z", "2024-06-01T00:00:00+05:00"),
        lambda s: s + "\n      coverage_floor: 0.8",
        lambda s: s + "\n      config_projection_hash: " + "ab" * 32,
        lambda s: s + "\n      windows: {a: 1}",
    ],
)
def test_bad_economic_inputs_are_refused(edit):
    with pytest.raises(ValidationError):
        _spec(edit(ECONOMIC))


def test_economic_fields_on_a_feature_input_are_refused():
    with pytest.raises(ValidationError, match="belong to an economic input"):
        _spec(FEATURE + "\n      max_age_sessions: 5")


def test_a_feature_input_still_needs_its_config_projection_hash():
    from tests.unit.research.test_spec_member_inputs import HASH

    with pytest.raises(ValidationError):
        _spec(FEATURE.replace(f"      config_projection_hash: {HASH}\n", ""))


def test_economic_members_of_one_family_pin_one_cutoff():
    second = (
        "\n    input:\n      kind: economic\n      column: DGS2\n      tf: 1d\n"
        "      max_age_rows: 0\n      max_age_sessions: 5\n      knowledge_cutoff: 2024-07-01T00:00:00Z"
    )
    text = FAMILY.replace("tf: 15m", "tf: 1d").replace(
        "bars_per_session: 26", "bars_per_session: 1\n  fields: [closes_at]"
    )
    anchor = "declared_memory_rows: 7124"
    first, rest = text.split(anchor, 1)
    # the second member of the fixture family gets the other cutoff
    name_split = rest.split("declared_memory_rows:", 1)
    assert len(name_split) == 2
    text = (
        first
        + anchor
        + ECONOMIC
        + name_split[0]
        + "declared_memory_rows:"
        + name_split[1].replace(
            name_split[1].split("\n", 1)[0], name_split[1].split("\n", 1)[0] + second, 1
        )
    )
    with pytest.raises(ValidationError, match="different knowledge cutoffs"):
        parse_spec_text(text)
