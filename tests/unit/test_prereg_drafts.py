"""Preregistration drafts in docs/plans follow the Layer 3 rules in PLANNING-SYSTEM.md.

A draft (status DRAFT or PARKED) may carry TO FILL items. Once a draft is filed
(ADOPTED, REGISTERED, COUNTED, VOIDED) it has declared looks and no TO FILL left.
An archived stub is exempt. An unknown status word fails, so a new state is a
decision, not a silent pass.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

_PLANS = Path(__file__).resolve().parents[2] / "docs" / "plans"
_DRAFTS = sorted(_PLANS.glob("*prereg*draft*.md"))
_STATUS = re.compile(r"^\**Status:?\**:?\s*(\w+)", re.MULTILINE)
_UNFILED = {"draft", "parked", "archived"}
_FILED = {"adopted", "registered", "counted", "voided"}
_LOOKS_HEADING = re.compile(r"^#+ .*\blooks\b", re.MULTILINE | re.IGNORECASE)


def _status_word(text: str) -> str | None:
    m = _STATUS.search(text)
    return m.group(1).lower() if m else None


def test_drafts_exist() -> None:
    assert _DRAFTS, "no prereg drafts found; the glob or the directory moved"


@pytest.mark.parametrize("path", _DRAFTS, ids=lambda p: p.name)
def test_status_is_declared_and_known(path: Path) -> None:
    word = _status_word(path.read_text())
    assert word in _UNFILED | _FILED, f"{path.name}: status word {word!r} is missing or unknown"


@pytest.mark.parametrize("path", _DRAFTS, ids=lambda p: p.name)
def test_filed_draft_has_looks_and_no_to_fill(path: Path) -> None:
    text = path.read_text()
    if _status_word(text) not in _FILED:
        pytest.skip("not past DRAFT")
    assert "TO FILL" not in text, f"{path.name}: filed draft still has TO FILL items"
    assert _LOOKS_HEADING.search(
        text
    ), f"{path.name}: filed draft has no section heading naming its looks"
