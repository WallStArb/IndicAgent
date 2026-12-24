"""tools/worktree_check.py on real throwaway repositories: each reason to keep a worktree."""

import os
import subprocess

import pytest

from tools import worktree_check as wc
from tools.proc import Proc


def _git(cwd, *args):
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(cwd), *args],
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path):
    """A main checkout with a pushed `origin/main` and one detached worktree on it."""
    origin, main, wt = tmp_path / "origin.git", tmp_path / "repo", tmp_path / "repo-wt"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    _git(tmp_path, "clone", "-q", str(origin), str(main))
    _git(main, "commit", "-q", "--allow-empty", "-m", "base")
    _git(main, "push", "-q", "origin", "HEAD:main")
    _git(main, "worktree", "add", "-q", "--detach", str(wt))
    return main, wt


def _reasons(main, path, procs=()):
    by_path = {r.path: r for r in wc.check(main, {p.pid: p for p in procs}, me=1)}
    return by_path[path.resolve()].reasons


def _proc(pid, cmdline):
    return Proc(pid=pid, ppid=0, pgid=pid, start_ticks=0, cmdline=cmdline)


def test_a_clean_landed_idle_worktree_passes(repo):
    main, wt = repo
    assert _reasons(main, wt) == ()


def test_the_main_checkout_is_never_passed(repo):
    main, _ = repo
    assert _reasons(main, main) == ("main checkout",)


def test_uncommitted_work_keeps_it(repo):
    main, wt = repo
    (wt / "new.txt").write_text("x")
    assert _reasons(main, wt) == ("1 uncommitted path(s)",)


def test_an_unlanded_commit_keeps_it_even_when_pushed_to_a_wip_branch(repo):
    main, wt = repo
    (wt / "a").write_text("x")
    _git(wt, "add", "a")
    _git(wt, "commit", "-q", "-m", "lane")
    assert _reasons(main, wt) == ("1 commit(s) not on origin/main, NOT pushed",)
    _git(wt, "push", "-q", "origin", "HEAD:refs/heads/wip/lane")
    assert _reasons(main, wt) == ("1 commit(s) not on origin/main, pushed to origin/wip/lane",)


def test_a_locked_worktree_is_kept(repo):
    main, wt = repo
    _git(main, "worktree", "lock", str(wt))
    assert _reasons(main, wt) == ("locked",)


def test_a_process_under_the_path_keeps_it_and_a_sibling_prefix_does_not(repo):
    main, wt = repo
    assert _reasons(main, wt, [_proc(50, f"python {wt}-other/job.py")]) == ()
    assert _reasons(main, wt, [_proc(50, f"python {wt}/job.py")]) == ("process 50",)
    assert _reasons(main, wt, [_proc(51, f"replay --worktree {wt}")]) == ("process 51",)


def test_a_failed_git_check_keeps_the_worktree(repo):
    main, wt = repo
    _git(main, "update-ref", "-d", "refs/remotes/origin/main")
    (reason,) = _reasons(main, wt)
    assert reason.startswith("check failed: ")


def test_an_ignored_file_keeps_it_but_tool_caches_and_links_do_not(repo, tmp_path):
    main, wt = repo
    (main / ".git/info/exclude").write_text("logs/\n__pycache__/\n.env\n")
    (wt / "__pycache__").mkdir()
    (wt / "__pycache__/a.pyc").write_text("x")
    (wt / ".env").symlink_to(tmp_path / "elsewhere")
    assert _reasons(main, wt) == ()
    (wt / "logs").mkdir()
    (wt / "logs/run.json").write_text("{}")
    assert _reasons(main, wt) == ("ignored file(s): logs/",)


def test_an_unlanded_merge_commit_keeps_it(repo):
    main, wt = repo
    _git(wt, "checkout", "-q", "-b", "side")
    _git(wt, "commit", "-q", "--allow-empty", "-m", "side")
    _git(wt, "push", "-q", "origin", "HEAD:refs/heads/main")
    _git(wt, "checkout", "-q", "--detach", "HEAD~1")
    _git(wt, "merge", "-q", "--no-ff", "--no-commit", "side")
    (wt / "only-in-the-merge").write_text("x")
    _git(wt, "add", "only-in-the-merge")
    _git(wt, "commit", "-q", "-m", "merge")
    assert _reasons(main, wt) == ("1 merge commit(s) not on origin/main",)


@pytest.mark.parametrize("how", ["cwd", "open file", "relative argument", "symlink"])
def test_a_live_process_is_found_without_the_absolute_path_in_its_argv(repo, tmp_path, how):
    main, wt = repo
    (main / ".git/info/exclude").write_text("f\n")
    (wt / "f").write_text("")
    (tmp_path / "link").symlink_to(wt)
    args, cwd, stdout = ["sleep", "30"], "/", subprocess.DEVNULL
    if how == "cwd":
        cwd = wt
    elif how == "open file":
        stdout = (wt / "f").open("w")
    else:
        target = "repo-wt/f" if how == "relative argument" else str(tmp_path / "link/f")
        args, cwd = ["tail", "-f", target], tmp_path
    child = subprocess.Popen(args, cwd=cwd, stdout=stdout, stderr=subprocess.DEVNULL)
    try:
        assert f"process {child.pid}" in _reasons(main, wt, [_proc(child.pid, " ".join(args))])
    finally:
        child.kill()
        child.wait()


def test_the_shell_that_runs_the_check_from_inside_the_worktree_counts(repo):
    main, wt = repo
    child = subprocess.Popen(["sleep", "30"], cwd=wt)
    try:
        # me's parent stands in the worktree: its command line is excluded, its cwd is not.
        me = Proc(pid=1, ppid=child.pid, pgid=1, start_ticks=0, cmdline="worktree_check")
        assert f"process {child.pid}" in _reasons(main, wt, [me, _proc(child.pid, "sh")])
    finally:
        child.kill()
        child.wait()


def test_a_paused_rebase_keeps_it(repo):
    main, wt = repo
    _git(wt, "commit", "-q", "--allow-empty", "-m", "lane")
    # An exec that fails stops the rebase with HEAD on the base and the lane's commit still to apply.
    todo = "sed -i '1i exec false'"
    subprocess.run(
        ["git", "-C", str(wt), "rebase", "-q", "-i", "--keep-empty", "origin/main"],
        env={**os.environ, "GIT_SEQUENCE_EDITOR": todo},
        capture_output=True,
    )
    assert _reasons(main, wt) == ("unfinished rebase-merge",)


def test_untracked_files_are_seen_when_the_config_hides_them(repo):
    main, wt = repo
    _git(main, "config", "status.showUntrackedFiles", "no")
    (wt / "new.txt").write_text("x")
    assert _reasons(main, wt) == ("1 uncommitted path(s)",)
