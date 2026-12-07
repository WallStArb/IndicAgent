"""Per-cell writes, resume and merge of scripts/research/e17_null_battery.py (todo 442 review)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from scripts.research import certify_fitted_books
from scripts.research import e17_null_battery as driver

BATTERY = "tests.unit.research.fake_e17_battery"


def _run(monkeypatch, capsys, out: Path, *extra: str) -> int:
    argv = ["e17", str(out), "--battery", BATTERY, "--sims", "30", "--workers", "2", *extra]
    monkeypatch.setattr(sys, "argv", argv)
    code = driver.main()
    capsys.readouterr()
    return code


def _stable(record: dict) -> dict:
    return {k: v for k, v in record.items() if k != "seconds"}


def test_per_cell_files_merge_to_the_record_of_a_run_without_them(
    tmp_path, monkeypatch, capsys
) -> None:
    _run(monkeypatch, capsys, tmp_path / "plain.json", "--seed-base", "7")
    cells = tmp_path / "cells"
    _run(
        monkeypatch, capsys, tmp_path / "merged.json", "--seed-base", "7", "--cell-dir", str(cells)
    )
    assert sorted(p.name for p in cells.glob("*.json")) == ["alpha.json", "diag.json"]
    assert not list(cells.glob("*.tmp"))
    plain = json.loads((tmp_path / "plain.json").read_text())
    merged = json.loads((tmp_path / "merged.json").read_text())
    assert _stable(plain) == _stable(merged)
    # seeds are base + 10,000 k + i, as without --cell-dir: the second cell starts at 10,007
    diag = json.loads((cells / "diag.json").read_text())
    assert diag["k"] == 1 and diag["draws"]["book_x"][0][1] == pytest.approx(
        ((10_007 * 2654435761) % 1000) / 1000.0
    )


def test_a_rerun_skips_finished_cells_and_computes_only_the_missing_one(
    tmp_path, monkeypatch, capsys
) -> None:
    cells = tmp_path / "cells"
    _run(monkeypatch, capsys, tmp_path / "a.json", "--cell-dir", str(cells))
    first = (cells / "alpha.json").read_text()
    (cells / "diag.json").unlink()  # a kill between cells
    code = _run(monkeypatch, capsys, tmp_path / "b.json", "--cell-dir", str(cells))
    assert code in (0, 1)
    assert (cells / "alpha.json").read_text() == first  # untouched, not recomputed
    assert (cells / "diag.json").exists()
    assert _stable(json.loads((tmp_path / "a.json").read_text())) == _stable(
        json.loads((tmp_path / "b.json").read_text())
    )


def test_progress_is_logged_per_cell_with_elapsed_time(tmp_path, monkeypatch, capsys) -> None:
    argv = ["e17", str(tmp_path / "o.json"), "--battery", BATTERY, "--sims", "30", "--workers", "2"]
    monkeypatch.setattr(sys, "argv", [*argv, "--cell-dir", str(tmp_path / "c")])
    driver.main()
    text = capsys.readouterr().out
    assert "cell 1/2 alpha: 30/30 sims" in text and "s total" in text
    assert "cell 2/2 diag: written" in text


def test_a_cell_file_that_disagrees_with_the_command_refuses(tmp_path, monkeypatch, capsys) -> None:
    cells = tmp_path / "cells"
    _run(monkeypatch, capsys, tmp_path / "a.json", "--cell-dir", str(cells))
    with pytest.raises(SystemExit, match="seed_base"):
        _run(monkeypatch, capsys, tmp_path / "b.json", "--cell-dir", str(cells), "--seed-base", "5")


def test_an_incomplete_cell_directory_does_not_merge(tmp_path, monkeypatch, capsys) -> None:
    cells = tmp_path / "cells"
    _run(monkeypatch, capsys, tmp_path / "a.json", "--cell-dir", str(cells))
    (cells / "alpha.json").unlink()
    with pytest.raises(SystemExit, match="of 2 are present"):
        driver.merge_cell_records(cells)
    with pytest.raises(SystemExit, match="holds no cell files"):
        driver.merge_cell_records(tmp_path / "empty")


def test_merge_only_writes_the_record_without_simulating(tmp_path, monkeypatch, capsys) -> None:
    cells = tmp_path / "cells"
    _run(monkeypatch, capsys, tmp_path / "a.json", "--cell-dir", str(cells))
    _run(monkeypatch, capsys, tmp_path / "m.json", "--cell-dir", str(cells), "--merge-only")
    assert _stable(json.loads((tmp_path / "a.json").read_text())) == _stable(
        json.loads((tmp_path / "m.json").read_text())
    )


def test_the_certificate_writer_takes_a_cell_directory_through_the_same_merge() -> None:
    assert certify_fitted_books.e17_null_battery.merge_cell_records is driver.merge_cell_records
