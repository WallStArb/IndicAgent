"""One fact, one home (PLANNING-SYSTEM.md): the drift between planning files a test can see."""

import re
from pathlib import Path

PLANNING = Path(__file__).resolve().parents[2] / ".planning"
# STATE holds position and standing rulings; raise this only for a ruling, with the reason here.
# Characters, not lines: a long line must not hide growth.
STATE_BUDGET = 19_500

# "todo 650", "todos 830, 836, and 843"
_TODOS = re.compile(
    r"\btodos?\s+(\d{3}(?:(?:\s*,(?:\s*and\b)?\s*|\s+and\s+|\s*/\s*)\d{3})*)", re.IGNORECASE
)
# the words after which a todo is still owed, up to the end of the sentence or table cell
_WAITING = re.compile(
    r"(?<!no longer )\b(?:pending|wait(?:s|ing)? (?:on|for)|blocked (?:by|on)|depends on|held by|follows"
    r"|folded into)\b(?:(?!\.\s)[^;|])*",
    re.IGNORECASE,
)


def _ids(text: str) -> set[str]:
    return {i for m in _TODOS.finditer(text) for i in re.findall(r"\d{3}", m[1])}


def _files(*folders: str) -> set[str]:
    return {p.name[:3] for f in folders for p in (PLANNING / "todos" / f).glob("[0-9]*.md")}


def _text(name: str) -> str:
    return (PLANNING / name).read_text()


def _paragraphs(text: str) -> list[str]:
    """Each paragraph or list item as one line, so a wrapped sentence stays whole."""
    return [" ".join(b.split()) for b in re.split(r"\n\s*\n|\n(?=- |\|)", text)]


def _blocked_by_cells(table: str) -> str:
    """The ``Blocked by`` column of ROADMAP's table, one cell a line."""
    rows = [line.split("|") for line in table.splitlines() if line.startswith("|")]
    column = next(r.index(" Blocked by ") for r in rows if " Blocked by " in r)
    return "\n".join(r[column] for r in rows if len(r) > column)


def _waited(name: str) -> set[str]:
    text = _text(name)
    ids = {i for p in _paragraphs(text) for m in _WAITING.finditer(p) for i in _ids(m[0])}
    if name == "ROADMAP.md":  # an unchecked plan line and a Blocked by cell are owed as a whole
        ids |= {i for p in _paragraphs(text) if p.startswith("- [ ]") for i in _ids(p)}
        ids |= _ids(_blocked_by_cells(text))
    return ids


def test_nothing_waits_on_a_closed_todo():
    # a closed todo is in completed/ or deleted (the removal rule), so "open" is the test
    stale = (_waited("STATE.md") | _waited("ROADMAP.md")) - _files("pending", "deferred")
    assert not stale, f"STATE or ROADMAP still waits on closed todos {sorted(stale)}"


def test_every_todo_roadmap_names_has_a_file():
    missing = _ids(_text("ROADMAP.md")) - _files("pending", "deferred", "completed")
    assert not missing, f"ROADMAP names todos with no file: {sorted(missing)}"


def test_state_stays_within_its_budget():
    size = len(_text("STATE.md"))
    assert size <= STATE_BUDGET, f"STATE.md is {size} characters; replace stale text"


def test_the_patterns_see_what_they_guard():
    assert _ids("todos 830, 836, and 843; todo 650") == {"830", "836", "843", "650"}
    for phrase in ("waits on todo 482", "waiting on todo 482", "depends on v3.5 and todo 482",
                   "held by todo 482", "folded into todo 482"):  # fmt: skip
        assert _ids(_WAITING.search(phrase)[0]) == {"482"}, phrase
    assert not _WAITING.search("no longer waits on todo 482")
    assert "482" not in _files("pending", "deferred")  # closed, deleted
    assert _waited("ROADMAP.md"), "the ROADMAP patterns matched nothing"
