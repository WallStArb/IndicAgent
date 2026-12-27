"""The combined-feature book's launch refusals (todo 442, plan 2 T13), read by ic_sweep_launch.sh.

    python -m scripts.ops.book_launch_check battery-head <sha>   (mode e17-battery, R2's check)
    python -m scripts.ops.book_launch_check book-run <book_spec>  (mode book-run, at the bind commit)

Run in the job's worktree (the launcher cds there first): every key and fingerprint is the code
that worktree holds. Prints one refusal a line and exits 1 when there is any, 0 when there is
none, 2 on an error that leaves the launch undecided. Reads git and committed files only, never
the database. No new hashing code: the battery key at a commit goes through
`battery_pass.sources_at`, and the certified fingerprint through `certificate.code_fingerprint`
with the certifier's own `git show` reader.

battery-head: the battery runs only on the head it was pinned to. The head is an ancestor of
HEAD; the code tasks' deliverables, the member-set file, both specs and T18's power record are
committed at it; the book spec at the head is counted (not smoke-only) and carries the share and
planted IC T18's record at the head names (`power_refusals`); HEAD's `battery_code_key` (the measured 72-module closure of the combined
battery and the family module, plus the runner, snapshot and spec segments) equals the key at
the head; the `CERTIFIED_CODE_MULTI` fingerprint at HEAD equals the one at the head. A
closure-editing lane that lands between the head and the launch stops the battery.

book-run: the counted run reads only what the battery certified. HEAD (the bind commit) has the
certificate's `commit` as its one parent, or sits on the one approved fix chain (APPROVED_FIX_HEAD,
then the published commit that added that rule), and
`git diff --no-renames --name-status <that parent> HEAD` names only the certificate, its record copy under research/certificates/records/ and exactly one
ADDED pass record under research/battery_passes/ (an edited, deleted or renamed pass refuses); that
pass record names the certificate's battery run (its `commit`, `battery`, `seed_bases` and `report`
equal the certificate's commit and its record copy's battery, seed base and report: one record
binds both, T15) and is current under `battery_pass.require` for the book's family on its own, with
no waiver; the certificate holds under `certificate.fitted_book_refusal` (its schema and sessions, the
working fingerprint equal to its `code`, every gating cell holding); the runner's `static_gate`
finds a current battery pass for the family; the book is a ridge_multi book whose
`power.signal_share` is neither the generator's smoke-only value nor marked smoke-only (R16), and whose share and
`power.planted_rank_ic` equal the values T18's committed power record names for this book.

`counted_run_refusals` is the one gate a counted ridge_multi run passes: the book-run refusals plus the launcher's
stage label (`GUARDED_STAGE`). run_spec's real mode calls it before the ledger, so a direct call cannot skip it.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from scripts.research.certify_fitted_books import read_at_commit
from scripts.research.generate_combined_feature_spec import (
    BOOK_PATH,
    FAMILY_PATH,
    POWER_RECORD,
    SIGNAL_SHARE_SMOKE,
    SMOKE_ONLY_MARKER,
    PowerRecord,
    power_scope,
)
from src.intelligence.research import battery_pass, certificate, power, provenance
from src.intelligence.research import null_battery_combined_features as nb
from src.intelligence.research.runner import RunRefused, static_gate
from src.intelligence.research.spec import BookSpec, load_spec_from_head, parse_spec_text

KIND = "ridge_multi"
BATTERY_MODULE = certificate.CERTIFIED_BATTERY[KIND]
FAMILY_MODULE = "src.intelligence.research.families.combined_features"
# run_guarded's stage label for the book-run mode (ic_sweep_launch.sh stage_for_mode); its
# environment carries it (Settings.guarded_stage). A counted run without it was not launched.
GUARDED_STAGE = "book_run"
RECORDS_DIR = "research/certificates/records/"
PASSES_DIR = "research/battery_passes/"
# The one approved step between the certificate's commit and the bind commit (todo 442). The fix
# head holds what the counted run needs above the certified code: the total_return segment fix,
# the ridge_multi recipe pointer, member input records and vocabulary row (migration 695), option A
# (ledger 2026-12-25a), the rehearsal (24e), the read's --last-session-attempt and the narrow
# persistent StepM hash (25b). Both commits are named in full, so no other code can use it. The
# chain is certificate commit -> ... -> fix head -> the commit that adds this rule -> bind commit;
# the certificate, key and fingerprint checks below still hold the certified code identical.
APPROVED_CERT_COMMIT = "cd838941f83ea91d021cbe1a360675372616713c"
APPROVED_FIX_HEAD = "716ff1c15d615b9fb89e526b545c5b705f20852a"
FIX_PATHS = (
    "production/migrations/695_research_combiner_ridge_multi.sql",
    "research/specs/combined_features_h5.yaml",
    "scripts/research/generate_combined_feature_spec.py",
    "scripts/research/rehearse_book.py",
    "scripts/research/select_books.py",
    "scripts/research/stepm_closure.py",
    "scripts/research/stepm_null_battery.py",
    "src/intelligence/research/dividends.py",
    "src/intelligence/research/recipe.py",
    "src/intelligence/research/runner.py",
    "src/intelligence/research/spec.py",
    "tests/unit/research/test_battery_pass.py",
    "tests/unit/research/test_book_run_memory.py",
    "tests/unit/research/test_combiner_multi.py",
    "tests/unit/research/test_dividends.py",
    "tests/unit/research/test_ledger_recipes.py",
    "tests/unit/research/test_null_battery_persistent_h5.py",
    "tests/unit/research/test_rehearse_book.py",
    "tests/unit/research/test_runner_feature_members.py",
    "tests/unit/research/test_select_books.py",
    "tests/unit/research/test_select_books_book_series.py",
    "tests/unit/research/test_select_books_guard.py",
    "tests/unit/research/test_spec_hashes_pinned.py",
    "tests/unit/research/test_spec_member_inputs.py",
    "tests/unit/research/test_stepm_closure.py",
)
RULE_PATHS = ("scripts/ops/book_launch_check.py", "tests/unit/test_book_launch_check.py")
# "The code tasks are ancestors of the battery head" checked through what they deliver: a head
# without one of these files predates that task's landing. T19's module is planned, so the
# check refuses until it lands, which is the order the plan sets.
CODE_TASK_FILES = (
    "scripts/research/resolve_combined_member_set.py",  # T1
    "src/intelligence/research/families/combined_features.py",  # T5
    "src/intelligence/research/member_store.py",  # T9
    "src/intelligence/research/synthetic_members.py",  # T11
    "scripts/research/generate_combined_feature_spec.py",  # T12
    "scripts/ops/book_launch_check.py",  # T13
    "scripts/ops/extract_member_masks.py",  # T17
    "scripts/ops/build_s0_grid.py",  # T17 (R12)
    "src/intelligence/research/book_diagnostics.py",  # T19
)
BATTERY_HEAD_FILES = (certificate.MEMBER_SET_FILE, FAMILY_PATH, BOOK_PATH, POWER_RECORD)


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, check=False
    )


def _commit(root: Path, rev: str) -> str | None:
    shown = _git(root, "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}")
    return shown.stdout.strip() if shown.returncode == 0 else None


def _has(root: Path, commit: str, path: str) -> bool:
    return _git(root, "cat-file", "-e", f"{commit}:{path}").returncode == 0


def battery_key() -> str:
    return battery_pass.battery_code_key(BATTERY_MODULE, FAMILY_MODULE)


def battery_head_refusals(root: Path, head: str) -> list[str]:
    """Why the battery may not launch from `root`'s HEAD against the pinned `head` ([] when it may)."""
    commit = _commit(root, head)
    if commit is None:
        return [f"battery head {head} is not a commit"]
    if _git(root, "merge-base", "--is-ancestor", commit, "HEAD").returncode != 0:
        return [f"battery head {head} is not an ancestor of HEAD"]
    out = [
        f"{path} is not committed at the battery head {head}"
        for path in (*CODE_TASK_FILES, *BATTERY_HEAD_FILES)
        if not _has(root, commit, path)
    ]
    if _has(root, commit, BOOK_PATH) and _has(root, commit, POWER_RECORD):
        book = parse_spec_text(read_at_commit(root, commit, BOOK_PATH) or "")
        if not isinstance(book, BookSpec):
            out.append(f"{BOOK_PATH} at the battery head {head} is not a book spec")
        else:
            out += power_refusals(root, commit, BOOK_PATH, book)
    now = battery_key()
    with battery_pass.sources_at(commit, root):
        then = battery_key()
    if now != then:
        out.append(
            f"battery_code_key at HEAD {now[:12]} is not the key at the battery head {then[:12]}: "
            "a closure edit landed after the head"
        )
    at_head = certificate.code_fingerprint(lambda p: read_at_commit(root, commit, p), KIND)
    now_fp = certificate.working_tree_fingerprint(root, KIND)
    moved = sorted(k for k in now_fp.keys() | at_head.keys() if now_fp.get(k) != at_head.get(k))
    if moved:
        out.append(f"CERTIFIED_CODE_MULTI changed since the battery head: {moved}")
    return out


