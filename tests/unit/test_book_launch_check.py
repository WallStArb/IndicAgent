"""The combined-feature book's launch refusals (scripts/ops/book_launch_check.py, todo 442 plan 2 T13).

battery-head (R2): the battery runs only on its pinned head, with the measured battery_code_key closure and the
CERTIFIED_CODE_MULTI fingerprint unchanged since it. book-run: the counted run starts only from the bind commit
whose one parent is the certificate's commit, with the certified code, a current battery pass and T18's
signal_share, never the generator's smoke-only declaration (R16). Each refusal is tested on its own in a
scratch git repository; the keys and fingerprints are stubbed there, and one test computes the real ones on this
checkout through battery_pass.sources_at.
"""

from __future__ import annotations

import contextlib
import json
import subprocess
from pathlib import Path

import pytest

from scripts.ops import book_launch_check as bc
from scripts.research.generate_combined_feature_spec import (
    BOOK,
    SIGNAL_SHARE_SMOKE,
    SMOKE_ONLY_MARKER,
)
from src.intelligence.research import battery_pass, certificate
from src.intelligence.research.runner import RunRefused
from src.intelligence.research.spec import BookSpec, CombinerSpec, PowerSpec
from tests.unit.test_guarded_run_launch_paths import _git

ROOT = Path(__file__).resolve().parents[2]
CERT = certificate.CERTIFICATE_PATHS["ridge_multi"]
RECORD = "research/certificates/records/e17_cfr_s4000.json"
SPEC = "research/specs/book.yaml"
CODE = {"src/x.py:*": "abc"}
_HOLDS = {level: {"holds": True} for level in certificate.GATED_LEVELS}


def _write(root: Path, files: dict[str, str]) -> None:
    for path, text in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text)


