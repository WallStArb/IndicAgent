"""The readable card of one frozen book (plan 188-01, todo 825). A recipe is the edge: the card goes
to the private logs and is never committed. The loss limit is sealed (188-06), so it and the loss
inputs stay off. The dates are on the card, but give no limit without `sigma_lr`.
"""

from __future__ import annotations

from pydantic import BaseModel

from src.intelligence.forward.freeze_record import FreezeRecord

NOT_ON_CARD = frozenset({"loss", "loss_horizon_sessions", "loss_z", "loss_limit"})


def render_book_card(record: FreezeRecord) -> str:
    """Markdown with one row per stored field, in the record's order."""
    rows = [
        f"| {name} | {_cell(getattr(record, name))} |"
        for name in type(record).model_fields
        if name not in NOT_ON_CARD
    ]
    blocks = record.promotion_blocks() or ("nothing in this record",)
    return "\n".join(
        [
            f"# Book {record.book}, recipe version {record.recipe_version}",
            "",
            "| Field | Value |",
            "|---|---|",
            *rows,
            "",
            "## What bars promotion",
            "",
            *(f"- {_cell(block)}" for block in blocks),
            "",
            "Net expectation and the breach flag are judged elsewhere.",
            "",
        ]
    )


def _cell(value: object) -> str:
    """One value on one line that cannot end its table cell."""
    if isinstance(value, BaseModel):
        text = ", ".join(f"{k} {_cell(getattr(value, k))}" for k in type(value).model_fields)
    elif isinstance(value, tuple):
        text = "; ".join(_cell(item) for item in value) or "none"
    else:
        text = "none" if value is None else str(value)
    return " ".join(text.split()).replace("\\|", "|").replace("|", "\\|")