def _pass_refusals(root: Path, cert: dict, path: str, families) -> list[str]:
    """The added pass record names the certificate's battery run and is current on its own."""
    try:
        bound = json.loads(read_at_commit(root, "HEAD", path) or "")
        ran = json.loads(read_at_commit(root, "HEAD", str(cert.get("record", ""))) or "")
    except json.JSONDecodeError as error:
        return [f"the pass record {path} or the certificate's record copy is not JSON: {error}"]
    if not isinstance(bound, dict) or not isinstance(ran, dict):
        return [f"the pass record {path} or the certificate's record copy is not a JSON object"]
    out = []
    if _commit(root, str(bound.get("commit"))) != _commit(root, str(cert.get("commit"))):
        out.append(
            f"the pass record {path} ran at {bound.get('commit')}, not the certificate's commit "
            f"{cert.get('commit')}"
        )
    if bound.get("battery") != BATTERY_MODULE or cert.get("battery") != BATTERY_MODULE:
        out.append(
            f"the pass record {path} is for battery {bound.get('battery')} and the certificate for "
            f"{cert.get('battery')}, not {BATTERY_MODULE}"
        )
    if "seed_base" not in ran or bound.get("seed_bases") != [ran["seed_base"]]:
        out.append(
            f"the pass record {path} binds seed bases {bound.get('seed_bases')}, not the certificate "
            f"record's [{ran.get('seed_base')}] (bind with seed_bases=(<the record's seed_base>,))"
        )
    if bound.get("report") != ran.get("report"):
        out.append(f"the pass record {path}'s report is not the certificate record's report")
    for family in families:  # current under battery_pass's own rule, this record alone, no waiver
        try:
            battery_pass.require(
                family.model,
                battery_module=BATTERY_MODULE,
                family_module=FAMILY_MODULE,
                records=[bound],
                waivers={},
            )
        except battery_pass.BatteryPassRefused as error:
            out.append(f"the pass record {path}: {error}")
    return out