def _commit(root: Path, files: dict[str, str], message: str = "c") -> str:
    _write(root, files)
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", message)
    return _git(root, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q", "-b", "main")
    return tmp_path


RECORD_T18 = {"book": "cfr_book", "signal_share": 0.3, "planted_rank_ic": 0.01}


@pytest.fixture(autouse=True)
def _scope_is_tested_on_real_specs(monkeypatch):
    """The books here are stand-ins with no families; the universe, mask and target check runs on
    generated specs in research/test_generate_combined_feature_spec.py."""
    monkeypatch.setattr(bc, "_scope_refusals", lambda *a: [])


def _head_files(**power_record) -> dict[str, str]:
    """Every file a battery head holds; the book spec's power lines and T18's record for `BOOK`
    agree unless `power_record` overrides a record field."""
    files = {path: "x" for path in (*bc.CODE_TASK_FILES, *bc.BATTERY_HEAD_FILES)}
    files[bc.BOOK_PATH] = "power:\n  planted_rank_ic: 0.01\n  signal_share: 0.3\n"
    files[bc.POWER_RECORD] = json.dumps({**RECORD_T18, "book": BOOK, **power_record})
    return files


@pytest.fixture
def stub_keys(monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    """The battery key is `now` outside sources_at and `then` inside; the fingerprints are `fp_now` and
    `fp_then`."""
    state: dict[str, object] = {"inside": False, "now": "k" * 64, "then": "k" * 64}
    state.update(fp_now=dict(CODE), fp_then=dict(CODE))

    @contextlib.contextmanager
    def sources_at(commit: str, root: Path):
        state["inside"] = True
        try:
            yield
        finally:
            state["inside"] = False

    monkeypatch.setattr(battery_pass, "sources_at", sources_at)
    monkeypatch.setattr(bc, "battery_key", lambda: state["then" if state["inside"] else "now"])
    monkeypatch.setattr(certificate, "code_fingerprint", lambda read, kind: state["fp_then"])
    monkeypatch.setattr(certificate, "working_tree_fingerprint", lambda root, kind: state["fp_now"])
    state["book"] = _book(name=BOOK)
    monkeypatch.setattr(bc, "parse_spec_text", lambda text: state["book"])
    return state


# --- battery-head ---------------------------------------------------------------------------------


def test_a_head_with_every_file_and_unchanged_keys_passes(repo: Path, stub_keys) -> None:
    head = _commit(repo, _head_files())
    _commit(repo, {"docs/later.md": "a docs commit after the head"})
    assert bc.battery_head_refusals(repo, head) == []


def test_an_unknown_head_refuses(repo: Path, stub_keys) -> None:
    _commit(repo, _head_files())
    assert bc.battery_head_refusals(repo, "deadbeef") == ["battery head deadbeef is not a commit"]


def test_a_head_that_is_not_an_ancestor_of_head_refuses(repo: Path, stub_keys) -> None:
    base = _commit(repo, _head_files())
    _git(repo, "checkout", "-q", "-b", "side")
    side = _commit(repo, {"side.txt": "s"})
    _git(repo, "checkout", "-q", "main")
    _commit(repo, {"main.txt": "m"})
    assert bc.battery_head_refusals(repo, side) == [
        f"battery head {side} is not an ancestor of HEAD"
    ]
    assert bc.battery_head_refusals(repo, base) == []


@pytest.mark.parametrize("missing", [*bc.CODE_TASK_FILES, *bc.BATTERY_HEAD_FILES])
def test_each_file_missing_at_the_head_refuses(repo: Path, stub_keys, missing: str) -> None:
    files = _head_files()
    del files[missing]
    head = _commit(repo, files)
    _commit(repo, {missing: "landed after the head"})
    assert bc.battery_head_refusals(repo, head) == [
        f"{missing} is not committed at the battery head {head}"
    ]


def test_a_battery_key_moved_since_the_head_refuses(repo: Path, stub_keys) -> None:
    head = _commit(repo, _head_files())
    stub_keys["then"] = "0" * 64
    (reason,) = bc.battery_head_refusals(repo, head)
    assert "battery_code_key at HEAD kkkkkkkkkkkk is not the key at the battery head" in reason


def test_a_certified_entry_gone_since_the_head_refuses(repo: Path, stub_keys) -> None:
    head = _commit(repo, _head_files())
    stub_keys["fp_then"] = {**CODE, "src/y.py:*": "only at the head"}
    assert bc.battery_head_refusals(repo, head) == [
        "CERTIFIED_CODE_MULTI changed since the battery head: ['src/y.py:*']"
    ]


def test_a_certified_fingerprint_moved_since_the_head_refuses(repo: Path, stub_keys) -> None:
    head = _commit(repo, _head_files())
    stub_keys["fp_now"] = {"src/x.py:*": "edited"}
    assert bc.battery_head_refusals(repo, head) == [
        "CERTIFIED_CODE_MULTI changed since the battery head: ['src/x.py:*']"
    ]


def test_a_smoke_only_book_spec_at_the_head_refuses(repo: Path, stub_keys) -> None:
    """B1: the battery head freezes the book spec, so a smoke-only one stops the battery."""
    files = _head_files()
    files[bc.BOOK_PATH] = f"power:\n  signal_share: 0.3  # {SMOKE_ONLY_MARKER}\n"
    head = _commit(repo, files)
    assert bc.battery_head_refusals(repo, head) == [
        f"book {BOOK}: power.signal_share 0.3 is the smoke-only value (R16)"
    ]


def test_the_smoke_share_at_the_head_refuses(repo: Path, stub_keys) -> None:
    head = _commit(repo, _head_files())
    stub_keys["book"] = _book(SIGNAL_SHARE_SMOKE, name=BOOK)
    assert bc.battery_head_refusals(repo, head) == [
        f"book {BOOK}: power.signal_share {SIGNAL_SHARE_SMOKE} is the smoke-only value (R16)",
        f"book {BOOK}: power.signal_share {SIGNAL_SHARE_SMOKE} is not T18's 0.3",
    ]


@pytest.mark.parametrize(
    ("override", "reason"),
    [
        ({"signal_share": 0.25}, f"book {BOOK}: power.signal_share 0.3 is not T18's 0.25"),
        ({"planted_rank_ic": 0.02}, f"book {BOOK}: power.planted_rank_ic 0.01 is not T18's 0.02"),
        ({"book": "other"}, f"T18's power record names book 'other', not {BOOK}"),
    ],
)
def test_a_head_whose_book_differs_from_t18s_record_refuses(
    repo: Path, stub_keys, override: dict, reason: str
) -> None:
    head = _commit(repo, _head_files(**override))
    assert bc.battery_head_refusals(repo, head) == [reason]


def test_the_head_is_judged_on_its_own_files_not_heads(repo: Path, stub_keys) -> None:
    """The record and spec are read at the pinned head: a fix landed after it does not pass it."""
    head = _commit(repo, _head_files(planted_rank_ic=0.02))
    _commit(repo, _head_files())
    assert bc.battery_head_refusals(repo, head) == [
        f"book {BOOK}: power.planted_rank_ic 0.01 is not T18's 0.02"
    ]


def test_a_head_book_spec_that_is_not_a_book_refuses(repo: Path, stub_keys) -> None:
    head = _commit(repo, _head_files())
    stub_keys["book"] = object()
    assert bc.battery_head_refusals(repo, head) == [
        f"{bc.BOOK_PATH} at the battery head {head} is not a book spec"
    ]


def test_the_real_keys_at_head_equal_themselves_through_sources_at() -> None:
    """The measured closure and the certified fingerprint, computed for real on this checkout: HEAD against
    itself moves neither, so only the files a battery head must hold (absent before the batch) refuse.
    """
    dirty = subprocess.run(
        ["git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=no", "--", "src"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    if dirty:
        pytest.skip("uncommitted edits under src/: the working keys are not HEAD's")
    reasons = bc.battery_head_refusals(ROOT, "HEAD")
    assert all(r.endswith("is not committed at the battery head HEAD") for r in reasons), reasons


# --- book-run -------------------------------------------------------------------------------------


def _book(
    share: float | None = 0.3,
    kind: str = "ridge_multi",
    name: str = "cfr_book",
    ic: float = 0.01,
) -> BookSpec:
    return BookSpec.model_construct(
        book=name,
        combiner=CombinerSpec.model_construct(kind=kind),
        power=PowerSpec.model_construct(signal_share=share, planted_rank_ic=ic),
    )


class _Loaded:
    def __init__(self, model) -> None:
        self.model = model
        self.families = (type("F", (), {"model": "family-spec"})(),)


def _bound(
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    book: BookSpec | None = None,
    spec_text: str = "power:\n  signal_share: 0.3\n",
    power: dict | list | None = None,
    extra: dict[str, str] | None = None,
    cert_commit: str | None = None,
    record: str = RECORD,
    at_head: dict[str, str] | None = None,
    passes: dict[str, dict] | None = None,
    pass_fields: dict | None = None,
) -> None:
    """A battery head on origin/main (plus `at_head`), then the bind commit: the certificate, its
    record copy and one added pass record naming the certificate's battery run (plus `extra`;
    `passes` replaces the added pass records, `pass_fields` overrides fields of the one)."""
    power = dict(RECORD_T18) if power is None else power
    files = {SPEC: spec_text, "src/x.py": "code", **(at_head or {})}
    if power:
        files[bc.POWER_RECORD] = json.dumps(power)
    head = _commit(repo, files)
    _git(repo, "update-ref", "refs/remotes/origin/main", head)
    cert = {
        "schema": certificate.SCHEMA,
        "sessions": certificate.REAL_SESSIONS,
        "commit": cert_commit or head,
        "record": record,
        "battery": bc.BATTERY_MODULE,
        "code": CODE,
        "ridge": {"window_sessions": 252},
        "cells": {c: _HOLDS for c in certificate.required_cells("ridge_multi", None)},
    }
    if passes is None:
        passes = {PASS: {**_pass_record(cert["commit"]), **(pass_fields or {})}}
    _commit(
        repo,
        {
            CERT: json.dumps(cert),
            record: json.dumps(_RAN),
            **{path: json.dumps(body) for path, body in passes.items()},
            **(extra or {}),
        },
    )
    monkeypatch.setattr(certificate, "working_tree_fingerprint", lambda root, kind: dict(CODE))
    monkeypatch.setattr(bc, "load_spec_from_head", lambda root, rel: _Loaded(book or _book()))
    monkeypatch.setattr(bc, "static_gate", lambda spec, require_pass: "gate")
    monkeypatch.setattr(battery_pass, "require", _require_current)


# The battery run the certificate's record copy holds, and the pass record T14 binds from it.
_RAN = {"battery": bc.BATTERY_MODULE, "seed_base": 6_000_000, "report": [{"cell": "c", "sims": 9}]}
PASS = "research/battery_passes/cfr.json"


def _pass_record(commit: str) -> dict:
    return {
        "battery": bc.BATTERY_MODULE,
        "commit": commit,
        "seed_bases": [_RAN["seed_base"]],
        "report": _RAN["report"],
        "binding": {"family": "combined_features"},
    }


def _require_current(spec, *, battery_module, family_module, records, waivers) -> str:
    """battery_pass.require as the bind check calls it: the added record alone, no waiver."""
    assert (battery_module, family_module) == (bc.BATTERY_MODULE, bc.FAMILY_MODULE)
    assert waivers == {} and len(records) == 1
    if records[0].get("binding", {}).get("family") != "combined_features":
        raise battery_pass.BatteryPassRefused("family combined_features: no recorded E17 pass")
    return "record"


def test_a_bind_commit_with_the_certified_code_and_t18s_share_passes(
    repo: Path, monkeypatch
) -> None:
    _bound(repo, monkeypatch)
    assert bc.book_run_refusals(repo, SPEC) == []


def test_no_certificate_refuses(repo: Path) -> None:
    _commit(repo, {"a": "b"})
    assert bc.book_run_refusals(repo, SPEC) == [f"no ridge_multi certificate ({CERT})"]


def test_a_bind_commit_whose_parent_is_not_the_certificates_commit_refuses(
    repo: Path, monkeypatch
) -> None:
    first = _commit(repo, {"early": "e"})
    _bound(repo, monkeypatch, cert_commit=first)
    (reason,) = bc.book_run_refusals(repo, SPEC)
    assert reason.endswith(
        f"are not the certificate's commit {first} alone, nor the approved fix chain on it"
    )


def _chain(
    repo: Path, monkeypatch, fix_files, rule_files, *, publish: str = "rule", shape: str = ""
) -> None:
    """_bound's bind commit moved onto certificate commit -> fix -> rule."""
    _bound(repo, monkeypatch)
    cert_commit = _git(repo, "rev-parse", "HEAD~1").strip()
    records = _git(repo, "diff", "--name-only", "HEAD~1", "HEAD").split()
    bodies = {path: (repo / path).read_text() for path in records}
    _git(repo, "reset", "-q", "--hard", cert_commit)
    fix = _commit(repo, fix_files)
    if shape == "unrelated fix":  # same content, not descended from the certificate commit
        fix = _git(repo, "commit-tree", f"{fix}^{{tree}}", "-m", "orphan").strip()
        _git(repo, "reset", "-q", "--hard", fix)
    if shape == "extra commit":
        _commit(repo, {bc.RULE_PATHS[1]: "extra"})
    if shape == "merge as rule":
        _git(repo, "checkout", "-q", "-b", "side")
        _commit(repo, {bc.RULE_PATHS[1]: "side"})
        _git(repo, "checkout", "-q", "-")
        _git(repo, "merge", "-q", "--no-ff", "--no-commit", "side")
    rule = _commit(repo, rule_files)
    published = {"rule": rule, "fix": fix, "": cert_commit}[publish]
    if shape == "unrelated fix":  # both published, so only the ancestry check can refuse
        tree = _git(repo, "rev-parse", f"{rule}^{{tree}}").strip()
        published = _git(
            repo, "commit-tree", tree, "-p", rule, "-p", cert_commit, "-m", "m"
        ).strip()
    _git(repo, "update-ref", "refs/remotes/origin/main", published)
    bind = _commit(repo, bodies)
    if shape == "merge as bind":
        tree = _git(repo, "rev-parse", f"{bind}^{{tree}}").strip()
        merged = _git(repo, "commit-tree", tree, "-p", rule, "-p", cert_commit, "-m", "m").strip()
        _git(repo, "reset", "-q", "--hard", merged)
    if shape == "other certificate":
        cert_commit = fix
    monkeypatch.setattr(bc, "APPROVED_CERT_COMMIT", cert_commit)
    monkeypatch.setattr(bc, "APPROVED_FIX_HEAD", fix)


FIX = {bc.FIX_PATHS[0]: "fixed"}
RULE = {bc.RULE_PATHS[0]: "rule"}


@pytest.mark.parametrize(
    ("fix_files", "rule_files", "publish", "passes"),
    [
        (FIX, RULE, "rule", True),
        (FIX, RULE, "fix", False),
        (FIX, RULE, "", False),
        ({"src/x.py": "other code"}, RULE, "rule", False),
        (FIX, {"src/x.py": "other code"}, "rule", False),
    ],
)
def test_only_the_approved_fix_chain_may_sit_between_certificate_and_bind(
    repo: Path, monkeypatch, fix_files, rule_files, publish, passes
) -> None:
    _chain(repo, monkeypatch, fix_files, rule_files, publish=publish)
    reasons = bc.book_run_refusals(repo, SPEC)
    assert (reasons == []) is passes, reasons


@pytest.mark.parametrize(
    "shape",
    ["unrelated fix", "extra commit", "merge as rule", "merge as bind", "other certificate"],
)
def test_the_chain_refuses_any_other_shape(repo: Path, monkeypatch, shape: str) -> None:
    _chain(repo, monkeypatch, FIX, RULE, shape=shape)
    assert bc.book_run_refusals(repo, SPEC) != []


def test_the_approved_chain_still_refuses_moved_certified_code(repo: Path, monkeypatch) -> None:
    _chain(repo, monkeypatch, FIX, RULE)
    moved = {key: "moved" for key in CODE}
    monkeypatch.setattr(certificate, "working_tree_fingerprint", lambda root, kind: moved)
    assert bc.book_run_refusals(repo, SPEC) != []


def test_the_approved_chain_still_refuses_a_stale_pass(repo: Path, monkeypatch) -> None:
    _chain(repo, monkeypatch, FIX, RULE)

    def stale(spec, **_):
        raise battery_pass.BatteryPassRefused("the code key moved")

    monkeypatch.setattr(battery_pass, "require", stale)
    (reason,) = bc.book_run_refusals(repo, SPEC)
    assert "the code key moved" in reason


def test_a_certificate_commit_off_origin_main_refuses(repo: Path, monkeypatch) -> None:
    _bound(repo, monkeypatch)
    _git(repo, "update-ref", "-d", "refs/remotes/origin/main")
    (reason,) = bc.book_run_refusals(repo, SPEC)
    assert reason.endswith("is not an ancestor of origin/main; push it first")


def test_a_bind_commit_that_changes_anything_else_refuses(repo: Path, monkeypatch) -> None:
    _bound(repo, monkeypatch, extra={"src/x.py": "edited at the bind"})
    assert bc.book_run_refusals(repo, SPEC) == [
        "the bind commit changes more than the certificate and pass records: ['src/x.py']"
    ]


def test_a_bind_commit_that_edits_a_pass_record_refuses(repo: Path, monkeypatch) -> None:
    other = "research/battery_passes/other.json"
    _bound(repo, monkeypatch, at_head={other: "{}"}, extra={other: '{"edited": 1}'})
    assert bc.book_run_refusals(repo, SPEC) == [
        f"the bind commit may only add a pass record, not edit or delete one: ['M {other}']"
    ]


def test_a_bind_commit_that_deletes_a_pass_record_refuses(repo: Path, monkeypatch) -> None:
    other = "research/battery_passes/other.json"
    _bound(repo, monkeypatch, at_head={other: "{}"})
    _git(repo, "rm", "-q", other)
    _git(repo, "commit", "-q", "--amend", "--no-edit")
    assert bc.book_run_refusals(repo, SPEC) == [
        f"the bind commit may only add a pass record, not edit or delete one: ['D {other}']"
    ]


def test_a_bind_commit_that_renames_a_pass_record_refuses(repo: Path, monkeypatch) -> None:
    """With rename detection off the move shows as its delete, which refuses, and its add, which
    makes a second added pass record."""
    old = "research/battery_passes/old.json"
    body = json.dumps({"binding": {"family": "family10"}, "padding": "x" * 200})
    _bound(repo, monkeypatch, at_head={old: body})
    _git(repo, "mv", old, "research/battery_passes/moved.json")
    _git(repo, "commit", "-q", "--amend", "--no-edit")
    assert bc.book_run_refusals(repo, SPEC) == [
        f"the bind commit may only add a pass record, not edit or delete one: ['D {old}']",
        "the bind commit adds 2 pass records, not exactly one: "
        "['research/battery_passes/cfr.json', 'research/battery_passes/moved.json']",
    ]


def test_a_bind_commit_with_an_extra_pass_record_refuses(repo: Path, monkeypatch) -> None:
    extra = "research/battery_passes/zz.json"
    _bound(repo, monkeypatch, extra={extra: "{}"})
    assert bc.book_run_refusals(repo, SPEC) == [
        f"the bind commit adds 2 pass records, not exactly one: ['{PASS}', '{extra}']"
    ]


def test_a_bind_commit_with_no_pass_record_refuses(repo: Path, monkeypatch) -> None:
    _bound(repo, monkeypatch, passes={})
    assert bc.book_run_refusals(repo, SPEC) == [
        "the bind commit adds 0 pass records, not exactly one: []"
    ]


def test_a_pass_record_from_another_commit_refuses(repo: Path, monkeypatch) -> None:
    first = _commit(repo, {"early": "e"})
    _bound(repo, monkeypatch, pass_fields={"commit": first})
    (reason,) = bc.book_run_refusals(repo, SPEC)
    assert reason.startswith(f"the pass record {PASS} ran at {first}, not the certificate's commit")


def test_a_pass_record_at_the_certificates_commit_abbreviated_passes(
    repo: Path, monkeypatch
) -> None:
    """The commits compare resolved: a short sha naming the same commit is the same run."""
    _bound(repo, monkeypatch)
    cert = json.loads((repo / CERT).read_text())
    body = {**_pass_record(cert["commit"][:9])}
    (repo / PASS).write_text(json.dumps(body))
    _git(repo, "commit", "-qa", "--amend", "--no-edit")
    assert bc.book_run_refusals(repo, SPEC) == []


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"seed_bases": [7_000_000]}, "binds seed bases [7000000], not the certificate record's"),
        ({"seed_bases": []}, "binds seed bases [], not the certificate record's [6000000]"),
        (
            {"report": [{"cell": "c", "sims": 8}]},
            "'s report is not the certificate record's report",
        ),
        ({"battery": "src.intelligence.research.null_battery"}, "is for battery"),
        ({"binding": {"family": "family10"}}, "family combined_features: no recorded E17 pass"),
    ],
)
def test_a_pass_record_off_the_certificates_battery_run_refuses(
    repo: Path, monkeypatch, fields: dict, message: str
) -> None:
    _bound(repo, monkeypatch, pass_fields=fields)
    (reason,) = bc.book_run_refusals(repo, SPEC)
    assert reason.startswith(f"the pass record {PASS}") and message in reason


