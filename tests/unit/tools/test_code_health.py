"""tools/code_health.py on a planted git repo and planted baselines (todo 686)."""

from __future__ import annotations

import json
import os
import subprocess

import pytest

from tools import code_health as ch

DAY = 86400
T0 = 1_790_000_000  # a fixed epoch inside every window the tests ask for


def _git(repo, *args, epoch=None):
    env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    if epoch is not None:
        stamp = f"@{epoch} +0000"
        env.update(GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp)
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=repo,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def _commit(repo, files, message, epoch):
    for path, text in files.items():
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
        _git(repo, "add", path)
    _git(repo, "commit", "-q", "-m", message, epoch=epoch)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path):
    """A git repo holding planted baselines (untracked, so never in the history)."""
    _git(tmp_path, "init", "-q")
    _plant_baselines(tmp_path)
    return tmp_path


def _report(repo, days=100_000, sweep=40):
    return ch.build_report(repo, repo / "logs", days, top=50, sweep=sweep)


def test_an_escaped_defect_counts_against_the_files_the_original_touched(repo):
    original = _commit(repo, {"src/a.py": "1\n2\n", "src/b.py": "1\n"}, "land a and b", T0)
    _commit(repo, {"src/c.py": "x\n"}, f"repair\n\nfixes {original[:9]}", T0 + 3 * DAY)
    report = _report(repo)
    [defect] = report["escaped_defects"]
    assert defect["original"] == original and defect["days_to_escape"] == 3.0
    assert defect["files"] == ["src/a.py", "src/b.py"]  # not src/c.py, which the fix touched
    by_path = {h["path"]: h for h in report["hotspots"]}
    assert by_path["src/a.py"]["escaped"] == 1 and by_path["src/c.py"]["escaped"] == 0


def test_churn_counts_commits_and_the_score_ranks_them(repo):
    for i in range(3):
        _commit(repo, {"src/hot.py": "x\n" * (10 + i)}, f"hot {i}", T0 + i)
    _commit(repo, {"src/cold.py": "x\n" * 10}, "cold", T0 + 9)
    hot, cold = _report(repo)["hotspots"]
    assert (hot["path"], hot["churn"], cold["path"], cold["churn"]) == (
        "src/hot.py",
        3,
        "src/cold.py",
        1,
    )
    assert hot["lines"] == 12 and hot["score"] > cold["score"]


def test_a_pure_rename_is_not_churn_and_earlier_churn_follows_the_file(repo):
    added = _commit(repo, {"src/old.py": "a\nb\nc\nd\n"}, "add", T0)
    _commit(repo, {"src/old.py": "a\nb\nc\nd\nx\n"}, "edit before the move", T0 + 1)
    _git(repo, "mv", "src/old.py", "src/new.py")
    _git(repo, "commit", "-q", "-m", "rename only", epoch=T0 + 2)
    _commit(repo, {"src/new.py": "a\nb\nc\nd\nx\ny\n"}, f"fixes {added}", T0 + 3)
    by_path = {h["path"]: h for h in _report(repo)["hotspots"]}
    # add, edit and the fix count; the rename changed no line; the defect follows the file too
    assert (by_path["src/new.py"]["churn"], by_path["src/new.py"]["escaped"]) == (3, 1)
    assert "src/old.py" not in by_path


def test_a_sweep_commit_is_left_out_of_churn_and_counted(repo):
    _commit(repo, {f"src/m{i}.py": "x\n" for i in range(5)}, "reformat everything", T0)
    _commit(repo, {"src/m0.py": "y\n"}, "real edit", T0 + 1)
    report = _report(repo, sweep=4)
    assert report["sweeps_excluded"] == 1
    assert [(h["path"], h["churn"]) for h in report["hotspots"]] == [("src/m0.py", 1)]


def test_a_defect_in_a_sweep_is_listed_but_not_spread_over_its_files(repo):
    sweep = _commit(repo, {f"src/m{i}.py": "x\n" for i in range(5)}, "mass move", T0)
    _commit(repo, {"src/z.py": "y\n"}, f"fixes {sweep}", T0 + 1)
    report = _report(repo, sweep=4)
    assert len(report["escaped_defects"]) == 1 and len(report["escaped_defects"][0]["files"]) == 5
    assert all(h["escaped"] == 0 for h in report["hotspots"])


