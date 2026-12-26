"""Preregistration drafts in docs/plans follow the "Preregistration drafts" rules in
PLANNING-SYSTEM.md.

A draft (status DRAFT or PARKED) may carry TO FILL items. Once a draft is filed
(ADOPTED, REGISTERED, COUNTED, VOIDED) it has declared looks and no TO FILL left.
An archived stub is exempt. An unknown status word fails, so a new state is a
decision, not a silent pass.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.unit.test_planning_one_home import queue_linked_files

_PLANS = Path(__file__).resolve().parents[2] / "docs" / "plans"
# parked drafts live in archive/ and may still be registered, so they stay under the same rules
# archived before this check reached archive/, and it has no status line
_LEGACY = {"2026-11-27-hb-low-risk-prereg-draft.md"}
_DRAFTS = sorted(
    p
    for p in [*_PLANS.glob("*prereg*draft*.md"), *_PLANS.glob("archive/*prereg*draft*.md")]
    if p.name not in _LEGACY
)
_STATUS = re.compile(r"^\**Status:?\**:?\s*(\w+)(.*)$", re.MULTILINE)
_UNFILED = {"draft", "parked", "archived"}
_FILED = {"adopted", "registered", "counted", "voided"}
_FILED_TOKEN = re.compile(r"\b(ADOPTED|REGISTERED|COUNTED|VOIDED)\b")
# A section that declares the looks; "Disclosed prior looks" and "Disclosure of earlier looks" do not count.
_LOOKS_HEADING = re.compile(
    r"^#+ (?!.*\b(prior|earlier|disclos\w*)\b).*\blooks\b", re.MULTILINE | re.IGNORECASE
)
_HEAD_LINES = 10


def _status(text: str) -> re.Match[str] | None:
    return _STATUS.search("\n".join(text.splitlines()[:_HEAD_LINES]))


def status_word(text: str) -> str | None:
    m = _status(text)
    return m.group(1).lower() if m else None


def test_drafts_exist() -> None:
    assert _DRAFTS, "no prereg drafts found; the glob or the directory moved"


@pytest.mark.parametrize("path", _DRAFTS, ids=lambda p: p.name)
def test_status_is_declared_and_known(path: Path) -> None:
    word = status_word(path.read_text())
    assert word in _UNFILED | _FILED, f"{path.name}: status word {word!r} is missing or unknown"


@pytest.mark.parametrize("path", _DRAFTS, ids=lambda p: p.name)
def test_filed_draft_has_looks_and_no_to_fill(path: Path) -> None:
    text = path.read_text()
    if status_word(text) not in _FILED:
        pytest.skip("not past DRAFT")
    assert "TO FILL" not in text, f"{path.name}: filed draft still has TO FILL items"
    assert _LOOKS_HEADING.search(
        text
    ), f"{path.name}: filed draft has no section heading naming its looks"


@pytest.mark.parametrize("path", _DRAFTS, ids=lambda p: p.name)
def test_unfiled_status_does_not_carry_a_filed_token(path: Path) -> None:
    m = _status(path.read_text())
    if m is None or m.group(1).lower() not in _UNFILED:
        pytest.skip("filed or undeclared")
    hit = _FILED_TOKEN.search(m.group(0))
    assert (
        hit is None
    ), f"{path.name}: status starts {m.group(1)} but names {hit.group(0)}; move the new state first"


@pytest.mark.parametrize("path", _DRAFTS, ids=lambda p: p.name)
def test_unfiled_draft_is_linked_from_its_queue_row(path: Path) -> None:
    if status_word(path.read_text()) not in {"draft", "parked"}:
        pytest.skip("filed, voided or archived")
    assert path in queue_linked_files(), f"{path.name}: no hypothesis queue row links this draft"
