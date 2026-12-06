"""A capture of a smoke-scale research workload, and its replay (todo 746).

The frozen-verdict replay was voided on 2026-12-05 (owner): its artifacts are gone, so an edit under
src/intelligence/research/ or statistics/ needs a new determinism proof. This tool provides it as
candidate A of docs/plans/2026-12-05-determinism-proof-after-the-frozen-verdict-void.md: capture
first (the workload's inputs and output digests, on the PRE-EDIT tree), then replay after every edit
and compare. A mismatch is a finding, never a regenerated base.

    .venv/bin/python -m scripts.research.determinism.capture_run capture \
        --spec research/specs/family1_intraday_periodicity.yaml
    .venv/bin/python -m scripts.research.determinism.capture_run replay \
        --spec research/specs/family1_intraday_periodicity.yaml

The workload is synthetic only (run_spec --mode synthetic, a fixed seed, 100 names (family 1's power needs m >= PR = 60), 400 sessions:
minutes, no heavy slot), and it charges no look: the runner runs against a null ledger, so
research_run is never written (a capture is evidence, never a counted attempt). The real-panel arm
of the comparison doc is deliberately absent: a real-block digest is only stable while the sampled
window's bars are immutable, and a capture taken while a backfill is writing historical years would
false-mismatch on the replay for reasons unrelated to the edit. Add it only after the corpus is
quiet, and say so in the manifest when you do.

Captures live under logs/research/captures/<code-key-short>/<spec-hash>/ as base.json (inputs and
output digests, with the tool version, the workload argv and the synthetic seed) plus the sampled
artifacts the runner prints. Written once; a replay never rewrites a capture. tools/gate.py keeps
failing loudly on research or statistics edits until a capture exists for the path's key.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from src.core.canonical_json import canonical_json  # noqa: E402
from src.core.service_utils import format_iso_ts  # noqa: E402

TOOL_VERSION = "capture_run/1"  # bump on any change to what a capture records
_CAPTURE_ROOT = REPO_ROOT / "logs" / "research" / "captures"
# A spec without a power block gets run_spec's hardcoded synthetic fallback (PR 60, k 10), which
# needs at least 61 names for the participation ratio to be attainable (synthetic.py: k <= PR <= m).
_NAMES_FLOOR_NO_POWER = 100
_SYNTHETIC = (
    "--mode",
    "synthetic",
    "--synthetic-sessions",
    "400",
    "--synthetic-seed",
    "0",
    "--budget-m",
    "1",
)


def spec_hash(spec: Path) -> str:
    """The spec's canonical-content hash, as the ledger records it."""
    import yaml

    with spec.open() as handle:
        loaded = yaml.safe_load(handle)
    return hashlib.sha256(canonical_json(loaded).encode()).hexdigest()


def code_key() -> str:
    """The rebuild code key of this checkout: what the capture is keyed by."""
    from services.backfill_feature_factory import rebuild_code_key

    return rebuild_code_key()


def synthetic_names(spec: str) -> int:
    """The synthetic panel's name count: the tool's floor, or the spec's own when its power block
    asks for a wider panel (loading_scale_for_pr needs k <= PR <= m)."""
    from src.intelligence.research.spec import load_spec_from_file

    loaded = load_spec_from_file(REPO_ROOT / spec)
    power = getattr(loaded.model, "power", None)
    if power is None:
        return _NAMES_FLOOR_NO_POWER
    return max(_NAMES_FLOOR_NO_POWER, power.n_common_factors, int(power.participation_ratio) + 1)


def workload_supported(spec: str) -> str | None:
    """Why this spec's synthetic arm cannot run, or None when it can. The plant
    (families/intraday_periodicity.SameSlotPlant) pairs the session's bars into 2-bar slots, so a
    spec with bars_per_session not divisible by 2 (the daily specs, bps 1) has no slots at all and
    the panel build raises. run_spec's synthetic mode was built for family 1's 26-bar clock."""
    from src.intelligence.research.spec import load_spec_from_file

    loaded = load_spec_from_file(REPO_ROOT / spec)
    bps = loaded.model.panel.bars_per_session
    if bps % 2:
        return (
            f"bars_per_session {bps} is not divisible by the plant's 2-bar slots: the synthetic "
            "arm (run_spec --mode synthetic) was built for family 1's intraday clock and cannot "
            "build this spec's panel"
        )
    return None


def run_workload(spec: str, names: int) -> tuple[int, str]:
    """run_spec --mode synthetic, in a subprocess whose env activates the null ledger (the capture
    charges no look), with stdout captured for the digest."""
    import os

    argv = [
        sys.executable,
        "-m",
        "scripts.research.run_spec",
        "--spec",
        spec,
        "--synthetic-names",
        str(names),
        *_SYNTHETIC,
    ]
    env = {**os.environ, "CAPTURE_NULL_LEDGER": "1"}
    done = subprocess.run(
        argv, cwd=REPO_ROOT, capture_output=True, text=True, timeout=3600, env=env
    )
    return done.returncode, done.stdout


def null_ledger_site() -> str:
    """The module installed into the child when CAPTURE_NULL_LEDGER=1: run_spec's boot (its head)
    imports it conditionally and swaps PostgresLedger for NullLedger."""
    return "scripts/research/determinism/null_ledger.py"