def test_out_of_scope_and_ratchet_files_are_never_hotspots(repo):
    _commit(repo, {"docs/x.md": "d\n", "tools/vulture_whitelist.py": "_.a\n"}, "data", T0)
    _commit(repo, {"tools/real.py": "x\n"}, "tool", T0 + 1)
    assert [h["path"] for h in _report(repo)["hotspots"]] == ["tools/real.py"]


def test_the_window_bounds_churn_but_not_the_original_lookup(repo):
    old = _commit(repo, {"src/a.py": "1\n"}, "old landing", 1_000_000_000)
    _commit(repo, {"src/b.py": "1\n"}, f"fixes {old}", 2_000_000_000)
    report = ch.build_report(repo, repo / "logs", days=100_000, top=50, sweep=40)
    assert [d["original"] for d in report["escaped_defects"]] == [old]
    assert report["escaped_defects"][0]["files"] == ["src/a.py"]


def test_only_a_line_starting_fixes_sha_is_a_marker_and_a_lost_sha_is_listed(repo):
    landed = _commit(repo, {"src/a.py": "1\n"}, "land", T0)
    body = (
        f"STATE: re-pin landed (review fixes {landed[:9]})\n"  # mid-sentence: a review round
        f"fixes {landed[:9]}'s neighbour class\n"  # not this sha's defect
        "fixes defaced\n"  # an all-letter word, not a sha
        "Fixes 1234567: the gate missed it\n"  # a marker whose sha no longer resolves
    )
    _commit(repo, {"src/b.py": "1\n"}, body, T0 + 1)
    [defect] = _report(repo)["escaped_defects"]
    assert (defect["original"], defect["days_to_escape"], defect["files"]) == ("1234567", None, [])


def test_fixes_marker_counts_in_the_subject_and_at_a_body_line_start_not_mid_sentence():
    from tools.harness_signals import fixes_refs

    sha = "abcdef123"
    assert fixes_refs(f"todo 5: reword a term (fixes {sha})") == [sha]  # subject
    assert fixes_refs(f"docs: apply the review; fixes {sha}") == [sha]  # subject, after ";"
    assert fixes_refs(f"repair\n\nfixes {sha}: missed a case") == [sha]  # body line start
    assert fixes_refs(f"land\n\nSTATE: re-pin (review fixes {sha})") == []  # mid-sentence, body
    assert fixes_refs(f"land: review fixes {sha}") == []  # mid-sentence, subject
    assert fixes_refs("plain commit\n\nno marker here") == []  # none


def test_parse_log_reads_brace_renames_to_the_new_path():
    assert ch._renamed_to("src/{a => b}/x.py") == "src/b/x.py"
    assert ch._renamed_to("src/{ => sub}/x.py") == "src/sub/x.py"
    assert ch._renamed_to("old.py => new.py") == "new.py"
    assert ch._renamed_to("plain.py") == "plain.py"


def _plant_baselines(root, *, mypy=3, vulture=2, glossary=None, duplicates=1, temporary=1):
    (root / "tools").mkdir(parents=True, exist_ok=True)
    (root / "tests/unit").mkdir(parents=True, exist_ok=True)
    (root / ".mypy-baseline.txt").write_text(
        "".join(f"src/x.py:{i}: error\n" for i in range(mypy)) + "\n"
    )
    (root / "tools/vulture_whitelist.py").write_text(
        "# header\n\n" + "".join(f"_.attr{i}  # unused\n" for i in range(vulture))
    )
    counts = glossary or {"a.md": {"drain": 2}, "b.md": {"sleeve": 1, "drain": 1}}
    (root / "tools/glossary_baseline.json").write_text(json.dumps({"counts": counts}))
    (root / "tools/duplicate_test_allowlist.txt").write_text(
        "# dir name\n" + "".join(f"tests/unit test_{i}\n" for i in range(duplicates))
    )
    entries = ", ".join(f'"f{i}.py": "TEMPORARY until X"' for i in range(temporary))
    (root / "tests/unit/test_x_boundary.py").write_text(
        f"_ALLOW = {{{entries}, 'g.py': 'PERMANENT'}}\n"
    )


