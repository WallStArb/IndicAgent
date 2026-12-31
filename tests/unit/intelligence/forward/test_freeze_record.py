"""The freeze record of a book (plan 188-01): what refuses, and what only blocks promotion."""

import math
from datetime import date

import pytest
from pydantic import ValidationError

from src.intelligence.forward.freeze_record import FreezeRecord, FreezeRequestRecord

RUN = "00000000-0000-4000-8000-000000000001"
SHA = "a" * 64
COMMIT = "b" * 40


def _fields(**changes):
    base = {
        "book": "combined_features",
        "recipe_version": 1,
        "recipe_hash": SHA,
        "combiner": "ridge_multi",
        "construction": "rank_vol_neutral",
        "entry_timing": "next_session_open",
        "holding_sessions": 5,
        "attempt": {
            "run_id": RUN,
            "kind": "book_test",
            "mode": "real",
            "status": "completed",
            "spec_hash": SHA,
            "snapshot_hash": SHA,
            "universe_hash": SHA,
            "code_commit": COMMIT,
            "code_key": SHA,
        },
        "selection": {"source": "ledger entry", "selected_run_ids": (RUN,)},
        "freeze_session": date(2027, 1, 15),
        "other_starts": (),
        "forward_code": {"commit": COMMIT, "code_key": SHA},
        "lock_file_hash": SHA,
        "blas_build": "openblas 0.3",
        "apr_values": (("alpha.x", "1"),),
        "members": ({"name": "f1", "code_key": SHA, "apr_hash": SHA},),
        "member_counts": ((date(2026, 11, 30), 6000),),
        "shaping_models": (
            {
                "model": "m1",
                "training_cutoff": date(2026, 10, 31),
                "cutoff_precision": "month",
                "source": "vendor page",
            },
        ),
        "confirmation_statistic": "E17 one-sided t",
        "last_scored_session": date(2028, 1, 14),
        "test_date": date(2028, 1, 25),
        "loss": {"sigma_lr": 0.01, "breach_rate": 0.01},
        "delisting_return": -0.3,
        "delisting_source": "design 12.2",
        "assumed_cost_bp": 5.0,
        "assumed_capacity_usd": 1e6,
        "retirement_conditions": ("loss limit breached",),
    }
    return {**base, **changes}


def _record(**changes):
    return FreezeRequestRecord(**_fields(**changes)).freeze()


def _attempt(**changes):
    return {"attempt": {**_fields()["attempt"], **changes}}


def _model(**changes):
    return {"shaping_models": ({**_fields()["shaping_models"][0], **changes},)}


def test_a_complete_record_is_promotable_and_cannot_be_changed():
    record = _record()
    assert record.promotion_blocks() == ()
    with pytest.raises(ValidationError):
        record.book = "other"


@pytest.mark.parametrize("field", sorted(_fields()))
def test_every_field_is_required(field):
    fields = _fields()
    del fields[field]
    with pytest.raises(ValidationError):
        FreezeRequestRecord(**fields)


@pytest.mark.parametrize(
    "changes",
    [
        {"combiner": "equal_weight"},
        {"construction": "decile"},
        _attempt(kind="evidence"),
        _attempt(mode="exploration"),
        _attempt(status="guard_failed"),
        {"selection": {"source": "x", "selected_run_ids": ("0" * 8 + RUN[8:-1] + "2",)}},
        {"members": ()},
        {"members": _fields()["members"] * 2},
        {"member_counts": ()},
        {"member_counts": ((date(2026, 11, 30), -5),)},
        {"apr_values": ()},
        {"apr_values": (("b", "1"), ("a", "1"))},
        {"apr_values": (("a", "1"), ("a", "2"))},
        {"holding_sessions": 10},
        {"entry_timing": "close"},
        {"lock_file_hash": "short"},
        {"retirement_conditions": ()},
        {"delisting_return": -1.5},
        {"delisting_return": math.nan},
        {"loss": {"sigma_lr": 0.0, "breach_rate": 0.01}},
        {"loss": {"sigma_lr": math.inf, "breach_rate": 0.01}},
        {"assumed_cost_bp": math.nan},
        {"freeze_session": date(2027, 1, 16)},  # a Saturday
    ],
)
def test_what_refuses(changes):
    with pytest.raises(ValidationError):
        _record(**changes)


