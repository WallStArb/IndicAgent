"""One fact, one home (PLANNING-SYSTEM.md): the drift between planning files a test can see."""

import functools
import re
import subprocess
from pathlib import Path

import pytest

from tools import todo_claims

REPO = Path(__file__).resolve().parents[2]
PLANNING = REPO / ".planning"
PLANS = REPO / "docs" / "plans"
IDEAS = REPO / "docs" / "ideas"
QUEUE = IDEAS / "2026-12-04-post-sweep-hypothesis-queue.md"
BLUEPRINT = IDEAS / "platform-blueprint.md"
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


def _blocked_by_cells(text: str) -> str:
    """The ``Blocked by`` column of the later milestones in PRIORITIES, one cell a line."""
    table = text.partition("| Milestone | Done when | Blocked by |")[2].partition("\n\n")[0]
    assert table, "PRIORITIES has no later-milestones table"
    return "\n".join(line.split("|")[3] for line in table.splitlines() if line.startswith("|"))


def _waited(name: str) -> set[str]:
    text = _text(name)
    ids = {i for p in _paragraphs(text) for m in _WAITING.finditer(p) for i in _ids(m[0])}
    if name == "ROADMAP.md":  # an unchecked plan line is owed as a whole
        ids |= {i for p in _paragraphs(text) if p.startswith("- [ ]") for i in _ids(p)}
    return ids


def test_nothing_waits_on_a_closed_todo():
    # a closed todo is in completed/ or deleted (the removal rule), so "open" is the test
    milestones = _ids(_blocked_by_cells(_text("todos/PRIORITIES.md")))
    assert milestones, "the later-milestones pattern matched nothing"
    stale = (_waited("STATE.md") | _waited("ROADMAP.md") | milestones) - _files(
        "pending", "deferred"
    )
    assert not stale, f"STATE, ROADMAP or the later milestones wait on closed todos {sorted(stale)}"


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


# Defects held on 2026-12-26. Growth fails; a fix lowers the number in the same commit. Never raise one.
HELD = {
    "retired_home": 0,
    "deferred_without_gate": 0,
    "gate_names_closed_todo": 0,
    "row_status": 0,
    "row_without_link": 0,
    "idea_doc_unlinked": 0,
    "plan_without_owner": 0,
    "archive_not_prereg": 50,
    "plan_home_cites_lead_logs": 0,
}
_ROW_STATUS = re.compile(r"(?:not started|drafted|filed|running|read|parked|dropped)\b")
_LINK = re.compile(r"\]\(([^)\s]+)\)")
_ROW_FLOOR = 90  # a lower count is a broken parse
_ROWS = 167  # rows are never deleted; raise this when one is added


@functools.cache
def queue_rows() -> tuple[tuple[str, ...], ...]:
    """The cells of every idea row in the hypothesis queue's tables."""
    rows, in_table = [], False
    for line in QUEUE.read_text().splitlines():
        if not line.startswith("|"):
            in_table = False
        elif line.startswith("| Idea | What it is |"):
            in_table = True
        elif in_table and not line.startswith("|---"):
            rows.append(tuple(cell.strip() for cell in line.strip().strip("|").split("|")))
    assert len(rows) >= _ROW_FLOOR, f"only {len(rows)} queue rows parsed; the table heading moved?"
    return tuple(rows)


def _linked_files(text: str, base: Path) -> set[Path]:
    """The repo files a text's relative Markdown links point at."""
    targets = (link.split("#")[0] for link in _LINK.findall(text) if "://" not in link)
    return {(base / target).resolve() for target in targets if target}


def queue_linked_files() -> set[Path]:
    return _linked_files("\n".join(cell for row in queue_rows() for cell in row), IDEAS)


def _deferred_gates() -> dict[str, str]:
    return {
        p.name: dict(todo_claims.frontmatter(p.read_text())).get("gate", "")
        for p in sorted((PLANNING / "todos" / "deferred").glob("*.md"))
    }


def _plan_owner_text() -> str:
    """Everything that can own or pin a root plan: open work, the plan homes, runbooks, the ledger
    and code."""
    tracked = subprocess.run(
        ["git", "ls-files", "*.py", "*.sql", "*.yaml", "*.sh", ".planning/todos/pending",
         ".planning/todos/deferred", ".planning/todos/PRIORITIES.md", ".planning/ROADMAP.md",
         ".planning/STATE.md", "CLAUDE.md", "docs/operations",
         "docs/plans/methodology-change-ledger.md"],
        cwd=REPO, capture_output=True, text=True, check=True,
    ).stdout.splitlines()  # fmt: skip
    this_file = Path(__file__).resolve()
    paths = (REPO / name for name in tracked)
    return "\n".join(p.read_text(errors="ignore") for p in paths if p.is_file() and p != this_file)


@functools.cache
def _defects() -> dict[str, list[str]]:
    open_todos = _files("pending", "deferred")
    gates = _deferred_gates()
    linked = queue_linked_files() | _linked_files(BLUEPRINT.read_text(), IDEAS)
    owners = _plan_owner_text()
    homes = "".join(_text(n) for n in ("STATE.md", "todos/PRIORITIES.md", "ROADMAP.md"))
    return {
        "retired_home": [n for n in ("IDEAS.md", "seeds") if (PLANNING / n).exists()],
        "deferred_without_gate": [name for name, gate in gates.items() if not gate],
        "gate_names_closed_todo": [n for n, gate in gates.items() if _ids(gate) - open_todos],
        "row_status": [row[0] for row in queue_rows() if not _ROW_STATUS.match(row[2])],
        "row_without_link": [row[0] for row in queue_rows() if not _LINK.search(row[-1])],
        "idea_doc_unlinked": [
            p.name for p in IDEAS.rglob("*.md") if p not in linked | {QUEUE, BLUEPRINT}
        ],
        "plan_without_owner": [p.name for p in PLANS.glob("*.md") if p.stem not in owners],
        "archive_not_prereg": [
            p.name for p in (PLANS / "archive").glob("*.md") if "prereg" not in p.name
        ],
        "plan_home_cites_lead_logs": sorted(set(re.findall(r"logs/lead/[\w./-]*\w", homes))),
    }


@pytest.mark.parametrize("name", sorted(HELD))
def test_held_defects_only_shrink(name):
    found = sorted(_defects()[name])
    assert len(found) <= HELD[name], f"{name} grew past {HELD[name]}: {found}"
    assert len(found) == HELD[name], f"{name} shrank: lower HELD[{name!r}] to {len(found)}"


def test_queue_rows_are_well_formed():
    rows = queue_rows()
    assert len(rows) == _ROWS, "a row was deleted, or raise _ROWS for a new one"
    names = [row[0] for row in rows]
    assert len(set(names)) == len(names), "two queue rows share a name"
    for row in rows:
        assert len(row) == 6, f"{row[0]}: {len(row)} cells, expected 6"
        assert row[4], f"{row[0]}: the looks cell is empty"
        if re.match(r"(?:filed|running|read)\b", row[2]):
            assert re.search(r"methodology-change-ledger|todos/|prereg", row[-1]), (
                f"{row[0]}: {row[2]!r} names no ledger entry, preregistration or todo"
            )  # fmt: skip
    dead = sorted(str(p.relative_to(REPO)) for p in queue_linked_files() if not p.exists())
    assert not dead, f"queue rows link files that do not exist: {dead}"