def test_ratchets_measure_each_planted_baseline(tmp_path):
    _plant_baselines(tmp_path, mypy=3, vulture=2, duplicates=1, temporary=2)
    assert ch.ratchets(tmp_path) == {
        "mypy_baseline": 3,
        "vulture_whitelist": 2,
        "glossary_baseline": 4,
        "duplicate_test_allowlist": 1,
        "temporary_allow_list_entries": 2,
    }


def test_the_last_gate_run_gives_wall_time_and_skips(tmp_path):
    assert ch.last_gate_run(tmp_path) is None
    for stamp, ok, seconds in (
        ("20261101T000000Z_a", True, 70.0),
        ("20261102T000000Z_b", False, 9.0),
    ):
        run = tmp_path / "gate" / stamp
        run.mkdir(parents=True)
        log = run / "unit.log"
        log.write_text("SKIPPED [6] t.py:1: x\nSKIPPED [1] u.py:2: y\n")
        unit = {"step": "unit", "ok": ok, "seconds": seconds, "log": str(log)}
        (run / "result.json").write_text(json.dumps({"results": [unit]}))
    # the newest run failed its unit step, so the figures come from the last passing one
    assert ch.last_gate_run(tmp_path) == {
        "gate_run": "20261101T000000Z_a",
        "unit_seconds": 70.0,
        "skipped_tests": 7,
    }


def test_main_appends_one_record_under_logs_harness_only(repo, capsys):
    _commit(repo, {"src/a.py": "1\n"}, "land", T0)
    for _ in range(2):
        assert ch.main(["--repo", str(repo), "--days", "100000", "--jsonl"]) == 0
    written = [p.relative_to(repo).as_posix() for p in repo.rglob("*.jsonl")]
    assert written == ["logs/harness/code_health.jsonl"]
    records = [json.loads(line) for line in (repo / written[0]).read_text().splitlines()]
    assert len(records) == 2 and records[0]["kind"] == "code_health"
    assert "hotspots (score" in capsys.readouterr().out


def test_a_defect_follows_only_renames_newer_than_its_original(repo):
    _commit(repo, {"src/x.py": "1\n2\n3\n"}, "add x", T0)
    _git(repo, "mv", "src/x.py", "src/y.py")
    _git(repo, "commit", "-q", "-m", "move x to y", epoch=T0 + 1)
    reused = _commit(repo, {"src/x.py": "new\nfile\n"}, "a new x", T0 + 2)
    _commit(repo, {"src/z.py": "1\n"}, f"fixes {reused}", T0 + 3)
    by_path = {h["path"]: h for h in _report(repo)["hotspots"]}
    assert by_path["src/x.py"]["escaped"] == 1  # the new x, not y, which the old x became
    assert by_path["src/y.py"]["escaped"] == 0


def test_parse_log_keeps_a_binary_pure_rename_out_of_churn():
    stream = "\x1eabc\x1f1\x1fmove a blob\x1f\n-\t-\tsrc/{a.bin => b.bin}\n3\t1\tsrc/c.py\n"
    [commit] = ch.parse_log(stream)
    assert commit.files == ("src/c.py",)
    assert commit.renames == (("src/a.bin", "src/b.bin"),)


def test_a_non_ascii_path_is_read_unquoted(repo):
    _commit(repo, {"src/café.py": "x\n"}, "add", T0)
    assert [h["path"] for h in _report(repo)["hotspots"]] == ["src/café.py"]


def test_a_worktree_reads_the_primary_checkouts_logs(repo, tmp_path_factory, capsys):
    _git(repo, "add", ".")  # the baselines must exist in the worktree's checkout
    _commit(repo, {"src/a.py": "1\n"}, "land", T0)
    run = repo / "logs/gate/20261101T000000Z_a"
    run.mkdir(parents=True)
    (run / "unit.log").write_text("SKIPPED [2] t.py:1: x\n")
    unit = {"step": "unit", "ok": True, "seconds": 61.0, "log": str(run / "unit.log")}
    (run / "result.json").write_text(json.dumps({"results": [unit]}))
    worktree = tmp_path_factory.mktemp("wt") / "wt"
    _git(repo, "worktree", "add", "-q", "--detach", str(worktree))
    assert ch.main(["--repo", str(worktree), "--days", "100000", "--jsonl"]) == 0
    assert "unit_seconds" in capsys.readouterr().out
    assert (repo / "logs/harness/code_health.jsonl").is_file()  # not the worktree's logs/
    assert not (worktree / "logs").exists()
