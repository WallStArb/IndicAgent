"""tools/todo_claims.py on planted todos: each claim rule of PLANNING-SYSTEM.md and staleness."""

import subprocess
from datetime import UTC, datetime, timedelta

import pytest

from tools import todo_claims as tc

NOW = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)
GOOD = "claimed_by: indicagent-03\nclaimed_at: 2026-11-27T07:12:38+00:00\n"


def _todo(
    claim: str = GOOD, head: str = "status: pending\nclaimable: true\n", body: str = ""
) -> str:
    return f"---\n{head}{claim}---\n\n# Title\n{body}"


def _errors(text: str, todo: str = "pending/700-x.md") -> tuple[str, ...]:
    claim = tc.parse_claim(todo, text, NOW)
    assert claim is not None
    return claim.errors


def test_a_well_formed_claim_has_no_error_and_an_unclaimed_todo_is_not_a_claim():
    assert _errors(_todo()) == ()
    assert tc.parse_claim("pending/700-x.md", _todo(claim=""), NOW) is None


def test_two_claimed_by_lines_left_by_a_race_are_rejected():
    raced = (
        "claimed_by: indicagent-03\nclaimed_by: indicagent-07\nclaimed_at: 2026-11-27T07:00:00Z\n"
    )
    assert any("more than one claimed_by" in error for error in _errors(_todo(raced)))


@pytest.mark.parametrize(
    "worker", ["", "null", "~", "none", "Brandon", "Indicagent-03", "indicagent-", "main", "a b"]
)
def test_claimed_by_must_be_a_session_name(worker):
    claim = f"claimed_by: {worker}\nclaimed_at: 2026-11-27T07:00:00+00:00\n"
    assert any("not a session name" in error for error in _errors(_todo(claim)))


@pytest.mark.parametrize(
    "at", ["", "2026-11-27", "2026-11-27T07:00:00", "2026-11-27T07:00:00-05:00", "soon"]
)
def test_claimed_at_must_be_a_utc_iso_time(at):
    claim = f"claimed_by: indicagent-03\nclaimed_at: {at}\n"
    assert any("not a UTC ISO time" in error for error in _errors(_todo(claim)))


def test_a_future_claimed_at_is_rejected_beyond_the_clock_skew():
    def at(offset: timedelta) -> str:
        return _todo(f"claimed_by: indicagent-03\nclaimed_at: {(NOW + offset).isoformat()}\n")

    assert _errors(at(tc.CLOCK_SKEW)) == ()
    assert "claimed_at is in the future" in _errors(at(tc.CLOCK_SKEW + timedelta(seconds=1)))


@pytest.mark.parametrize(
    "text",
    [
        _todo(claim="  claimed_by: indicagent-03\n  claimed_at: 2026-11-27T07:00:00Z\n"),
        _todo(claim="- claimed_by: indicagent-03\n- claimed_at: 2026-11-27T07:00:00Z\n"),
        _todo(claim="* claimed_by: indicagent-03\n* claimed_at: 2026-11-27T07:00:00Z\n"),
        _todo(claim="\"claimed_by\": indicagent-03\n'claimed_at': 2026-11-27T07:00:00Z\n"),
        _todo(claim=GOOD + "notes:\n  claimed_by: indicagent-07\n"),  # a valid one hides no other
        f"{GOOD}\n# no frontmatter\n",
        f"status: pending\n{GOOD}",  # no block and no heading
    ],
    ids=[
        "indented",
        "dash",
        "star",
        "quoted",
        "nested-second",
        "no-frontmatter",
        "no-block-no-heading",
    ],
)
def test_a_claim_field_outside_the_line1_top_level_frontmatter_is_rejected(text):
    assert any("outside the line-1 frontmatter" in error for error in _errors(text))


@pytest.mark.parametrize(
    ("todo", "head"),
    [("pending/700-x.md", "status: pending\n"), ("completed/700-x.md", "claimable: true\n")],
)
def test_only_a_pending_claimable_todo_is_claimed(todo, head):
    assert any("claimable: true" in error for error in _errors(_todo(head=head), todo))