def test_forward_start_is_the_first_session_after_the_freeze():
    # Friday 01-15; Monday 01-18 is a holiday.
    assert _record().forward_start == date(2027, 1, 19)


def test_forward_start_is_the_latest_of_every_start():
    late = {**_fields()["shaping_models"][0], "training_cutoff": date(2027, 2, 28)}
    models = (*_fields()["shaping_models"], late)
    assert _record(shaping_models=models).forward_start == date(2027, 3, 1)
    starts = ({"reason": "preregistration", "first_date": date(2027, 4, 5)},)
    assert _record(shaping_models=models, other_starts=starts).forward_start == date(2027, 4, 5)


def test_the_test_date_is_at_least_six_sessions_after_the_last_scored_signal():
    # 2028-01-17 is a holiday, so the sixth session after 01-14 is 01-25.
    with pytest.raises(ValidationError, match="six sessions"):
        _record(test_date=date(2028, 1, 24))


def test_a_last_scored_signal_before_the_forward_start_refuses():
    with pytest.raises(ValidationError, match="forward start"):
        _record(last_scored_session=date(2027, 1, 15), test_date=date(2027, 2, 1))


def test_the_loss_limit_uses_the_sessions_from_forward_start_to_the_test_date():
    record = _record(last_scored_session=date(2027, 1, 20), test_date=date(2027, 2, 1))
    assert record.loss_horizon_sessions == 9  # 01-20 to 02-01
    assert record.loss_z == pytest.approx(2.81, abs=0.005)
    assert record.loss_limit == pytest.approx(record.loss_z * 0.01 * 3)


@pytest.mark.parametrize(
    ("changes", "word"),
    [
        (
            _model(training_cutoff=None, source=None),
            "cutoff",
        ),
        ({"shaping_models": ()}, "model"),
        ({"assumed_cost_bp": None}, "cost"),
        ({"assumed_capacity_usd": None}, "capacity"),
        (
            {"last_scored_session": date(2030, 1, 4), "test_date": date(2030, 1, 22)},
            "three years",
        ),
    ],
)
def test_what_blocks_promotion_but_never_the_freeze(changes, word):
    blocks = _record(**changes).promotion_blocks()
    assert len(blocks) == 1 and word in blocks[0]


def test_a_cutoff_without_its_source_refuses():
    with pytest.raises(ValidationError, match="source"):
        _record(**_model(source=None))


def test_a_month_cutoff_is_its_last_day():
    with pytest.raises(ValidationError, match="last day"):
        _record(**_model(training_cutoff=date(2026, 10, 1)))
    _record(**_model(training_cutoff=date(2026, 10, 1), cutoff_precision="day"))


def test_the_stored_record_reads_back_the_same():
    record = _record()
    assert FreezeRecord.model_validate(record.model_dump()) == record
    assert FreezeRecord.model_validate_json(record.model_dump_json()) == record


def test_a_stored_record_never_asks_the_calendar_again(monkeypatch):
    stored = _record().model_dump_json()

    def _refuse(*_):
        raise AssertionError("the calendar was read")

    monkeypatch.setattr("src.intelligence.forward.freeze_record.nyse_sessions", _refuse)
    assert FreezeRecord.model_validate_json(stored).promotion_blocks() == ()


@pytest.mark.parametrize(
    "change", [{"loss_limit": 1e9}, {"loss_z": 1.0}, {"forward_start": date(2020, 1, 2)}]
)
def test_a_stored_record_that_contradicts_itself_refuses(change):
    with pytest.raises(ValidationError):
        FreezeRecord.model_validate({**_record().model_dump(), **change})


def test_a_refusal_does_not_print_the_loss_sigma():
    with pytest.raises(ValidationError) as error:
        _record(loss={"sigma_lr": -0.0123, "breach_rate": 0.01})
    assert "0123" not in str(error.value)


def test_three_years_are_counted_to_the_day():
    changes = {"freeze_session": date(2027, 3, 30), "last_scored_session": date(2030, 3, 15)}
    record = _record(**changes, test_date=date(2030, 3, 29))
    assert record.forward_start == date(2027, 3, 31)
    assert record.promotion_blocks() == ()
    assert record.model_copy(update={"test_date": date(2030, 4, 1)}).promotion_blocks()