def test_a_pass_record_that_is_not_json_refuses(repo: Path, monkeypatch) -> None:
    _bound(repo, monkeypatch, passes={PASS: {}})
    (repo / PASS).write_text("not json")
    _git(repo, "commit", "-qa", "--amend", "--no-edit")
    (reason,) = bc.book_run_refusals(repo, SPEC)
    assert reason.startswith(f"the pass record {PASS} or the certificate's record copy is not JSON")


def test_the_bind_check_judges_the_added_record_alone_with_no_waiver(
    repo: Path, monkeypatch
) -> None:
    """battery_pass.require's own rule decides currency: a stale added record refuses even when
    another record in the directory would satisfy static_gate."""
    _bound(repo, monkeypatch)

    def stale(spec, **kwargs):
        raise battery_pass.BatteryPassRefused("family combined_features: no pass is current")

    monkeypatch.setattr(battery_pass, "require", stale)
    assert bc.book_run_refusals(repo, SPEC) == [
        f"the pass record {PASS}: family combined_features: no pass is current"
    ]


def test_a_record_copy_outside_the_records_directory_refuses(repo: Path, monkeypatch) -> None:
    _bound(repo, monkeypatch, record="research/elsewhere.json")
    reasons = bc.book_run_refusals(repo, SPEC)
    assert "the certificate's record 'research/elsewhere.json' is not under" in reasons[0]


