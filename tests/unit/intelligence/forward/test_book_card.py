"""The readable card of a frozen book (plan 188-01, todo 825)."""

from src.intelligence.forward.book_card import IN_TITLE, NOT_ON_CARD, ON_CARD, render_book_card
from src.intelligence.forward.freeze_record import FreezeRecord
from tests.unit.intelligence.forward.test_freeze_record import _record


def test_every_stored_field_is_placed_in_exactly_one_list():
    lists = [*ON_CARD, *IN_TITLE, *NOT_ON_CARD]
    assert sorted(lists) == sorted(FreezeRecord.model_fields)
    card = render_book_card(_record())
    assert all(f"| {name} |" in card for name in ON_CARD)


def test_a_loss_parameter_among_the_apr_values_is_left_off():
    pairs = (("alpha.x", "1"), ("infra.book_forward.loss_breach_rate", "0.0173"))
    card = render_book_card(_record(apr_values=pairs))
    assert "alpha.x" in card and "0.0173" not in card


def test_the_card_shows_nothing_of_the_loss_limit():
    record = _record(loss={"sigma_lr": 0.0123, "breach_rate": 0.0173})
    card = render_book_card(record)
    for value in (record.loss.sigma_lr, record.loss.breach_rate, record.loss_z, record.loss_limit):
        assert str(value)[:6] not in card
    assert "loss_" not in card and "sigma" not in card


def test_the_card_says_what_bars_promotion_and_never_that_it_is_allowed():
    blocked = render_book_card(_record(assumed_cost_bp=None))
    assert "no assumed cost" in blocked
    clear = render_book_card(_record())
    assert "nothing in this record" in clear and "judged elsewhere" in clear


def test_a_value_cannot_break_the_table():
    card = render_book_card(_record(delisting_source="a | b\nc"))
    assert "a \\| b c" in card


def test_the_same_record_gives_the_same_card():
    assert render_book_card(_record()) == render_book_card(_record())
