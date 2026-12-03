"""tools/todo_churn.py: the render and the day arithmetic (no git needed)."""

from tools.todo_churn import _row, render


def test_row_shares_and_median():
    row = _row("2026-11", [0, 0, 1, 5])
    assert "4" in row and "50%" in row and "75%" in row


def test_render_has_an_all_row_and_handles_empty_month():
    text = render({"2026-11": [0, 3], "2026-12": []})
    assert text.splitlines()[-1].startswith("all")
    assert "2026-12  0" in text
