"""Every codebase ratchet holds its committed size (harness improvement SOP, "Ratchets only
shrink"; todo 686).

The tools that own each baseline block new violations, but nothing stopped a commit from adding to
the baseline itself. This test holds each one at the number below, measured the way the code
health report measures it (tools/code_health.py `ratchets`):

- A reduction fails here until COMMITTED is lowered to the new size in the same commit, so the
  freed room cannot be refilled later.
- Growth fails. Raising a number needs a written reason, both in the comment beside it and in the
  commit body.
"""

from __future__ import annotations

import pytest

from tools.code_health import REPO_ROOT, ratchets

COMMITTED: dict[str, int] = {
    "mypy_baseline": 362,  # .mypy-baseline.txt entries, 2026-12-08 (snapshot coverage floor narrowed, T9b)
    "vulture_whitelist": 562,  # tools/vulture_whitelist.py entries, 2026-12-10 (556 on the 723 window after the B2 replay, plus 6 short-interest names read dynamically: 2 family members resolved by dotted spec path, 2 Panel fields read by getattr, 2 provenance fields read by tests; measured with tools/code_health.py ratchets)
    "glossary_baseline": 139,  # held banned-term hits in tools/glossary_baseline.json, 2026-12-06
    "duplicate_test_allowlist": 32,  # tools/duplicate_test_allowlist.txt entries, 2026-11-29
    "temporary_allow_list_entries": 0,  # TEMPORARY allow-list entries (complexity census), 2026-11-29
}


@pytest.fixture(scope="module")
def sizes() -> dict[str, int]:
    return ratchets(REPO_ROOT)


def test_every_ratchet_is_held(sizes):
    assert set(sizes) == set(COMMITTED)


@pytest.mark.parametrize("name", sorted(COMMITTED))
def test_a_ratchet_never_grows_and_a_reduction_is_recorded(sizes, name):
    size, held = sizes[name], COMMITTED[name]
    assert size <= held, (
        f"{name} grew from {held} to {size}: remove the new entries, or raise COMMITTED[{name!r}] "
        "with a written reason beside it and in the commit body"
    )
    assert (
        size == held
    ), f"{name} shrank to {size}: lower COMMITTED[{name!r}] to {size} in this commit"
