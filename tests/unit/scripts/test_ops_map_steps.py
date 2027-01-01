"""The nightly's map steps (todo 857): what runs, in what order, and what stops it."""

import json
from datetime import date
from pathlib import Path

import pytest

from scripts.ops.bars import ops_map_steps as steps
from src.intelligence.bars.map_brake import ListState

TODAY = date(2027, 1, 3)
LIMITS = steps.Limits(max_age_days=1, max_drop_share=0.005, max_ends=2, max_new=2)


class Writers:
    """Stands for the processes: writes the planner's files and prints what each writer prints."""

    def __init__(self, ends=1, new=1, renames=0, fail=None):
        self.ends, self.new, self.renames, self.fail = ends, new, renames, fail
        self.calls: list[str] = []

    def __call__(self, argv):
        name = next(
            (a for a in argv if a in ("--end-spans", "--pit-increment", "--pit-install")), argv[0]
        ).rsplit(".", 1)[-1]
        self.calls.append(name)
        if name == self.fail:
            return 1, ""
        if name == "ops_span_end_plan":
            out = Path(argv[argv.index("--out") + 1])
            out.mkdir(parents=True)
            for file, n in (("ends", self.ends), ("renames", self.renames), ("review", 0)):
                (out / f"{file}.csv").write_text("symbol\n" + "X\n" * n)
            return 0, f"{self.ends} spans to end, sha256 abc123\n"
        if name == "--pit-increment":
            built = Path(argv[argv.index("--out") + 1]) / "20270103_6195ae11abff"
            built.mkdir(parents=True)
            rows = ("held_1b-price", "held_1b-price", "rename_proposed", "held_stock")
            (built / "span_accounting.csv").write_text(
                "kind,disposition\n" + "".join(f"increment,{r}\n" for r in rows)
            )
            report = {
                "out": str(built),
                "map": "20270103_6195ae11abff",
                "install_spans_sha256": "f" * 64,
                "diff": {"new_securities": self.new},
            }
            return 0, '{"event": "log line"}\n' + json.dumps(report, indent=2) + "\n"
        return 0, ""


@pytest.fixture
def night(tmp_path, monkeypatch):
    (tmp_path / "maps" / "20261121_6195ae11abff").mkdir(parents=True)
    (tmp_path / "maps" / "20261121_6195ae11abff" / "gap_list.csv").write_text("")
    rows = {"tickers_active": 13257, "tickers_delisted": 23865}
    (tmp_path / "state.json").write_text(json.dumps(rows))
    monkeypatch.setattr(
        steps,
        "read_lists",
        lambda root: {k: ListState("20270103", TODAY, n) for k, n in rows.items()},
    )

    def run(writers):
        return steps.update_map(
            data_root=tmp_path,
            map_root=tmp_path / "maps",
            state_path=tmp_path / "state.json",
            out=tmp_path / "out",
            limits=LIMITS,
            today=TODAY,
            run=writers,
        )

    run.root = tmp_path
    return run


def test_ends_run_before_the_increment_is_built(night):
    writers = Writers(renames=3)
    result = night(writers)
    assert writers.calls == [
        "reference_raw_writer",
        "ops_span_end_plan",
        "--end-spans",
        "--pit-increment",
        "--pit-install",
    ]
    assert (result.refused, result.ends, result.opened, result.renames) == ("", 1, 1, 4)
    assert (result.held, result.held_stocks) == ({"held_1b-price": 2}, 1)


def test_nothing_to_end_and_nothing_new_apply_nothing(night):
    writers = Writers(ends=0, new=0)
    assert night(writers).refused == ""
    assert "--end-spans" not in writers.calls and "--pit-install" not in writers.calls


def test_a_short_list_stops_everything_before_a_write(night, monkeypatch):
    monkeypatch.setattr(
        steps,
        "read_lists",
        lambda root: {
            "tickers_active": ListState("20270103", TODAY, 6000),
            "tickers_delisted": ListState("20270103", TODAY, 23865),
        },
    )
    writers = Writers()
    assert "tickers_active" in night(writers).refused
    assert writers.calls == []
    assert json.loads((night.root / "state.json").read_text())["tickers_active"] == 13257


def test_too_many_ends_are_not_applied(night):
    writers = Writers(ends=3)
    assert "span ends" in night(writers).refused
    assert writers.calls == ["reference_raw_writer", "ops_span_end_plan"]


def test_too_many_new_securities_are_not_installed(night):
    writers = Writers(new=3)
    result = night(writers)
    assert "new securities" in result.refused and result.ends == 1
    assert "--pit-install" not in writers.calls


def test_a_failed_writer_stops_the_later_steps(night):
    writers = Writers(fail="--end-spans")
    assert night(writers).refused == "ends exited 1"
    assert writers.calls[-1] == "--end-spans"


def test_a_map_installed_today_is_not_built_on_again(night):
    (night.root / "maps" / "20270103_6195ae11abff").mkdir()
    (night.root / "maps" / "20270103_6195ae11abff" / "gap_list.csv").write_text("")
    writers = Writers()
    assert "installed today" in night(writers).refused
    assert "--pit-increment" not in writers.calls


def test_a_rehearsal_applies_nothing_and_records_no_list(night, monkeypatch):
    seen: list[list[str]] = []
    writers = Writers()
    (night.root / "state.json").write_text('{"tickers_active": 13000, "tickers_delisted": 23000}')

    def spy(argv):
        seen.append(list(argv))
        return writers(argv)

    result = steps.update_map(
        data_root=night.root,
        map_root=night.root / "maps",
        state_path=night.root / "state.json",
        out=night.root / "out2",
        limits=LIMITS,
        today=TODAY,
        apply=False,
        run=spy,
    )
    assert result.refused == "" and not any("--apply" in argv for argv in seen)
    assert "13000" in (night.root / "state.json").read_text()
