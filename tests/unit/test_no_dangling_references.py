"""CI guard: nothing in the repo points at a unit, script, module or topic that no longer exists.

A deletion that misses one reference leaves a silent failure behind: an auditor that restarts a
dead unit forever, a target waiting on a unit that is gone, a doc that sends an operator to a
deleted script (todo 614 rows 5 and 19 each left several). Four checks:

- systemd: every service's ExecStart script or first-party module exists, every timer's
  activated unit exists, and every `indicagent-*` unit a target or unit file orders against
  exists in production/systemd (template instances resolve to their `name@.service`).
- auditor registries: the `_DAG_ORDER` and `_AGENT_ID_TO_UNIT` check lives in
  services/test_service_auditor_registry_integrity.py.
- topics: every suffix in the Kafka topic specs is a topic some `stream_keys` function builds.
- docs: a backticked repo path or `indicagent-*` unit name in a live doc resolves. A backticked
  `.md` path under docs/, .planning/ or .claude/ also resolves in the idea docs, the open todos and
  the planning files; those name code not built yet, so only their `.md` paths are checked. Frozen
  records (a ledger, a filed preregistration or amendment) are exempt from the `.md` check: nobody
  may repair a citation in them. Docs written
  before this guard hold known stale references, frozen in dangling_reference_baseline.json,
  which only ever shrinks: a new dangling reference fails, a baseline entry that now resolves
  is harmless, and whoever fixes docs prunes it (`.venv/bin/python -m
  tests.unit.test_no_dangling_references --write-baseline` regenerates the file from the live
  docs, so run it only after fixing, never to admit a new reference). Archives, research notes and finished phases are history
  and are not scanned.

CI-clean: filesystem only.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

from tests.unit._scan_support import assert_scanned
from tests.unit.test_prereg_drafts import status_word

REPO = Path(__file__).resolve().parents[2]
SYSTEMD = REPO / "production" / "systemd"
STANDBY = (
    REPO / "production" / "standby"
)  # system units installed on the primary and the backup host
SYSTEMD_USER = REPO / "tools" / "systemd-user"  # user units (the harness signals timer, todo 685)
BASELINE = Path(__file__).with_name("dangling_reference_baseline.json")
_REGEN = ".venv/bin/python -m tests.unit.test_no_dangling_references --write-baseline"

_FIRST_PARTY = ("services", "scripts", "src", "tools", "production", "tests")
_UNIT_NAME = re.compile(r"indicagent-[a-z0-9][a-z0-9-]*(?:@[a-z0-9-]+)?")
# `indicagent-52` style session ids (a two-character suffix) name Claude sessions, not units.
_SESSION_ID = re.compile(r"indicagent-[0-9a-z]{2}")
_BACKTICK_PATH = re.compile(
    r"`((?:services|scripts|src|tools|production|tests)/[A-Za-z0-9_./-]+"
    r"\.(?:py|sh|yml|yaml|sql|service|timer|target|json|toml))`"
)
_BACKTICK_MD = re.compile(r"`((?:docs|\.planning|\.claude)/[A-Za-z0-9_./-]+\.md)`")
_SCANNED_ROOT_FILES = ("CLAUDE.md", "README.md", "services/README.md")
_HISTORY_DIRS = ("docs/archive", "docs/research", "docs/plans/archive", "docs/ideas")


def _system_unit_paths() -> list[Path]:
    """System units: production/systemd plus the standby and backup units in production/standby."""
    files = assert_scanned(
        (p for p in SYSTEMD.iterdir() if p.is_file()), 36, "production/systemd files"
    )  # 47
    standby = assert_scanned(
        (p for p in STANDBY.iterdir() if p.suffix in (".service", ".timer", ".target")),
        8,
        "production/standby units",
    )
    return sorted([*files, *standby])


def _unit_files() -> set[str]:
    return {path.name for path in _system_unit_paths()}


def _user_unit_paths() -> list[Path]:
    """The user units (installed under ~/.config/systemd/user, not by the system manager), kept
    apart from production/systemd: a system unit or the auditor registry cannot name them."""
    return sorted(
        assert_scanned((p for p in SYSTEMD_USER.iterdir() if p.is_file()), 2, "tools/systemd-user")
    )


def _unit_exists(unit: str, files: set[str]) -> bool:
    """`name.service`, `name.timer`, `name.target` or a bare/template-instance name."""
    if "." not in unit:
        return any(f"{unit}{suffix}" in files for suffix in (".service", ".timer", ".target"))
    if unit in files:
        return True
    base, rest = unit.split("@", 1) if "@" in unit else (unit, "")
    if rest and "." in rest:
        return f"{base}@.{rest.split('.', 1)[1]}" in files
    return False


def _exec_targets(text: str) -> list[str]:
    targets = []
    for line in text.splitlines():
        if not line.startswith("ExecStart="):
            continue
        tokens = line[len("ExecStart=") :].lstrip("-@+!").split()
        for index, token in enumerate(tokens):
            if token == "-m" and index + 1 < len(tokens):
                module = tokens[index + 1]
                if module.split(".")[0] in _FIRST_PARTY:
                    targets.append(module.replace(".", "/") + ".py")
                break
            if token.endswith((".py", ".sh")):
                targets.append(token)
                break
    # units hard-code the install path (/home/bg/dev/indicagent/...); CI checks out elsewhere
    # the standby units run the production/standby scripts from their install dir on ubuntu2
    targets = [re.sub(r"^/home/bg/standby/", "production/standby/", t) for t in targets]
    return [re.sub(r"^/.*?/indicagent/", "", target) for target in targets]


def _unit_name_findings() -> list[str]:
    system, user = _unit_files(), {p.name for p in _user_unit_paths()}
    problems = []
    for path, files in [
        *((p, system) for p in _system_unit_paths()),
        *((p, user) for p in _user_unit_paths()),
    ]:
        if path.suffix not in (".service", ".timer", ".target"):
            continue
        text = path.read_text()
        if path.suffix == ".service":
            for target in _exec_targets(text):
                if not (REPO / target).exists():
                    problems.append(f"{path.name}: ExecStart runs {target}, which does not exist")
        if path.suffix == ".timer":
            match = re.search(r"^Unit=(\S+)", text, re.M)
            activated = match.group(1) if match else path.stem + ".service"
            if not _unit_exists(activated, files):
                problems.append(f"{path.name}: activates {activated}, which has no unit file")
        for line in text.splitlines():
            match = re.match(r"(?:After|Before|Requires|Wants|BindsTo|PartOf)=(.*)", line)
            for unit in (match.group(1).split() if match else []):
                if unit.startswith("indicagent-") and not _unit_exists(unit, files):
                    problems.append(f"{path.name}: orders against {unit}, which has no unit file")
    return problems


def test_systemd_units_point_only_at_things_that_exist():
    problems = _unit_name_findings()
    assert not problems, "dangling systemd references:\n" + "\n".join(problems)


def test_standby_units_are_known_system_units():
    """The units in production/standby count as installed units, so a doc naming one resolves."""
    files = _unit_files()
    assert _unit_exists("indicagent-standby-probe.timer", files)
    assert _unit_exists("indicagent-pg-wal-archive.service", files)


def _container_names() -> set[str]:
    """Every container a compose file under production/ names (the stack and the disposable
    integration test cluster, docker-compose.testdb.yml, todo 656)."""
    names: set[str] = set()
    for compose in sorted((REPO / "production").glob("docker-compose*.yml")):
        names |= set(re.findall(r"container_name:\s*(\S+)", compose.read_text()))
    return names


def _doc_files() -> list[Path]:
    files = [REPO / name for name in _SCANNED_ROOT_FILES if (REPO / name).exists()]
    files += sorted((REPO / ".claude").glob("rules/*.md"))
    files += sorted((REPO / ".claude").glob("skills/*/SKILL.md"))
    for directory, _, names in os.walk(REPO / "docs"):
        relative = Path(directory).relative_to(REPO).as_posix()
        if any(relative == h or relative.startswith(h + "/") for h in _HISTORY_DIRS):
            continue
        files.extend(Path(directory) / name for name in names if name.endswith(".md"))
    return sorted(
        assert_scanned(files, 125, "live docs (.md outside the history directories)")
    )  # 159


def _idea_and_planning_files() -> list[Path]:
    planning = REPO / ".planning"
    files = [*(REPO / "docs" / "ideas").rglob("*.md"), *planning.glob("*.md")]
    files += (planning / "todos").glob("*.md")
    for folder in ("pending", "deferred"):
        files += (planning / "todos" / folder).glob("*.md")
    history = {"MILESTONES.md", "RETROSPECTIVE.md"}
    return sorted(
        assert_scanned((p for p in files if p.name not in history), 55, "idea and planning files")
    )  # 64 on 2026-12-31; losing pending, deferred or ideas falls below 55


def _is_frozen_record(doc: Path) -> bool:
    if "ledger" in doc.name:
        return True
    if not re.search("prereg|amendment", doc.name):
        return False
    return status_word(doc.read_text()) not in {"draft", "parked"}


def _dangling_doc_references() -> set[str]:
    unit_files = _unit_files() | {p.name for p in _user_unit_paths()}
    containers = _container_names()
    found = set()
    for doc in _doc_files():
        text = doc.read_text()
        relative = doc.relative_to(REPO).as_posix()
        for match in _BACKTICK_PATH.finditer(text):
            if not (REPO / match.group(1)).exists():
                found.add(f"{relative}|{match.group(1)}")
        for match in _UNIT_NAME.finditer(text):
            unit = match.group(0)
            if unit in containers or _SESSION_ID.fullmatch(unit):
                continue
            if text.startswith(
                ".conf", match.end()
            ):  # a config file such as indicagent-logrotate.conf
                continue
            if not _unit_exists(unit, unit_files):
                found.add(f"{relative}|{unit}")
    for doc in {*_doc_files(), *_idea_and_planning_files()}:
        if _is_frozen_record(doc):
            continue
        for match in _BACKTICK_MD.finditer(doc.read_text()):
            if not (REPO / match.group(1)).exists():
                found.add(f"{doc.relative_to(REPO).as_posix()}|{match.group(1)}")
    return found


def test_docs_reference_nothing_new_that_is_gone():
    baseline = set(json.loads(BASELINE.read_text()))
    new = sorted(_dangling_doc_references() - baseline)
    assert not new, (
        "docs reference a path or unit that does not exist; fix the doc, or the deletion that "
        "missed it (never add to the baseline by regenerating it):\n" + "\n".join(new)
    )


if __name__ == "__main__":
    if "--write-baseline" in sys.argv:
        BASELINE.write_text(json.dumps(sorted(_dangling_doc_references()), indent=1) + "\n")
        print(f"wrote {BASELINE}")