def digest_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def result_rows(out: str) -> list[dict]:
    """Every RESULT line's JSON payload (a non-JSON RESULT line, such as a partial final write,
    is skipped, never fatal)."""
    rows = []
    for line in out.splitlines():
        if line.startswith("RESULT "):
            try:
                rows.append(json.loads(line[len("RESULT ") :]))
            except json.JSONDecodeError:
                continue
    return rows


def refused_members(rows: list[dict]) -> list[str]:
    return [row["member"] for row in rows if row.get("status") == "refused"]


def capture_dir(spec_hash_short: str) -> Path:
    return _CAPTURE_ROOT / code_key()[:12] / spec_hash_short


def capture(spec: str, repo: Path = REPO_ROOT) -> int:
    """Run the workload on this (pre-edit) tree and write the capture. A capture is written once:
    an existing capture for the same key and spec is never regenerated."""
    from services.batch_support.db import load_config_service_sync
    from src.config.settings import Settings

    conn_spec = Settings()
    spec_path = repo / spec
    sh = spec_hash(spec_path)
    target = capture_dir(sh[:16])
    if (target / "base.json").exists():
        print(f"capture exists: {target} (never regenerated; delete by hand to re-base)")
        return 0
    import psycopg

    with psycopg.connect(conn_spec.database_url, autocommit=True) as conn:
        cfg = load_config_service_sync(conn)
        apr = dict(getattr(cfg, "_cache", {}))
    apr_digest = (
        hashlib.sha256(
            canonical_json({k: str(v) for k, v in sorted(apr.items())}).encode()
        ).hexdigest()
        if apr
        else "unavailable"
    )
    unsupported = workload_supported(spec)
    if unsupported:
        print(f"FAIL: unsupported spec: {unsupported}", file=sys.stderr)
        return 2
    rc, out = run_workload(spec, synthetic_names(spec))
    if rc != 0:
        print(f"FAIL: the workload exited {rc}; nothing captured\n{out[-2000:]}", file=sys.stderr)
        return 1
    # A capture of a refusal is a digest of a refusal: it would pass every replay while proving
    # nothing (2026-12-06: the first capture held four refused members and survived a semantic
    # edit unchanged). Refused members are named in the manifest; a fully-refused capture is
    # invalid and exits nonzero instead of looking like proof.
    rows = result_rows(out)
    refused = refused_members(rows)
    scored = [row for row in rows if row.get("status") != "refused"]
    if refused and not scored:
        print(
            f"FAIL: invalid capture: every member refused ({', '.join(refused)}). "
            "A refusal digest would pass replays while proving nothing. Fix the workload first.",
            file=sys.stderr,
        )
        return 2
    target.mkdir(parents=True, exist_ok=True)
    (target / "stdout.txt").write_text(out)
    manifest = {
        "tool": TOOL_VERSION,
        "captured_at": format_iso_ts(datetime_now()),
        "commit": subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip(),
        "spec": spec,
        "spec_hash": sh,
        "code_key": code_key(),
        "apr_digest": apr_digest,
        "workload": {
            "argv": [
                sys.executable,
                "-m",
                "scripts.research.run_spec",
                "--spec",
                spec,
                *_SYNTHETIC,
            ],
            "synthetic_seed": 0,
            "synthetic_names": synthetic_names(spec),
            "synthetic_sessions": 400,
            "real_panel_block": None,
            "ledger": "null (no research_run row; a capture is not a look)",
        },
        "stdout_digest": digest_text(out),
        "exit_code": rc,
        "member_statuses": dict(
            sorted((row["member"], row.get("status")) for row in result_rows(out))
        ),
    }
    (target / "base.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    print(f"captured: {target}")
    return 0


def replay(spec: str, repo: Path = REPO_ROOT) -> int:
    """Re-run the workload on this (possibly edited) tree and compare with the capture."""
    sh = spec_hash(repo / spec)
    target = capture_dir(sh[:16])
    base_file = target / "base.json"
    if not base_file.exists():
        print(
            f"FAIL: no capture for {spec} at {target}; take one on the pre-edit tree",
            file=sys.stderr,
        )
        return 2
    base = json.loads(base_file.read_text())
    rc, out = run_workload(spec, synthetic_names(spec))
    if rc != base["exit_code"]:
        print(f"MISMATCH: exit {rc} != captured {base['exit_code']}", file=sys.stderr)
        return 1
    same = digest_text(out) == base["stdout_digest"]
    print(f"stdout digest {'EQUAL' if same else 'DIFFERS'}")
    if not same:
        captured = (target / "stdout.txt").read_text().splitlines()
        current = out.splitlines()
        diff = [line for line in set(current) ^ set(captured)]
        print("differing lines (symmetric difference, first 40):", file=sys.stderr)
        for line in sorted(diff)[:40]:
            print(f"  {line[:220]}", file=sys.stderr)
        return 1
    print(
        f"REPLAY OK: {spec} reproduces capture {target} (tool {TOOL_VERSION}, captured {base['captured_at']})"
    )
    return 0


def datetime_now():
    from datetime import UTC, datetime

    return datetime.now(UTC)


def main(argv: list[str] | None = None) -> int:

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_subparsers(dest="mode", required=True)
    for name in ("capture", "replay"):
        sub = mode.add_parser(name)
        sub.add_argument("--spec", required=True, help="repo-relative spec path")
    args = parser.parse_args(argv)
    if args.mode == "capture":
        return capture(args.spec)
    return replay(args.spec)


if __name__ == "__main__":
    raise SystemExit(main())
