"""One fact, one home (PLANNING-SYSTEM.md): the drift between planning files a test can see."""

import re
from pathlib import Path

PLANNING = Path(__file__).resolve().parents[2] / ".planning"
# STATE holds position and standing rulings; raise this only for a ruling, with the reason here.
STATE_LINE_BUDGET = 160

# "todo 650", "todos 830, 836 and 843"
_TODOS = re.compile(r"\btodos?\s+(\d{3}(?:(?:\s*,\s*|\s+and\s+|\s*/\s*)\d{3})*)", re.IGNORECASE)
_WAITING = re.compile(r"\b(?:pending|waits? (?:on|for)|blocked (?:by|on))\b[^.;|]*", re.IGNORECASE)


def _ids(text: str) -> set[str]:
    return {i for m in _TODOS.finditer(text) for i in re.findall(r"\d{3}", m[1])}


def _files(*folders: str) -> set[str]:
    return {p.name[:3] for f in folders for p in (PLANNING / "todos" / f).glob("[0-9]*.md")}


def _text(name: str) -> str:
    return (PLANNING / name).read_text()


def _blocked_by_cells(table: str) -> str:
    """The ``Blocked by`` column of ROADMAP's table, one cell a line."""
    rows = [line.split("|") for line in table.splitlines() if line.startswith("|")]
    column = next(r.index(" Blocked by ") for r in rows if " Blocked by " in r)
    return "\n".join(r[column] for r in rows if len(r) > column)


def test_nothing_waits_on_a_closed_todo():
    # a closed todo is in completed/ or deleted (the removal rule), so "open" is the test
    waiting = " ; ".join(
        m[0] for name in ("STATE.md", "ROADMAP.md") for m in _WAITING.finditer(_text(name))
    )
    named = _ids(waiting) | _ids(_blocked_by_cells(_text("ROADMAP.md")))
    stale = named - _files("pending", "deferred")
    assert not stale, f"STATE or ROADMAP still waits on closed todos {sorted(stale)}"


def test_every_todo_roadmap_names_has_a_file():
    missing = _ids(_text("ROADMAP.md")) - _files("pending", "deferred", "completed")
    assert not missing, f"ROADMAP names todos with no file: {sorted(missing)}"


def test_state_stays_within_its_line_budget():
    lines = len(_text("STATE.md").splitlines())
    assert lines <= STATE_LINE_BUDGET, f"STATE.md is {lines} lines; replace stale text"


def test_the_patterns_see_what_they_guard():
    assert _ids("todos 830, 836 and 843; todo 650") == {"830", "836", "843", "650"}
    waited = _ids(_WAITING.search("plan 13 waits on todo 482 (branch)")[0])
    assert waited == {"482"} and not waited & _files("pending", "deferred")  # closed, deleted