@pytest.mark.parametrize(
    "text",
    [
        _todo(claim="", body=f"- claimed_by: <name> is how it reads\n\n```yaml\n{GOOD}```\n"),
        f"---\nstatus: pending\n---\n\nSome text\n- claimed_by: <name>\n~~~\n{GOOD}~~~\n",
        f"# Title\n{GOOD}",
    ],
    ids=["under-title", "no-heading", "title-first"],
)
def test_a_claim_line_in_the_body_is_prose_not_a_claim(text):
    """Only the head of a todo can hold a claim (PLANNING-SYSTEM.md); a body may quote one."""
    assert tc.parse_claim("pending/700-x.md", text, NOW) is None


def test_claimed_at_without_claimed_by_is_a_broken_claim():
    errors = _errors(_todo(claim="claimed_at: 2026-11-27T07:00:00Z\n"))
    assert "claimed_by '' is not a session name" in errors


def test_a_claim_is_stale_after_stale_days_from_claimed_at():
    def claim(age: timedelta) -> tc.Claim:
        return tc.Claim("pending/700-x.md", {}, NOW - age, ())

    days = timedelta(days=tc.STALE_DAYS)
    assert not tc.is_stale(claim(days), NOW)
    assert tc.is_stale(claim(days + timedelta(seconds=1)), NOW)


def test_a_claim_is_aging_after_aging_hours_until_it_goes_stale():
    def claim(age: timedelta) -> tc.Claim:
        return tc.Claim("pending/700-x.md", {}, NOW - age, ())

    hours = timedelta(hours=tc.AGING_HOURS)
    days = timedelta(days=tc.STALE_DAYS)
    assert not tc.is_aging(claim(hours), NOW)
    assert tc.is_aging(claim(hours + timedelta(seconds=1)), NOW)
    assert not tc.is_aging(claim(days + timedelta(days=1)), NOW)  # stale, not also aging


def test_main_exits_0_on_a_fresh_claim_and_1_on_a_broken_or_stale_one(tmp_path, capsys):
    def run(claim: str) -> tuple[int, str]:
        (tmp_path / "pending").mkdir(exist_ok=True)
        (tmp_path / "pending" / "700-x.md").write_text(_todo(claim=claim))
        return tc.main(tmp_path), capsys.readouterr().out

    def at(age: timedelta) -> str:
        return f"claimed_by: indicagent-03\nclaimed_at: {(datetime.now(UTC) - age).isoformat()}\n"

    code, out = run(at(timedelta(hours=6)))
    assert code == 0 and "PROBLEM" not in out
    code, out = run(at(timedelta(hours=tc.AGING_HOURS, minutes=1)))
    assert code == 1
    assert "PROBLEM pending/700-x.md: aging, 12.0 h with no landing or renewal" in out
    code, out = run(at(timedelta(days=tc.STALE_DAYS, hours=1)))
    assert code == 1 and "PROBLEM pending/700-x.md: stale, age 73.0 h > 72 h" in out
    code, out = run("claimed_by: null\n")
    assert code == 1 and "PROBLEM pending/700-x.md: claimed_by 'null' is not a session name" in out


def test_a_claim_whose_holder_is_not_a_live_session_is_orphaned_at_once(tmp_path, capsys):
    """Retro 2026-12-02: 7a's claim on 702 sat 37 h after 7a was gone, inside the stale window."""
    (tmp_path / "pending").mkdir()
    claim = f"claimed_by: indicagent-7a\nclaimed_at: {datetime.now(UTC).isoformat()}\n"
    (tmp_path / "pending" / "700-x.md").write_text(_todo(claim=claim))
    assert tc.main(tmp_path, live={"indicagent-7a"}) == 0
    capsys.readouterr()
    assert tc.main(tmp_path, live={"indicagent-03"}) == 1
    assert "PROBLEM pending/700-x.md: orphaned, indicagent-7a is not a live session" in (
        capsys.readouterr().out
    )
    assert tc.main(tmp_path) == 0  # live=None: the orphan check is skipped (offline use)


