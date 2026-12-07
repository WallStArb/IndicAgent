"""Per-cell writes, resume and merge of scripts/research/e17_null_battery.py (todo 442 review)."""

from __future__ import annotations

import json
import subprocess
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


MULTI = "src.intelligence.research.null_battery_combined_features"


def test_the_multi_battery_refuses_a_counted_base_without_the_member_set_file(tmp_path) -> None:
    # review finding: without the resolved file the cells silently run the plan's 199 at 1,164
    refusal = driver.member_set_refusal(MULTI, 4_420_000, root=tmp_path)
    assert refusal is not None
    assert "e17_member_set_ridge_multi.json" in refusal
    assert "resolve_combined_member_set.py" in refusal
    assert driver.member_set_refusal(MULTI, 0, root=tmp_path) is not None


def test_the_multi_battery_runs_at_a_smoke_base_or_with_the_member_set_file(tmp_path) -> None:
    for base in (9_442_000, 9_472_000):
        assert driver.member_set_refusal(MULTI, base, root=tmp_path) is None
    member_set = tmp_path / "research/certificates/e17_member_set_ridge_multi.json"
    member_set.parent.mkdir(parents=True)
    member_set.write_text(json.dumps({"members": 150, "max_member_memory": 800}))
    assert driver.member_set_refusal(MULTI, 4_420_000, root=tmp_path) is None
    assert driver.member_set_refusal(BATTERY, 4_420_000, root=tmp_path / "x") is None


def test_main_refuses_the_multi_battery_before_any_simulation(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(driver.cert, "CODE_ROOT", tmp_path)  # a checkout without the file
    monkeypatch.setattr(driver, "make_worker_pool", lambda *a, **k: pytest.fail("simulated"))
    argv = ["e17", str(tmp_path / "o.json"), "--battery", MULTI, "--seed-base", "4420000"]
    monkeypatch.setattr(sys, "argv", [*argv, "--cell-dir", str(tmp_path / "c")])
    with pytest.raises(SystemExit, match="e17_member_set_ridge_multi.json is absent"):
        driver.main()
    assert not (tmp_path / "c").exists()


def test_an_untracked_or_edited_member_set_file_marks_the_record_dirty(
    tmp_path, monkeypatch
) -> None:
    def git(*args: str) -> None:
        subprocess.run(
            ["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@t", *args],
            check=True,
            capture_output=True,
        )

    git("init", "-q")
    git("commit", "-q", "--allow-empty", "-m", "root")
    monkeypatch.setattr(driver.cert, "CODE_ROOT", tmp_path)
    member_set = tmp_path / driver.cert.MEMBER_SET_FILE
    assert driver._provenance(MULTI)["dirty_certified_code"] == []
    member_set.parent.mkdir(parents=True)
    member_set.write_text('{"members": 150, "max_member_memory": 800}')
    assert driver.cert.MEMBER_SET_FILE in driver._provenance(MULTI)["dirty_certified_code"]
    git("add", driver.cert.MEMBER_SET_FILE)
    git("commit", "-q", "-m", "set")
    assert driver._provenance(MULTI)["dirty_certified_code"] == []
    member_set.write_text('{"members": 151, "max_member_memory": 800}')
    assert driver.cert.MEMBER_SET_FILE in driver._provenance(MULTI)["dirty_certified_code"]


def test_dirty_certified_code_refuses_a_counted_start_but_not_a_smoke() -> None:
    dirty = {"dirty_certified_code": ["M", "src/intelligence/research/combiner_multi.py"]}
    refusal = driver.dirty_code_refusal(MULTI, 4_420_000, dirty)
    assert refusal is not None and "combiner_multi.py" in refusal
    assert driver.dirty_code_refusal(MULTI, 9_442_000, dirty) is None
    assert driver.dirty_code_refusal(MULTI, 4_420_000, {"dirty_certified_code": []}) is None
    assert driver.dirty_code_refusal(BATTERY, 4_420_000, dirty) is None


def test_main_refuses_to_start_on_dirty_certified_code(tmp_path, monkeypatch) -> None:
    member_set = tmp_path / driver.cert.MEMBER_SET_FILE
    member_set.parent.mkdir(parents=True)
    member_set.write_text('{"members": 150, "max_member_memory": 800}')
    monkeypatch.setattr(driver.cert, "CODE_ROOT", tmp_path)
    dirty = ["??", driver.cert.MEMBER_SET_FILE]
    monkeypatch.setattr(driver, "_provenance", lambda _: {"dirty_certified_code": dirty})
    monkeypatch.setattr(driver, "make_worker_pool", lambda *a, **k: pytest.fail("simulated"))
    argv = ["e17", str(tmp_path / "o.json"), "--battery", MULTI, "--seed-base", "4420000"]
    monkeypatch.setattr(sys, "argv", [*argv, "--cell-dir", str(tmp_path / "c")])
    with pytest.raises(SystemExit, match="e17_member_set_ridge_multi.json"):
        driver.main()
    assert not (tmp_path / "c").exists()


def test_the_certifier_reads_an_optional_file_absent_at_the_commit(tmp_path) -> None:
    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@t", *args],
            check=True,
            capture_output=True,
            text=True,
        ).stdout

    git("init", "-q")
    (tmp_path / "a.py").write_text("x = 1\n")
    git("add", "a.py")
    git("commit", "-q", "-m", "root")
    head = git("rev-parse", "HEAD").strip()
    read = certify_fitted_books.read_at_commit
    assert read(tmp_path, head, "a.py") == "x = 1\n"
    assert read(tmp_path, head, driver.cert.MEMBER_SET_FILE) is None
    with pytest.raises(subprocess.CalledProcessError):
        read(tmp_path, head, "missing.py")  # a required file never reads as absent
    with pytest.raises(subprocess.CalledProcessError):
        read(tmp_path, "0" * 40, driver.cert.MEMBER_SET_FILE)  # nor at an unknown commit


def test_the_start_line_names_the_member_count_and_longest_memory() -> None:
    from src.intelligence.research import null_battery_combined_features as multi

    cells = multi.scenarios(multi.MemberSet(150, 800))
    assert driver._width_note(cells) == ", members 150, longest memory 800"


def test_a_second_run_on_the_same_cell_dir_refuses(tmp_path, monkeypatch, capsys) -> None:
    cells = tmp_path / "cells"
    cells.mkdir()
    with driver._lock_cell_dir(cells):
        with pytest.raises(SystemExit, match="in use by another battery run"):
            _run(monkeypatch, capsys, tmp_path / "a.json", "--cell-dir", str(cells))
    assert not list(cells.glob("*.json"))
    _run(monkeypatch, capsys, tmp_path / "a.json", "--cell-dir", str(cells))  # lock released
    assert sorted(p.name for p in cells.glob("*.json")) == ["alpha.json", "diag.json"]
    assert not list(cells.glob("*.tmp"))