def _parents(root: Path, commit: str) -> list[str]:
    return _git(root, "rev-list", "--parents", "-n", "1", commit).stdout.split()[1:]


def _changed(root: Path, old: str, new: str) -> set[str]:
    shown = _git(root, "diff", "--no-renames", "--name-only", "-z", old, new).stdout
    return set(filter(None, shown.split("\0")))


def _bind_base(root: Path, commit: str) -> str | None:
    """The commit HEAD's records must sit on: the certificate's commit, or the rule commit of the
    one approved fix chain. None when HEAD's parent is neither."""
    parents = _parents(root, "HEAD")
    if parents == [commit]:
        return commit
    fix = _commit(root, APPROVED_FIX_HEAD)
    if len(parents) != 1 or commit != _commit(root, APPROVED_CERT_COMMIT) or fix is None:
        return None
    rule = parents[0]
    if _parents(root, rule) != [fix]:
        return None
    if _git(root, "merge-base", "--is-ancestor", commit, fix).returncode != 0:
        return None
    try:  # the rule commit is code the counted process imports; publishing it covers the fix
        provenance.require_published(root, rule)
    except provenance.ProvenanceRefusal:
        return None
    if not _changed(root, commit, fix) <= set(FIX_PATHS):
        return None
    if not _changed(root, fix, rule) <= set(RULE_PATHS):
        return None
    return rule


