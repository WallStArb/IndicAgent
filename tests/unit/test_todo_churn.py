"""tools/todo_churn.py: the render and the day arithmetic (no git needed)."""

from datetime import date

from tools.todo_churn import _row, first_dates, render


def test_a_deleted_todo_is_closed_and_a_moved_one_is_not():
    p = ".planning/todos"
    log = (
        f"\x002026-12-03\n\nD\t{p}/pending/8-x.md\nD\t{p}/pending/9-y.md\nA\t{p}/deferred/9-y.md\n"
        f"\x002026-12-01\n\nA\t{p}/pending/8-x.md\nA\t{p}/pending/9-y.md\n"
    )
    filed, closed = first_dates(log)
    assert filed == {8: date(2026, 12, 1), 9: date(2026, 12, 1)}
    assert closed == {8: date(2026, 12, 3)}


def test_row_shares_and_median():
    row = _row("2026-11", [0, 0, 1, 5])
    assert "4" in row and "50%" in row and "75%" in row


def test_render_has_an_all_row_and_handles_empty_month():
    text = render({"2026-11": [0, 3], "2026-12": []})
    assert text.splitlines()[-1].startswith("all")
    assert "2026-12  0" in text
