"""Reuse of a StepM null-battery record before the battery is launched (todo 772)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

from scripts.research import battery_reuse, stepm_null_battery
from scripts.research.battery_reuse import FAILED, REUSE, RUN, judge
from scripts.research.select_books import battery_refusals

APR = {
    "alpha.selection.stepm.fwer": 0.05,
    "alpha.selection.stepm.block_mean_sessions": 126,
    "alpha.ic_measure.horizons": {"1d": [1, 5]},
}
RECORD = {
    "battery": stepm_null_battery.DEFAULT_BATTERY,
    "schema": "stepm_null_battery_v1",
    "complete": True,
    "failures": [],
    "studentize": "draw",
    "fwer": 0.05,
    "block_mean": 126.0,
    "sessions": 4000,
    "sims_per_cell": 1000,
    "reps": 500,
    "seed_base": 0,
    "horizons": [1, 5],
    "stepm_sha256": stepm_null_battery.stepm_source_sha256(),
}
ARGS = ["--sims", "1000", "--reps", "500", "--fwer", "0.05", "--studentize", "draw"]


def _judge(tmp_path: Path, record: object, *args: str, apr: dict = APR) -> tuple[int, str]:
    path = tmp_path / "record.json"
    if record is not None:
        path.write_text(record if isinstance(record, str) else json.dumps(record))
    code, lines = judge([str(path), *ARGS, *args], apr.__getitem__)
    assert lines[0] == str(path)
    return code, "; ".join(lines[1:])


def test_the_verdict_lines_are_marked_for_the_launcher(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(battery_reuse.sys, "path", list(battery_reuse.sys.path))
    path = tmp_path / "none.json"
    assert battery_reuse.main([str(path)]) == RUN
    assert capsys.readouterr().out.splitlines() == [
        f"judge: {path}",
        "judge: no record at this path",
    ]


def test_the_record_of_the_requested_run_is_reused(tmp_path: Path) -> None:
    assert _judge(tmp_path, RECORD)[0] == REUSE


def test_no_record_runs_the_battery_and_reads_no_apr(tmp_path: Path) -> None:
    assert _judge(tmp_path, None, apr={}) == (RUN, "no record at this path")


@pytest.mark.parametrize("text", ['{"complete": tr', "[]"])
def test_an_unreadable_record_is_not_reused(tmp_path: Path, text: str) -> None:
    assert _judge(tmp_path, text)[0] == RUN


@pytest.mark.parametrize(
    "change",
    [
        {"battery": "src.intelligence.research.null_battery_persistent_h5_stepm"},
        {"schema": "v0"},
        {"complete": False},
        {"sessions": 1500},
        {"sessions": 4000.0},
        {"stepm_sha256": "old"},
        {"studentize": "sample"},
        {"fwer": 0.1},
        {"block_mean": 20.0},
    ],
)
def test_every_field_select_books_checks_refuses_the_record(tmp_path: Path, change: dict) -> None:
    record = {**RECORD, **change}
    code, why = _judge(tmp_path, record)
    assert code == RUN
    # the reasons are select_books' own, word for word
    apr = {k: APR[k] for k in APR if k.startswith("alpha.selection")}
    expected = battery_refusals(record, apr, RECORD["stepm_sha256"])
    assert expected and all(reason in why for reason in expected)


@pytest.mark.parametrize(
    ("change", "args", "word"),
    [
        ({"sims_per_cell": 100}, (), "sims_per_cell"),
        ({"reps": 100}, (), "reps"),
        ({"seed_base": 0}, ("--seed-base", "7"), "seed_base"),
        ({}, ("--block-mean", "20"), "block_mean"),
        ({}, ("--cells", "a"), "partial run"),
        ({"horizons": [1]}, (), "horizons [5]"),
    ],
)
def test_a_record_of_another_run_is_not_reused(
    tmp_path: Path, change: dict, args: tuple[str, ...], word: str
) -> None:
    code, why = _judge(tmp_path, {**RECORD, **change}, *args)
    assert code == RUN and word in why


def test_a_persistent_request_judges_the_record_on_the_persistent_attestation(
    tmp_path: Path,
) -> None:
    code, why = _judge(tmp_path, RECORD, "--studentize", "persistent")
    assert code == RUN and "is not the attested" in why and "different StepM code" in why


PERSISTENT_KAPPA = {
    **RECORD,
    "battery": "src.intelligence.research.null_battery_persistent_h5_stepm",
    "studentize": "persistent_overlap_kappa",
    "seed_base": 25_000_000,
    "stepm_sha256": stepm_null_battery.stepm_source_sha256(True, "persistent_overlap_kappa"),
}
KAPPA_ARGS = (
    "--battery",
    PERSISTENT_KAPPA["battery"],
    "--studentize",
    "persistent_overlap_kappa",
    "--seed-base",
    "25000000",
)


def test_the_persistent_kappa_record_is_reused_for_the_run_it_attests(tmp_path: Path) -> None:
    assert _judge(tmp_path, PERSISTENT_KAPPA, *KAPPA_ARGS)[0] == REUSE


@pytest.mark.parametrize("args", [(), ("--seed-base", "26000000"), ("--sims", "20")])
def test_a_failed_persistent_kappa_block_is_not_re_rolled(
    tmp_path: Path, args: tuple[str, ...]
) -> None:
    record = {**PERSISTENT_KAPPA, "failures": ["pooled"]}
    code, why = _judge(tmp_path, record, *KAPPA_ARGS, *args)
    assert code == FAILED and "pooled" in why


@pytest.mark.parametrize("args", [(), ("--seed-base", "7"), ("--sims", "2000"), ("--reps", "900")])
def test_a_failed_run_is_not_re_rolled(tmp_path: Path, args: tuple[str, ...]) -> None:
    code, why = _judge(tmp_path, {**RECORD, "failures": ["slot_effects"]}, *args)
    assert code == FAILED and "slot_effects" in why


def test_a_failed_run_on_other_code_does_not_block_a_new_one(tmp_path: Path) -> None:
    record = {**RECORD, "failures": ["slot_effects"], "stepm_sha256": "old"}
    assert _judge(tmp_path, record)[0] == RUN


def test_the_defaults_are_the_drivers(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict = {}

    def capture(parser: argparse.ArgumentParser, *_args, **_kwargs):
        seen.update({name: parser.get_default(name) for name in battery_reuse.DRIVER_DEFAULTS})
        seen["sessions"] = parser.get_default("sessions")
        raise SystemExit(0)

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", capture)
    with pytest.raises(SystemExit):
        stepm_null_battery.main()
    assert seen == {**battery_reuse.DRIVER_DEFAULTS, "sessions": stepm_null_battery.REAL_SESSIONS}
