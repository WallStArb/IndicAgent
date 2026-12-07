"""Write the E17 fitted-book certificate from a battery record (plan 187-08).

    .venv/bin/python scripts/research/certify_fitted_books.py <record.json | cell_dir>
        [--commit <sha>] [--kind ridge|ridge_multi]

A directory is the --cell-dir of a per-cell battery run (e17_null_battery.py): its cell files are
merged into the single record first (the same record a run without --cell-dir writes).

The battery's commit comes from the record (the driver writes it, with any uncommitted change to
the certified code, which refuses); `--commit` is accepted only for a record written before the
driver recorded it. The certificate is written only when the certified code
(certificate.CERTIFIED_CODE) is the same at that commit and in the checkout the runner imports
(certificate.CODE_ROOT), so it describes the code that will execute. The record is copied into
research/certificates/records/ so the counts behind the certificate are committed and
auditable. Each cell's book arm is recorded with its rejections and bound per level and whether
it holds, plus the ridge configuration the battery ran; the runner's admission check decides
from that. Commit both files.
"""

from __future__ import annotations

import argparse
import importlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.research import e17_null_battery  # noqa: E402
from src.intelligence.research import certificate as cert  # noqa: E402


def book_cells(record: dict) -> dict[str, dict]:
    """{cell: {level: {rejected, bound, holds}}} for each cell's book arm; a cell with more than
    one book arm refuses, since which one the certificate means would be ambiguous."""
    out = {}
    for row in record["report"]:
        if not row["arm"].startswith("book_"):
            continue
        if row["cell"] in out:
            raise SystemExit(f"cell {row['cell']} has more than one book arm")
        out[row["cell"]] = {
            level: {
                "rejected": v["rejected"],
                "bound": v["bound"],
                "holds": v["rejected"] <= v["bound"],
            }
            for level, v in row["levels"].items()
        }
    return out


def check_battery(record: dict, kind: str) -> None:
    """A kind is certified only by its own battery: the multi-input ridge by the combined-feature
    battery, the 187-08 ridge by null_battery."""
    expected = cert.CERTIFIED_BATTERY[kind]
    if record.get("battery") != expected:
        raise SystemExit(
            f"{record.get('battery')} is not the battery that certifies {kind} ({expected})"
        )


def check_member_set(record: dict, battery_module) -> None:
    """The cells ran the member set the certificate will bind (count and longest memory): a
    record made at another set than the active one refuses, never certifies."""
    wanted = battery_module.active_member_set()
    for sc in record["scenarios"]:
        if (sc["members"], sc["max_member_memory"]) != (wanted.members, wanted.max_member_memory):
            raise SystemExit(
                f"cell {sc['name']} ran {sc['members']} members at memory {sc['max_member_memory']}; "
                f"the active member set is {wanted.members} at {wanted.max_member_memory}"
            )


def record_sessions(record: dict) -> int:
    lengths = {sc["sessions"] for sc in record["scenarios"]}
    if len(lengths) != 1:
        raise SystemExit(f"cells ran at different lengths: {sorted(lengths)}")
    return lengths.pop()


def read_at_commit(root: Path, commit: str, path: str) -> str | None:
    """A file's text at `commit`; None for an optional certified file absent at an existing
    commit. A missing required file or an unknown commit raises."""
    shown = subprocess.run(
        ["git", "-C", str(root), "show", f"{commit}:{path}"], capture_output=True, text=True
    )
    if shown.returncode == 0:
        return shown.stdout
    commit_exists = subprocess.run(
        ["git", "-C", str(root), "cat-file", "-e", f"{commit}^{{commit}}"], capture_output=True
    )
    if path in cert.OPTIONAL_FILES and commit_exists.returncode == 0:
        return None
    shown.check_returncode()
    return shown.stdout


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("record")
    parser.add_argument(
        "--commit", default=None, help="only for a record that does not carry its commit"
    )
    parser.add_argument(
        "--kind",
        default="ridge",
        choices=sorted(cert.CERTIFICATE_PATHS),
        help="the combiner kind the record certifies; its certificate file and code list follow",
    )
    args = parser.parse_args()
    root = cert.CODE_ROOT
    source = Path(args.record)
    if source.is_dir():
        record = e17_null_battery.merge_cell_records(source)
        source = source.parent / f"{source.name}.json"
        source.write_text(json.dumps(record, indent=2))  # the copy the certificate cites
    else:
        record = json.loads(source.read_text())
    check_battery(record, args.kind)
    if args.kind == "ridge_multi":
        check_member_set(record, importlib.import_module(record["battery"]))
    if record.get("dirty_certified_code"):
        raise SystemExit(f"battery ran on uncommitted code: {record['dirty_certified_code']}")
    commit = record.get("commit") or args.commit
    if commit is None:
        raise SystemExit("the record carries no commit; pass --commit")
    if record.get("commit") and args.commit and args.commit != record["commit"]:
        raise SystemExit(f"--commit {args.commit} is not the record's {record['commit']}")

    then = cert.code_fingerprint(lambda path: read_at_commit(root, commit, path), args.kind)
    now = cert.working_tree_fingerprint(root, args.kind)
    changed = sorted(k for k in now if now[k] != then.get(k))
    if changed:
        raise SystemExit(f"certified code changed since {commit}: {changed}")
    copy = root / "research/certificates/records" / source.name
    copy.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, copy)
    config = cert.ridge_multi_config if args.kind == "ridge_multi" else cert.ridge_config
    out = {
        "schema": cert.SCHEMA,
        "record": str(copy.relative_to(root)),
        "commit": commit,
        "ridge": config(importlib.import_module(record["battery"])),
        "battery": record["battery"],
        "sims_per_cell": record["sims_per_cell"],
        "sessions": record_sessions(record),
        "code": now,
        "cells": book_cells(record),
    }
    path = root / cert.CERTIFICATE_PATHS[args.kind]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n")
    print(json.dumps({c: {k: v["holds"] for k, v in lv.items()} for c, lv in out["cells"].items()}))
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