def _bind_refusals(root: Path, cert: dict, families) -> list[str]:
    commit = _commit(root, str(cert.get("commit")))
    if commit is None:
        return [f"the certificate's commit {cert.get('commit')} is not a commit"]
    base = _bind_base(root, commit)
    if base is None:
        return [
            f"HEAD's parents {_parents(root, 'HEAD')} are not the certificate's commit {commit} "
            "alone, nor the approved fix chain on it"
        ]
    out = []
    try:
        provenance.require_published(root, commit)
    except provenance.ProvenanceRefusal as error:
        out.append(f"the certificate's {error}")
    record = str(cert.get("record", ""))
    if not record.startswith(RECORDS_DIR):
        out.append(f"the certificate's record {record!r} is not under {RECORDS_DIR}")
    allowed = {certificate.CERTIFICATE_PATHS[KIND], record}
    # Renames off: a moved pass record shows as its delete and its add, and the delete refuses.
    fields = _git(root, "diff", "--no-renames", "--name-status", "-z", base, "HEAD").stdout
    changes = list(zip(*[iter(fields.split("\0")[:-1])] * 2, strict=True))
    extra = [n for _, n in changes if n not in allowed and not n.startswith(PASSES_DIR)]
    if extra:
        out.append(f"the bind commit changes more than the certificate and pass records: {extra}")
    passes = [n for s, n in changes if n.startswith(PASSES_DIR) and s == "A"]
    changed = [f"{s} {n}" for s, n in changes if n.startswith(PASSES_DIR) and s != "A"]
    if changed:
        out.append(f"the bind commit may only add a pass record, not edit or delete one: {changed}")
    if len(passes) != 1:
        out.append(f"the bind commit adds {len(passes)} pass records, not exactly one: {passes}")
    else:
        out.extend(_pass_refusals(root, cert, passes[0], families))
    # The certificate itself (schema, sessions, the working fingerprint against its code, every
    # gating cell holding), through the runner's own rule; the book's ridge settings against the
    # certified ones are run_book's admission (_admit_ridge_multi), so they are passed through here.
    refusal = certificate.fitted_book_refusal(
        KIND,
        None,
        "real",
        cert,
        certificate.working_tree_fingerprint(root, KIND),
        ridge=cert.get("ridge"),
    )
    if refusal is not None:
        out.append(refusal)
    return out


def power_refusals(root: Path, commit: str, spec_path: str, book: BookSpec) -> list[str]:
    """Why the book's power block at `commit` is not the counted one (R16, plan 2 T12/T13): no
    share, the smoke-only share or marker, no committed T18 record, a record that does not parse
    (`PowerRecord.from_json`, the generator's parser) or names another book, or a share or
    planted IC other than the record's, or was simulated on another universe, mask or target."""
    power = book.power
    share = power.signal_share if power is not None else None
    if share is None:
        return [f"book {book.book} carries no power.signal_share (R16)"]
    out = []
    marked = SMOKE_ONLY_MARKER in (read_at_commit(root, commit, spec_path) or "")
    if marked or share == SIGNAL_SHARE_SMOKE:
        out.append(f"book {book.book}: power.signal_share {share} is the smoke-only value (R16)")
    if not _has(root, commit, POWER_RECORD):
        return [*out, f"T18's power record {POWER_RECORD} is not committed"]
    try:
        record = PowerRecord.from_json(json.loads(read_at_commit(root, commit, POWER_RECORD) or ""))
    except ValueError as error:  # json.JSONDecodeError is a ValueError
        return [*out, f"T18's power record {POWER_RECORD} does not parse: {error}"]
    if record.book != book.book:
        return [*out, f"T18's power record names book {record.book!r}, not {book.book}"]
    if record.signal_share != share:
        out.append(
            f"book {book.book}: power.signal_share {share} is not T18's {record.signal_share!r}"
        )
    ic = power.planted_rank_ic if power is not None else None
    if record.planted_rank_ic != ic:
        out.append(
            f"book {book.book}: power.planted_rank_ic {ic} is not T18's {record.planted_rank_ic!r}"
        )
    return out + _scope_refusals(root, commit, book, record)