def test_a_working_fingerprint_off_the_certificate_refuses(repo: Path, monkeypatch) -> None:
    _bound(repo, monkeypatch)
    monkeypatch.setattr(certificate, "working_tree_fingerprint", lambda root, kind: {"x": "y"})
    (reason,) = bc.book_run_refusals(repo, SPEC)
    assert reason.endswith(
        "the certified code has changed since the battery ran; rerun and recertify"
    )


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("schema", "v0", "certificate schema 'v0' is not"),
        ("sessions", 1500, "certificate battery ran at 1500 sessions"),
        ("cells", {}, "no certified battery cell"),
    ],
)
def test_a_certificate_that_does_not_certify_refuses(
    repo: Path, monkeypatch, field: str, value, message: str
) -> None:
    """certificate.fitted_book_refusal, the runner's own rule, judges the certificate at launch."""
    _bound(repo, monkeypatch)
    cert = json.loads((repo / CERT).read_text())
    _commit(repo, {CERT: json.dumps({**cert, field: value})}, "amend the certificate")
    _git(repo, "reset", "-q", "--soft", "HEAD~2")
    _git(repo, "commit", "-qm", "the bind commit")
    (reason,) = bc.book_run_refusals(repo, SPEC)
    assert message in reason


def test_a_book_that_is_not_ridge_multi_refuses(repo: Path, monkeypatch) -> None:
    _bound(repo, monkeypatch, book=_book(kind="ridge"))
    assert bc.book_run_refusals(repo, SPEC) == [f"{SPEC} is not a ridge_multi book"]


