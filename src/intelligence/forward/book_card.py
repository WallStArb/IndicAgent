"""The readable card of one frozen book (plan 188-01, todo 825). A recipe is the edge: the card goes
to the private logs and is never committed. The loss limit is sealed (188-06), so it and the loss
inputs stay off. The dates are on the card, but give no limit without `sigma_lr`.
"""

from __future__ import annotations

from pydantic import BaseModel

from src.intelligence.forward.freeze_record import FreezeRecord

ON_CARD = (
    "recipe_hash combiner construction entry_timing holding_sessions attempt selection "
    "freeze_session other_starts forward_code lock_file_hash blas_build apr_values members "
    "member_counts shaping_models confirmation_statistic last_scored_session test_date "
    "delisting_return delisting_source assumed_cost_bp assumed_capacity_usd "
    "retirement_conditions forward_start"
).split()
# Named so that a new field of the record has to be placed in one list or the other.
IN_TITLE = frozenset({"book", "recipe_version"})
NOT_ON_CARD = frozenset({"loss", "loss_horizon_sessions", "loss_z", "loss_limit"})


def render_book_card(record: FreezeRecord) -> str:
    """Markdown with one row per field of `ON_CARD`."""
    shown = {name: getattr(record, name) for name in ON_CARD}
    shown["apr_values"] = tuple(pair for pair in record.apr_values if "loss" not in pair[0])
    rows = [f"| {name} | {_cell(value)} |" for name, value in shown.items()]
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