def test_live_session_names_reads_every_record_and_gives_none_when_it_cannot_answer(
    tmp_path, monkeypatch
):
    import json

    from tools import harness_signals as hs

    monkeypatch.setattr(hs, "SESSIONS_DIR", tmp_path)
    monkeypatch.setattr(hs, "_proc_start", lambda pid: "1" if pid == 1 else None)

    def record(pid: int, name: str, cwd: str) -> None:
        body = {"pid": pid, "name": name, "status": "idle", "procStart": "1", "cwd": cwd}
        (tmp_path / f"{pid}.json").write_text(json.dumps(body))

    assert tc.live_session_names() is None  # no records: skip, never call every claim orphaned
    record(1, "indicagent-aa", "/tmp/elsewhere")  # outside the repo worktrees, still live
    record(2, "indicagent-bb", "/home/x")  # process gone
    assert tc.live_session_names() == {"indicagent-aa"}
    (tmp_path / "3.json").write_text("{not json")
    assert tc.live_session_names() is None  # an unreadable record: skip


def test_a_broken_claim_is_not_also_called_orphaned():
    broken = tc.Claim("pending/700-x.md", {"claimed_by": "null"}, None, ("bad",))
    assert not tc.is_orphaned(broken, set())


IDS = {"O1", "O2"}
LATER = f"{tc.OBJECTIVE_REQUIRED_AFTER + 1}-x.md"


def _objective(line: str) -> str:
    return f"---\nstatus: pending\n{line}---\n\n# Title\n"


def test_objective_ids_are_read_from_the_table_rows_only():
    text = "Use `objective: O9` in prose.\n\n| Id | Outcome |\n|---|---|\n| O1 | a |\n| O2 | b |\n"
    assert tc.objective_ids(text) == ["O1", "O2"]


def test_a_known_objective_passes_and_an_older_todo_may_omit_it():
    assert tc.objective_errors(LATER, _objective("objective: O1\n"), IDS) == ()
    assert tc.objective_errors("600-x.md", _objective(""), IDS) == ()


def test_a_later_todo_without_an_objective_is_rejected():
    assert any("no objective" in e for e in tc.objective_errors(LATER, _objective(""), IDS))
    no_block = "# Title\n\nobjective: O1\n"  # a body line is prose, not the field
    assert any("no objective" in e for e in tc.objective_errors(LATER, no_block, IDS))


@pytest.mark.parametrize("value", ["O3", "o1", "", "O1, O2"])
def test_an_unknown_objective_is_rejected_on_any_todo(value):
    for name in (LATER, "600-x.md"):
        errors = tc.objective_errors(name, _objective(f"objective: {value}\n"), IDS)
        assert any("not an id in OBJECTIVES.md" in e for e in errors)


def test_two_objective_lines_are_rejected():
    errors = tc.objective_errors(LATER, _objective("objective: O1\nobjective: O2\n"), IDS)
    assert any("more than one objective" in e for e in errors)


# Fixed dates make every fixture sha the same on every run. The citation pattern needs a letter and a digit in a
# sha (a bare number is not one), so a random commit whose 9-character prefix is all digits (about 1.5% of runs)
# was never found and failed the two tests that expect a landed citation.
_FIXED_DATE = {
    "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z",
    "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z",
}


def _git(repo, *args: str) -> str:
    import os
    import subprocess

    return subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, **_FIXED_DATE},
    ).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    """main holds `landed` and a reverted `undone`; `branch_only` sits on wip/x only."""
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "commit", "-q", "--allow-empty", "-m", "base")
    _git(tmp_path, "commit", "-q", "--allow-empty", "-m", "landed")
    landed = _git(tmp_path, "rev-parse", "HEAD")
    (tmp_path / "f").write_text("x")
    _git(tmp_path, "add", "f")
    _git(tmp_path, "commit", "-q", "-m", "undone")
    undone = _git(tmp_path, "rev-parse", "HEAD")
    _git(tmp_path, "revert", "--no-edit", undone)
    _git(tmp_path, "checkout", "-q", "-b", "wip/x")
    _git(tmp_path, "commit", "-q", "--allow-empty", "-m", "branch only")
    branch_only = _git(tmp_path, "rev-parse", "HEAD")
    _git(tmp_path, "checkout", "-q", "main")
    todos = tmp_path / ".planning" / "todos"
    (todos / "pending").mkdir(parents=True)
    shas = {"landed": landed[:9], "undone": undone[:9], "branch": branch_only[:9]}
    for (
        name,
        sha,
    ) in (
        shas.items()
    ):  # a prefix the citation pattern cannot see would make a test pass or fail for nothing
        assert tc._SHA.fullmatch(sha), f"fixture {name} sha {sha} has no letter or no digit"
    return tmp_path, todos, shas


