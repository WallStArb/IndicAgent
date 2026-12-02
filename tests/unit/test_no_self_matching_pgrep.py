"""A `pgrep -f` or `pkill -f` pattern must not match the command line that runs it.

A shell or watcher whose own command text contains the pattern finds itself: a wait loop never ends
and a `pkill -f` kills its caller (the 2026-12-02 watcher that missed the 20:06Z deadline, todo 685
retro). The cure is a bracketed pattern (`[o]ps_member_verdicts`: the regex matches the name, the
command text holds `[o]ps`, which it does not match), an exact-name match (`pgrep -x`), or a
reviewed opt-out: `pgrep-ok: <reason>` on the line or the line above, for a caller that filters the
matches itself (a Python interpreter test on the listed command line).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCAN_DIRS = ("scripts", "tools", "logs/lead")
SUFFIXES = {".sh", ".py", ".bash"}
# logs/lead also holds the runbooks whose copy-paste lines the incident came from.
LEAD_SUFFIXES = SUFFIXES | {".md"}

_SHELL_CALL = re.compile(r"\b(?:pgrep|pkill)\b(?P<rest>.*)")
_LIST_CALL = re.compile(r"""(["'])(?:pgrep|pkill)\1\s*,(?P<rest>.*)""")
_TOKEN = re.compile(r"""'[^']*'|"[^"]*"|[^\s,]+""")
_SHORT_FLAGS = re.compile(r"-[A-Za-z]+")
# Options whose next token is a value, not the pattern.
_VALUE_OPTIONS = set(
    "-u -U -g -G -P -s -t -F -O --euid --uid --pgroup --group --parent --session --terminal".split()
)
_BRACKETED = re.compile(r"\[[A-Za-z0-9_]\][A-Za-z0-9_]")
_OPT_OUT = "pgrep-ok:"
_THIS_FILE = Path(__file__).resolve()
# Reviewed calls whose file the chain or a live run sources, so an in-file annotation would edit it:
# path -> the pgrep call text. Each filters the listed pids to python interpreters itself.
_REVIEWED = {"scripts/ops/guarded_run_common.sh": 'pgrep -f "$re"'}


def _logical_lines(text: str) -> list[tuple[int, str]]:
    """(first physical line number, text) with backslash continuations joined."""
    out: list[tuple[int, str]] = []
    pending: list[str] = []
    start = 0
    for number, line in enumerate(text.splitlines(), 1):
        if not pending:
            start = number
        if line.endswith("\\"):
            pending.append(line[:-1])
            continue
        out.append((start, " ".join([*pending, line])))
        pending = []
    if pending:
        out.append((start, " ".join(pending)))
    return out


def _tokens(rest: str) -> list[str]:
    """Quote-aware tokens of the text after the command word, up to an unquoted comment."""
    tokens = []
    for token in _TOKEN.findall(rest):
        if token.startswith("#"):
            break
        if token[0] in "'\"" and token[-1] == token[0] and len(token) > 1:
            token = token[1:-1]
        else:
            token = token.rstrip("])`")
        tokens.append(token)
    return tokens


def _self_matching(line: str) -> bool:
    call = _LIST_CALL.search(line) or _SHELL_CALL.search(line)
    if call is None:
        return False
    tokens = _tokens(call.group("rest"))
    full = exact = False
    pattern = None
    skip = False
    for token in tokens:
        if skip:
            skip = False
        elif token in ("--full", "--exact"):
            full, exact = full or token == "--full", exact or token == "--exact"
        elif token in _VALUE_OPTIONS:
            skip = True
        elif _SHORT_FLAGS.fullmatch(token):
            full, exact = full or "f" in token, exact or "x" in token
        elif not token.startswith("-") and pattern is None:
            pattern = token  # options may follow the pattern (GNU pgrep), so keep reading flags
    if not full or exact:
        return False
    return pattern is None or not _BRACKETED.search(pattern)


def scan_text(text: str) -> list[int]:
    """Line numbers (1-based, of the call's first line) of a self-matching `pgrep -f` or
    `pkill -f`: the pattern argument (not the rest of the line) must hold a bracketed letter."""
    lines = text.splitlines()
    hits = []
    for number, logical in _logical_lines(text):
        if logical.lstrip().startswith("#"):
            continue
        if not _self_matching(logical):
            continue
        previous = lines[number - 2] if number > 1 else ""
        if _OPT_OUT in logical or _OPT_OUT in previous:
            continue
        hits.append(number)
    return hits


def _files() -> list[Path]:
    found: list[Path] = []
    for name in SCAN_DIRS:
        base = REPO / name
        if base.is_dir():
            found += [
                path
                for path in sorted(base.rglob("*"))
                if path.is_file()
                and path.suffix in (LEAD_SUFFIXES if name == "logs/lead" else SUFFIXES)
                and path.resolve() != _THIS_FILE
            ]
    return found


def test_no_self_matching_pgrep_in_scripts_tools_and_lead_logs() -> None:
    offenders = []
    for path in _files():
        relative = str(path.relative_to(REPO))
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        for number in scan_text("\n".join(lines)):
            if _REVIEWED.get(relative) and _REVIEWED[relative] in lines[number - 1]:
                continue
            offenders.append(f"{relative}:{number}")
    assert not offenders, (
        "pgrep -f / pkill -f with an unbracketed pattern (bracket it: [o]ps_x; or pgrep -x; "
        "or annotate a filtered caller with 'pgrep-ok: reason'): " + ", ".join(offenders)
    )


@pytest.mark.parametrize(
    ("line", "flagged"),
    [
        ("pgrep -f 'ops_member_verdicts_1d'", True),
        ("pgrep -af ops_x | grep -v pgrep", True),
        ('pkill -f "services.corpus_rerun"', True),
        ('subprocess.run(["pgrep", "-af", pattern])', True),
        ("pgrep -f '[o]ps_member_verdicts_1d'", False),
        ("pgrep -f '[o]ps_a|[b]ar_b'", False),
        ("pgrep -x memtester", False),
        ("pgrep -fx 'exact name'", False),
        ("pgrep -u bg python", False),
        ("# pgrep -f ops_x in a comment", False),
        ("pgrep --full ops_x", True),
        ("pkill --full ops_x", True),
        ('["pgrep", "--full", pat]', True),
        ("pkill \\\n  -f ops_x", True),
        ('pgrep -f ops_x | grep -v "[a]b"', True),
        ("pgrep -f ops_x  # see [a]b", True),
        ("pgrep ops_x -f", True),
        ("pgrep ops_x -f -x", False),
        ("pgrep '[o]ps_x' -f", False),
        ("`pgrep -af 'stepm_sweep|other'`", True),
        ("`pgrep -af '[s]tepm_sweep|[o]ther'`", False),
        ("pgrep -f '[o]ps' | grep -v pgrep", False),
        ("pgrep --full --exact name", False),
        ("pgrep -u bg -f '[o]ps_x'", False),
        ('pgrep -f "$re"  # pgrep-ok: matches are filtered by interpreter name', False),
    ],
)
def test_scan_text_classifies_calls(line: str, flagged: bool) -> None:
    assert bool(scan_text(line)) is flagged


def test_scan_text_accepts_an_opt_out_on_the_line_above() -> None:
    assert scan_text('# pgrep-ok: filtered below\npids=$(pgrep -f "$re")') == []
    assert scan_text('pids=$(pgrep -f "$re")') == [1]