def test_a_family_without_a_current_battery_pass_refuses(repo: Path, monkeypatch) -> None:
    _bound(repo, monkeypatch)

    def static_gate(spec, require_pass):
        assert require_pass
        raise RunRefused("family combined_features: no recorded E17 pass")

    monkeypatch.setattr(bc, "static_gate", static_gate)
    assert bc.book_run_refusals(repo, SPEC) == ["family combined_features: no recorded E17 pass"]


def test_the_smoke_only_signal_share_refuses_even_when_t18_names_it(
    repo: Path, monkeypatch
) -> None:
    text = f"power:\n  signal_share: {SIGNAL_SHARE_SMOKE}  # {SMOKE_ONLY_MARKER}\n"
    power = {**RECORD_T18, "signal_share": SIGNAL_SHARE_SMOKE}
    _bound(repo, monkeypatch, book=_book(SIGNAL_SHARE_SMOKE), spec_text=text, power=power)
    smoke, record = bc.book_run_refusals(repo, SPEC)
    assert smoke == (
        f"book cfr_book: power.signal_share {SIGNAL_SHARE_SMOKE} is the smoke-only value (R16)"
    )
    assert record.startswith(f"T18's power record {bc.POWER_RECORD} does not parse: ")
    assert "is the smoke-only value: change SIGNAL_SHARE_SMOKE" in record