def _landed(repo, files: dict[str, str]):
    root, todos, _ = repo
    for name, text in files.items():
        (todos / name).write_text(text)
    landed, unknown = tc.landed_citations(todos, root, "main")
    return sorted((c.where, c.sha) for c in landed), sorted(c.sha for c in unknown)


def test_a_ready_but_landed_sha_is_flagged_in_a_todo_and_a_priorities_row(repo):
    sha = repo[2]["landed"]
    landed, unknown = _landed(
        repo,
        {
            "pending/700-x.md": f"# T\n\nStep 2 is ready on `wip/x` ({sha}); it lands next.\n",
            "PRIORITIES.md": f"| [700](pending/700-x.md) | Built unpushed at {sha}. Not claimable. |\n",
        },
    )
    assert landed == [("PRIORITIES.md:1", sha), ("pending/700-x.md:3", sha)]
    assert unknown == []


def test_a_sha_the_clone_does_not_know_is_reported_not_failed(repo):
    landed, unknown = _landed(repo, {"pending/700-x.md": "Ready on wip/y at 1234abcd5.\n"})
    assert landed == [] and unknown == ["1234abcd5"]


@pytest.mark.parametrize(
    "text",
    [
        "Step 1 landed ({landed}); it was ready on wip/x before.",  # cited as landed
        "Todo 614 rows said READY after landing ({landed}).",  # history of the stale case
        "Built on the local branch wip/x (commit {branch} on origin/main {landed}), not pushed.",
        "Ready on wip/x ({branch}).",  # open work that really is open
        "{undone} reached a branch and was reverted; the wip branch holds it, ready again.",
        "The key 150d22633f3c is ready.",  # a hex key, not a commit: unknown, not landed
    ],
)
def test_landed_cited_as_landed_base_shas_open_work_and_reverted_commits_pass(repo, text):
    landed, _unknown = _landed(repo, {"pending/700-x.md": text.format(**repo[2]) + "\n"})
    assert landed == []


def test_the_open_and_landed_words_are_judged_per_sentence(repo):
    sha = repo[2]["landed"]
    text = f"Item a landed. Item b is ready on wip/x at {sha}.\n"
    landed, _ = _landed(repo, {"pending/700-x.md": text})
    assert landed == [("pending/700-x.md:1", sha)]