def _scope_refusals(root: Path, commit: str, book: BookSpec, record: PowerRecord) -> list[str]:
    if record.scope is None:
        return ["T18's power record names no scope (universe, mask, target): rerun the study"]
    families = []
    for path in book.families:
        text = read_at_commit(root, commit, path)
        if text is None:
            return [f"family spec {path} is not committed"]
        families.append(parse_spec_text(text))
    out = []
    if record.power_code_key != power.power_code_key():
        out.append("T18's power record was made by other power code: rerun the study")
    memory = nb.cell_memory_sessions(
        nb.CombinedScenario(
            "launch",
            members=nb.active_member_set().members,
            max_member_memory=nb.active_member_set().max_member_memory,
        )
    )
    if record.memory_sessions != memory:
        out.append(
            f"T18's power record memory_sessions {record.memory_sessions} is not the book's {memory}"
        )
    want = power_scope(book, families)
    return out + [
        f"T18's power record was not simulated on this book's {part}"
        for part, value in want.items()
        if record.scope.get(part) != value
    ]


def book_run_refusals(root: Path, spec_path: str) -> list[str]:
    """Why the counted run of the book at `spec_path` may not launch from `root`'s HEAD."""
    cert = certificate.load_certificate(root, KIND)
    if cert is None:
        return [f"no {KIND} certificate ({certificate.CERTIFICATE_PATHS[KIND]})"]
    loaded = load_spec_from_head(root, spec_path)
    out = _bind_refusals(root, cert, loaded.families)
    book = loaded.model
    if not isinstance(book, BookSpec) or book.combiner.kind != KIND:
        return [*out, f"{spec_path} is not a {KIND} book"]
    if not loaded.families:
        out.append(f"{spec_path} names no family")
    for family in loaded.families:  # the runner's own battery gate: a current pass for the family
        try:
            static_gate(family.model, require_pass=True)
        except RunRefused as error:
            out.append(str(error))
    return [*out, *power_refusals(root, "HEAD", spec_path, book)]


def counted_run_refusals(root: Path, spec_path: str, guarded_stage: str) -> list[str]:
    """The gate a counted ridge_multi run passes, wherever it starts: the launcher's stage label,
    then every book-run refusal. run_spec's real mode calls this before it touches the ledger."""
    out = []
    if guarded_stage != GUARDED_STAGE:
        out.append(
            f"a counted {KIND} run starts only through ic_sweep_launch.sh book-run "
            f"(GUARDED_STAGE={GUARDED_STAGE}; got {guarded_stage!r})"
        )
    return [*out, *book_run_refusals(root, spec_path)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="check", required=True)
    sub.add_parser("battery-head").add_argument("head")
    sub.add_parser("book-run").add_argument("spec")
    args = parser.parse_args(argv)
    root = Path.cwd()
    try:
        if args.check == "battery-head":
            refusals = battery_head_refusals(root, args.head)
        else:
            refusals = book_run_refusals(root, args.spec)
    except Exception as error:  # undecided: the launcher refuses on any nonzero exit
        print(f"book_launch_check {args.check} could not decide: {error!r}")
        return 2
    for reason in refusals:
        print(reason)
    return 1 if refusals else 0


if __name__ == "__main__":
    sys.exit(main())