def test_a_share_marked_smoke_only_refuses_whatever_its_value(repo: Path, monkeypatch) -> None:
    text = f"power:\n  signal_share: 0.3  # {SMOKE_ONLY_MARKER}\n"
    _bound(repo, monkeypatch, spec_text=text)
    assert bc.book_run_refusals(repo, SPEC) == [
        "book cfr_book: power.signal_share 0.3 is the smoke-only value (R16)"
    ]


def test_a_book_naming_no_family_refuses(repo: Path, monkeypatch) -> None:
    _bound(repo, monkeypatch)
    loaded = _Loaded(_book())
    loaded.families = ()
    monkeypatch.setattr(bc, "load_spec_from_head", lambda root, rel: loaded)
    assert bc.book_run_refusals(repo, SPEC) == [f"{SPEC} names no family"]


def test_a_signal_share_other_than_t18s_refuses(repo: Path, monkeypatch) -> None:
    _bound(repo, monkeypatch, power={**RECORD_T18, "signal_share": 0.25})
    assert bc.book_run_refusals(repo, SPEC) == [
        "book cfr_book: power.signal_share 0.3 is not T18's 0.25"
    ]


def test_no_committed_power_record_refuses(repo: Path, monkeypatch) -> None:
    _bound(repo, monkeypatch, power={})
    assert bc.book_run_refusals(repo, SPEC) == [
        f"T18's power record {bc.POWER_RECORD} is not committed"
    ]