def test_main_ref_refuses_a_directory_git_cannot_read(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    with pytest.raises(RuntimeError, match="not a git checkout"):
        tc.main_ref(tmp_path)


def test_a_hard_wrapped_sentence_is_judged_whole_and_reported_on_the_sha_line(repo):
    sha = repo[2]["landed"]
    exempt = f"# T\n\nsaid READY on a branch whose commits ({sha}) were\nalready on main.\n"
    flagged = f"# T\n\nRows 9 and 11 are READY on `wip/614`\n(commit {sha}).\n"
    assert _landed(repo, {"pending/700-x.md": exempt}) == ([], [])
    assert _landed(repo, {"pending/700-x.md": flagged})[0] == [("pending/700-x.md:4", sha)]


def test_a_list_item_or_table_row_is_its_own_block(repo):
    sha = repo[2]["landed"]
    text = f"- Step 1 landed.\n- Step 2 is ready at {sha}.\n"
    assert _landed(repo, {"pending/700-x.md": text})[0] == [("pending/700-x.md:2", sha)]


@pytest.mark.parametrize(
    "text",
    [
        "Re-pin batch on origin/wip/repin-batch-r2 {branch} (rebased on {landed}), ready to land.",
        "Built on wip/x off origin/main ({landed}), not pushed.",
        "wip/705 branched from {landed} is ready.",
        "Follow-up to {landed}, ready on wip/714.",
        "The wip/x branch work is in {landed} now.",  # a wip/ name is not the word wip
        "Step 1 ({landed}) is on main, step 2 is still wip.",
    ],
)
def test_base_and_predecessor_shas_and_wip_branch_names_pass(repo, text):
    assert _landed(repo, {"pending/700-x.md": text.format(**repo[2]) + "\n"})[0] == []


def test_main_ref_is_the_merge_base_so_a_tree_behind_origin_main_is_judged_on_its_base(repo):
    """A clone behind origin/main holds old text that a later main commit fixed: judged against
    its own base it stays green; judged against origin/main it would go red for others' work."""
    root, _todos, _ = repo
    base = _git(root, "rev-parse", "HEAD")
    _git(root, "commit", "-q", "--allow-empty", "-m", "later main")
    _git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(root, "reset", "-q", "--hard", base)
    assert tc.main_ref(root) == base
    _git(root, "update-ref", "-d", "refs/remotes/origin/main")
    assert tc.main_ref(root) == "HEAD"


def test_main_ref_refuses_a_shallow_clone(repo, tmp_path_factory):
    root, _todos, _ = repo
    shallow = tmp_path_factory.mktemp("shallow") / "c"
    _git(root.parent, "clone", "-q", "--depth", "1", f"file://{root}", str(shallow))
    with pytest.raises(RuntimeError, match="shallow clone"):
        tc.main_ref(shallow)


@pytest.fixture
def built_repo(tmp_path):
    """origin/main holds the base; origin/wip/703 carries two `todo 703` commits and one `todos 687
    and 108` commit not on main; a todo 668 sits in completed/ and a todo 700 has nothing."""
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", str(origin))
    work = tmp_path / "work"
    _git(tmp_path, "clone", "-q", str(origin), str(work))
    _git(work, "checkout", "-q", "-b", "main")
    _git(work, "commit", "-q", "--allow-empty", "-m", "base")
    _git(work, "push", "-q", "origin", "main")
    _git(work, "checkout", "-q", "-b", "wip/703")
    for subject in ("todo 703: split the stage", "todos 687 and 108: measure", "todo 7030: other"):
        _git(work, "commit", "-q", "--allow-empty", "-m", subject)
    _git(work, "push", "-q", "origin", "wip/703")
    _git(work, "checkout", "-q", "main")
    _git(work, "fetch", "-q", "origin")
    todos = work / ".planning" / "todos"
    for folder in ("pending", "completed"):
        (todos / folder).mkdir(parents=True)
    (todos / "completed" / "668-x.md").write_text("done\n")
    return work, todos


def test_a_todo_closed_or_built_on_a_wip_branch_is_reported_with_its_source(built_repo):
    work, todos = built_repo
    found = tc.built_elsewhere(todos, work, [668, 703, 687, 108, 700, 70])
    assert sorted((b.number, b.source) for b in found) == [
        (108, "origin/wip/703"),
        (668, "completed/668-x.md"),
        (687, "origin/wip/703"),
        (703, "origin/wip/703"),
    ]
    assert [b.lines[0][1] for b in found if b.number == 703] == ["todo 703: split the stage"]


def test_a_todo_deleted_from_pending_or_deferred_is_reported_closed(built_repo):
    work, todos = built_repo
    (todos / "deferred").mkdir()
    for path in ("pending/801-x.md", "pending/802-y.md", "deferred/803-z.md", "pending/804-w.md"):
        (todos / path).write_text("open\n")
    _git(work, "add", ".planning")
    _git(work, "commit", "-q", "-m", "file")
    _git(work, "rm", "-q", str(todos / "pending/801-x.md"), str(todos / "deferred/803-z.md"))
    (todos / "deferred").mkdir(exist_ok=True)
    _git(work, "mv", str(todos / "pending/802-y.md"), str(todos / "deferred/802-y.md"))
    _git(work, "commit", "-q", "-m", "close 801 and 803, defer 802")
    found = tc.built_elsewhere(todos, work, [801, 802, 803, 804, 999])
    assert [(b.number, b.source) for b in found] == [
        (801, "deleted/801-x.md"),
        (803, "deleted/803-z.md"),
    ]


def test_a_commit_already_on_main_is_not_built_ahead(built_repo):
    work, todos = built_repo
    _git(work, "commit", "-q", "--allow-empty", "-m", "todo 705: landed")
    _git(work, "push", "-q", "origin", "main")
    _git(work, "checkout", "-q", "-B", "wip/705", "main")
    _git(work, "push", "-q", "origin", "wip/705")
    assert tc.built_elsewhere(todos, work, [705]) == []


def test_main_built_exits_1_and_names_the_branch(built_repo, capsys):
    work, todos = built_repo
    assert tc.report_built(todos, [703, 700]) == 1
    out = capsys.readouterr().out
    assert out.startswith("BUILT 703 origin/wip/703: 1 commit(s)\n")
    assert " todo 703: split the stage\n" in out
    assert tc.report_built(todos, [700]) == 0


def test_a_rebased_copy_of_a_landed_commit_is_not_built_ahead(built_repo):
    work, todos = built_repo
    _git(work, "checkout", "-q", "-B", "wip/old", "origin/wip/703~3")
    _git(work, "commit", "-q", "--allow-empty", "-m", "todo 705: landed twice")
    _git(work, "push", "-q", "origin", "wip/old")
    _git(work, "checkout", "-q", "main")
    _git(work, "commit", "-q", "--allow-empty", "-m", "todo 705: landed twice")
    _git(work, "push", "-q", "origin", "main")
    _git(work, "fetch", "-q", "origin")
    assert tc.built_elsewhere(todos, work, [705]) == []


def _wip(work, branch: str, *messages: str) -> None:
    _git(work, "checkout", "-q", "-B", branch, "origin/main")
    for message in messages:
        _git(work, "commit", "-q", "--allow-empty", "-m", message)
    _git(work, "push", "-q", "origin", branch)
    _git(work, "checkout", "-q", "main")
    _git(work, "fetch", "-q", "--prune", "origin")


@pytest.mark.parametrize(
    ("subject", "numbers"),
    [
        ("statistics: the guard (todo 586)", [586]),
        ("wip 586: half built", [586]),
        ("re-pin batch: a (todo 691) and b (todo 684)", [691, 684]),
        ("669/656 landing handoff: 656 is rebuilt", [669, 656]),
        ("todos 472, 550, and 680: constants", [472, 550, 680]),
        ("todos 472, 550 & 680: constants", [472, 550, 680]),
        ("todos 472 and 550: constants", [472, 550]),
        ("todo 703: split", [703]),
    ],
)
def test_every_real_subject_shape_names_its_todos(built_repo, subject, numbers):
    work, todos = built_repo
    _wip(work, "wip/shapes", subject)
    found = tc.built_elsewhere(todos, work, [586, 691, 684, 669, 656, 692, 472, 550, 680, 703, 70])
    assert sorted(b.number for b in found if b.source == "origin/wip/shapes") == sorted(numbers)


def test_a_todo_number_is_compared_whole(built_repo):
    work, todos = built_repo
    _wip(work, "wip/whole", "todo 7031: other")
    found = tc.built_elsewhere(todos, work, [70, 703, 7031])
    assert [b.number for b in found if b.source == "origin/wip/whole"] == [7031]


@pytest.mark.parametrize(
    "message",
    [
        "todo 708 closed: follow-up filed as todo 715; todo 709 measures it",  # 715, 709: mentions
        "refactor the stage\n\nThis is todo 715 item 2.",  # a body mention
        "2026/11/30 notes for todo 708",  # a date, not a list
        "14/88 names checked for todo 708",  # a ratio, not a list
        'Revert "todo 715: x"\n\nThis reverts commit abcdef0.',  # a revert
    ],
)
def test_a_mention_a_date_a_ratio_or_a_revert_is_not_built_work(built_repo, message):
    work, todos = built_repo
    _wip(work, "wip/mention", message)
    found = tc.built_elsewhere(todos, work, [715, 709, 2026, 14, 88])
    assert found == []


def test_a_parenthetical_and_the_opening_of_the_subject_count_and_every_line_is_kept(built_repo):
    work, todos = built_repo
    _wip(work, "wip/two", "todo 708: first", "the check (todo 709) moves")
    found = {b.number: b for b in tc.built_elsewhere(todos, work, [708, 709])}
    assert [s for _sha, s in found[708].lines] == ["todo 708: first"]
    assert [s for _sha, s in found[709].lines] == ["the check (todo 709) moves"]


def test_a_missing_origin_main_raises_instead_of_reporting_nothing_built(tmp_path):
    _git(tmp_path, "init", "-q", "-b", "main")
    todos = tmp_path / ".planning" / "todos"
    (todos / "completed").mkdir(parents=True)
    with pytest.raises(RuntimeError, match="origin/main"):
        tc.built_elsewhere(todos, tmp_path, [703])


def test_an_unreadable_wip_ref_raises_and_the_cli_exits_2(built_repo, monkeypatch, capsys):
    """A peer's fetch --prune can delete a wip ref between the listing and the log."""
    work, todos = built_repo
    real = tc._git

    def failing(repo, *args):
        if args[0] == "log":
            return subprocess.CompletedProcess(args, 128, "", "fatal: bad revision")
        return real(repo, *args)

    monkeypatch.setattr(tc, "_git", failing)
    with pytest.raises(RuntimeError, match="origin/wip/703"):
        tc.built_elsewhere(todos, work, [703])
    assert tc.built_exit_code(todos, [703]) == 2
    assert "ERROR" in capsys.readouterr().out


def test_a_patch_equivalent_copy_of_a_landed_commit_is_not_built_ahead(built_repo):
    """Same patch, different subject (a rebase that reworded it): landed, not built ahead."""
    work, todos = built_repo
    (work / "f.txt").write_text("x")
    _git(work, "add", "f.txt")
    _git(work, "commit", "-q", "-m", "reworded: todo 710 landed")
    patch = _git(work, "rev-parse", "HEAD")
    _git(work, "push", "-q", "origin", "main")
    _git(work, "checkout", "-q", "-B", "wip/copy", "origin/main~1")
    _git(work, "cherry-pick", patch)
    _git(work, "commit", "-q", "--amend", "-m", "todo 710: the old wording")
    _git(work, "push", "-q", "origin", "wip/copy")
    _git(work, "checkout", "-q", "main")
    _git(work, "fetch", "-q", "--prune", "origin")
    assert [
        b for b in tc.built_elsewhere(todos, work, [710]) if b.source == "origin/wip/copy"
    ] == []


@pytest.mark.parametrize("worker", ["Senior-dev session", "CTO lead session"])
def test_a_harness_generated_session_name_is_a_holder(tmp_path, capsys, worker):
    """Live session records name sessions "<role> session", not indicagent-<id>."""
    (tmp_path / "pending").mkdir()
    claim = f"claimed_by: {worker}\nclaimed_at: {datetime.now(UTC).isoformat()}\n"
    (tmp_path / "pending" / "700-x.md").write_text(_todo(claim))
    assert tc.main(tmp_path, live={worker}) == 0


@pytest.mark.parametrize("worker", ["Senior-dev session [166a8e]", "session", "the lead"])
def test_a_listing_ref_or_free_text_is_not_a_session_name(worker):
    claim = _todo(f"claimed_by: {worker}\nclaimed_at: 2026-11-27T07:00:00Z\n")
    errors = tc.parse_claim("pending/700-x.md", claim, NOW).errors
    assert any("is not a session name" in e for e in errors)
