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
from scripts.research.generate_combined_feature_spec import SIGNAL_SHARE_SMOKE, SMOKE_ONLY_MARKER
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


def _head_files() -> dict[str, str]:
    return {path: "x" for path in (*bc.CODE_TASK_FILES, *bc.BATTERY_HEAD_FILES)}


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


def _book(share: float | None = 0.3, kind: str = "ridge_multi", name: str = "cfr_book") -> BookSpec:
    return BookSpec.model_construct(
        book=name,
        combiner=CombinerSpec.model_construct(kind=kind),
        power=PowerSpec.model_construct(signal_share=share),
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
    power: dict | None = None,
    extra: dict[str, str] | None = None,
    cert_commit: str | None = None,
    record: str = RECORD,
) -> None:
    """A battery head on origin/main, then the bind commit: the certificate, its record copy and a pass
    record (plus `extra`)."""
    power = {"book": "cfr_book", "signal_share": 0.3} if power is None else power
    files = {SPEC: spec_text, "src/x.py": "code"}
    if power:
        files[bc.POWER_RECORD] = json.dumps(power)
    head = _commit(repo, files)
    _git(repo, "update-ref", "refs/remotes/origin/main", head)
    cert = {
        "schema": certificate.SCHEMA,
        "sessions": certificate.REAL_SESSIONS,
        "commit": cert_commit or head,
        "record": record,
        "code": CODE,
        "ridge": {"window_sessions": 252},
        "cells": {c: _HOLDS for c in certificate.required_cells("ridge_multi", None)},
    }
    _commit(
        repo,
        {
            CERT: json.dumps(cert),
            record: "{}",
            "research/battery_passes/cfr.json": "{}",
            **(extra or {}),
        },
    )
    monkeypatch.setattr(certificate, "working_tree_fingerprint", lambda root, kind: dict(CODE))
    monkeypatch.setattr(bc, "load_spec_from_head", lambda root, rel: _Loaded(book or _book()))
    monkeypatch.setattr(bc, "static_gate", lambda spec, require_pass: "gate")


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
    assert reason.endswith(f"are not the certificate's commit {first} alone")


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
    power = {"book": "cfr_book", "signal_share": SIGNAL_SHARE_SMOKE}
    _bound(repo, monkeypatch, book=_book(SIGNAL_SHARE_SMOKE), spec_text=text, power=power)
    assert bc.book_run_refusals(repo, SPEC) == [
        f"book cfr_book: power.signal_share {SIGNAL_SHARE_SMOKE} is the smoke-only value (R16)"
    ]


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
    _bound(repo, monkeypatch, power={"book": "cfr_book", "signal_share": 0.25})
    assert bc.book_run_refusals(repo, SPEC) == [
        "book cfr_book: power.signal_share 0.3 is not T18's 0.25"
    ]


def test_no_committed_power_record_refuses(repo: Path, monkeypatch) -> None:
    _bound(repo, monkeypatch, power={})
    assert bc.book_run_refusals(repo, SPEC) == [
        f"T18's power record {bc.POWER_RECORD} is not committed"
    ]


def test_a_power_record_for_another_book_refuses(repo: Path, monkeypatch) -> None:
    _bound(repo, monkeypatch, power={"book": "other", "signal_share": 0.3})
    assert bc.book_run_refusals(repo, SPEC) == [
        "T18's power record names book 'other', not cfr_book"
    ]


def test_a_book_without_a_signal_share_refuses(repo: Path, monkeypatch) -> None:
    _bound(repo, monkeypatch, book=_book(None))
    assert bc.book_run_refusals(repo, SPEC) == ["book cfr_book carries no power.signal_share (R16)"]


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