def test_a_power_record_for_another_book_refuses(repo: Path, monkeypatch) -> None:
    _bound(repo, monkeypatch, power={**RECORD_T18, "book": "other"})
    assert bc.book_run_refusals(repo, SPEC) == [
        "T18's power record names book 'other', not cfr_book"
    ]


def test_a_book_without_a_signal_share_refuses(repo: Path, monkeypatch) -> None:
    _bound(repo, monkeypatch, book=_book(None))
    assert bc.book_run_refusals(repo, SPEC) == ["book cfr_book carries no power.signal_share (R16)"]


def test_a_planted_ic_other_than_t18s_refuses(repo: Path, monkeypatch) -> None:
    """B1: the planted IC sets the power refusal, a gate after the ledger; it must be T18's."""
    _bound(repo, monkeypatch, book=_book(ic=0.005))
    assert bc.book_run_refusals(repo, SPEC) == [
        "book cfr_book: power.planted_rank_ic 0.005 is not T18's 0.01"
    ]


@pytest.mark.parametrize(
    ("record", "fragment"),
    [
        ({"book": "cfr_book", "signal_share": 0.3}, "planted_rank_ic None is not a number"),
        ({**RECORD_T18, "planted_rank_ic": 0.03}, "planted_rank_ic 0.03 is not on the prereg 9"),
        ({**RECORD_T18, "signal_share": "0.3"}, "signal_share '0.3' is not a number"),
        ({**RECORD_T18, "signal_share": 1.5}, "signal_share 1.5 is not in (0, 1]"),
        ([1, 2], "is not a JSON object"),
    ],
)
def test_a_power_record_that_does_not_parse_refuses(
    repo: Path, monkeypatch, record, fragment: str
) -> None:
    _bound(repo, monkeypatch, power=record)
    (reason,) = bc.book_run_refusals(repo, SPEC)
    assert reason.startswith(f"T18's power record {bc.POWER_RECORD} does not parse: ")
    assert fragment in reason


