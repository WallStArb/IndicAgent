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
    "mypy_baseline": 331,  # .mypy-baseline.txt entries, 2026-12-16 (refreshed on mypy 2.5.0, measured)
    "vulture_whitelist": 496,  # tools/vulture_whitelist.py entries, 496 on 2026-12-24 (todo 827, three helpers only tests called); 499 on 2026-12-24 (todo 827, capture completeness check deleted); 501 on 2026-12-23 (todo 827, ten entries of deleted modules); 2026-12-20 (516 on 2026-12-16, less five dead contribution entries, todo 813; 532 on 2026-12-13, less the six config_service daemon entries plus revert_key, less eleven cost_hurdle entries)
    "glossary_baseline": 52,  # held banned-term hits, 2026-12-13 (streaming files dropped, audit A1, stacked on the docs condensation; one deleted unit name held literally in migration 675 and the landing runbook)
    "duplicate_test_allowlist": 1,  # tools/duplicate_test_allowlist.txt entries, 2026-12-12 (31 dead entries deleted, detritus audit D6 and D7)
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