def test_a_record_that_is_not_json_refuses(repo: Path, monkeypatch) -> None:
    _bound(repo, monkeypatch)
    read = bc.read_at_commit
    monkeypatch.setattr(
        bc,
        "read_at_commit",
        lambda root, commit, path: (
            "{not json" if path == bc.POWER_RECORD else read(root, commit, path)
        ),
    )
    (reason,) = bc.book_run_refusals(repo, SPEC)
    assert reason.startswith(f"T18's power record {bc.POWER_RECORD} does not parse: ")


# --- counted_run_refusals (run_spec's pre-ledger gate) ---------------------------------------------


def test_a_counted_run_outside_the_launchers_stage_refuses(repo: Path, monkeypatch) -> None:
    _bound(repo, monkeypatch)
    assert bc.counted_run_refusals(repo, SPEC, "") == [
        "a counted ridge_multi run starts only through ic_sweep_launch.sh book-run "
        "(GUARDED_STAGE=book_run; got '')"
    ]
    assert bc.counted_run_refusals(repo, SPEC, bc.GUARDED_STAGE) == []


def test_a_counted_run_carries_every_book_run_refusal(repo: Path, monkeypatch) -> None:
    _bound(repo, monkeypatch, book=_book(ic=0.005))
    assert (
        bc.counted_run_refusals(repo, SPEC, bc.GUARDED_STAGE)
        == bc.book_run_refusals(repo, SPEC)
        == ["book cfr_book: power.planted_rank_ic 0.005 is not T18's 0.01"]
    )


# --- CLI ------------------------------------------------------------------------------------------


def test_the_cli_prints_each_refusal_and_exits_1(repo: Path, monkeypatch, capsys) -> None:
    _commit(repo, {"a": "b"})
    monkeypatch.chdir(repo)
    assert bc.main(["book-run", SPEC]) == 1
    assert capsys.readouterr().out == f"no ridge_multi certificate ({CERT})\n"


def test_the_cli_exits_2_when_it_cannot_decide(monkeypatch, capsys) -> None:
    def boom(root, spec):
        raise OSError("disk")

    monkeypatch.setattr(bc, "book_run_refusals", boom)
    assert bc.main(["book-run", SPEC]) == 2
    assert "could not decide: OSError('disk')" in capsys.readouterr().out
