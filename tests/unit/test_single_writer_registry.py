"""CI guard: the single_writer invariant for every canonical data layer table (plan 185-44).

Canonical tables are the tables the migrations create (tests/unit/_migration_catalog.py) whose
name belongs to the data layer: _CANONICAL_TABLE. Every one of them needs a _REGISTRY entry,
and a registry entry for a table the migrations no longer create fails as stale. An entry is
either
- Covered(<test file>): a dedicated boundary test owns the table's writers; this guard asserts
  the file exists and names the table, and scans nothing itself, or
- a tuple of Writer(module, segment, reason): the modules under services/, src/ and scripts/ that
  write the table (INSERT INTO, UPDATE, DELETE FROM, COPY, TRUNCATE, MERGE INTO, or asyncpg
  copy_records_to_table/copy_to_table on its literal name). The scanned writer set must equal
  the registered one: an unregistered writer fails and a registered module that no longer
  writes fails as stale. One writer per table, or one per declared segment: every writer then
  names the segment it owns on one dimension (`rule`, `inferred_by`, `monitor_type`, a
  timeframe set), the declared sets are pairwise disjoint, and at most one writer owns the
  complement (segment None, "every other value"). A writer that breaks this is entered
  TEMPORARY with `retire: <plan id>` naming the plan that removes it; the expiry guard
  (test_temporary_allow_list_expiry.py) fails the entry once that plan completes. An empty
  tuple registers a table nothing may write.

Later plans that add a canonical table or a writer edit this registry in the same commit.
CI-clean: filesystem only, no database. A write through a table name held in a variable
(f"INSERT INTO {table}") is invisible to the scan, as in every boundary test.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from tests.unit._migration_catalog import REPO_ROOT, migration_catalog
from tests.unit._scan_support import assert_scanned

_SEARCH_DIRS = ("services", "src", "scripts")
_FILE_GLOBS = ("*.py", "*.sh", "*.sql")
_CANONICAL_TABLE = re.compile(
    r"^(?:ohlcv_|bar_|market_data_|canonical_bar_|corporate_action|listing_venue|dividend_|"
    r"integrity_monitor|reference_raw|security_identifier|ticker_event|definition_epoch|"
    r"short_interest)"
)


@dataclass(frozen=True)
class Covered:
    test_file: str


@dataclass(frozen=True)
class Writer:
    module: str
    segment: tuple[str, frozenset[str]] | None = None
    reason: str = ""


def _segment(dimension: str, *values: str) -> tuple[str, frozenset[str]]:
    return dimension, frozenset(values)


_SCRUB_RULES = (
    "price_sanity",
    "ohlc_invariant",
    "non_positive_price",
    "vol_scaled_jump",
    "stale_print",
    "volume_outlier",
    "view_disagreement",
    "return_magnitude",
    "gap_before_next",
)

_REGISTRY: dict[str, Covered | tuple[Writer, ...]] = {
    # Tables with a dedicated boundary test.
    "market_data_ohlcv": Covered("tests/unit/test_market_data_ohlcv_writer_boundary.py"),
    "ohlcv_coverage": Covered("tests/unit/test_ohlcv_coverage_writer_boundary.py"),
    # canonical_bar_lineage is a view since migration 447 (plan 185-38); the lineage/digest
    # boundary test still fails any statement that writes the name.
    "bar_content_digest": Covered("tests/unit/test_canonical_lineage_digest_writer_boundary.py"),
    # One writer per ohlcv_load.source segment (plan 185-31).
    "ohlcv_load": Covered("tests/unit/test_ohlcv_load_revision_writer_boundary.py"),
    "ohlcv_revision": Covered("tests/unit/test_ohlcv_load_revision_writer_boundary.py"),
    # Scanned here.
    # Rows are decisions: the migration 446 seed, then the policy CLI only (plan 185-38; 185-37
    # reuses it for exception rows on evidence).
    "bar_source_policy": (
        Writer(
            "scripts/ops/bars/ops_source_policy.py",
            reason="the only writer after the seed: admission-sweep exception rows, --add, --close",
        ),
    ),
    "ohlcv_raw": Covered("tests/unit/test_ohlcv_raw_writer_boundary.py"),
    # Selection's durable session record (migration 480; third review of plan 191-07).
    "bar_session_choice": (
        Writer(
            "services/bar_selection.py",
            reason="record_session_choices: the selection writer keeps it equal to its choices",
        ),
    ),
    # Kind cutover records (migration 687, todo 770): no writer until the cutover step is built.
    "bar_kind_cutover": (
        Writer(
            "scripts/ops/bars/ops_sip_raw_landing.py",
            reason="the cutover step: one append-only row per series, then its re-selection",
        ),
    ),
    # Restatement flags for review (migration 481, D-191-N).
    "ohlcv_restatement_flag": (
        Writer(
            "services/ohlcv_ingress_contract.py",
            reason="the ingress contract records each load the restatement detector flags",
        ),
    ),
    # A whole vendor load of a month and its unresolved names (migration 702, todo 650).
    "ohlcv_feed_load": (
        Writer(
            "services/feed_load.py",
            reason="record_feed_load: the Massive loader calls it when a whole load exits 0",
        ),
    ),
    "ohlcv_load_file": (
        Writer(
            "services/ohlcv_ingress_contract.py",
            reason="one row per vendor file a load read; the ingress contract upserts it beside "
            "the ohlcv_load row (todo 733, migration 652)",
        ),
    ),
    "ohlcv_request": (
        Writer(
            "services/ohlcv_request_writer.py",
            reason="the fetch ledger writer (RequestSink / AsyncRequestSink, phase 191 plan 02)",
        ),
    ),
    "ohlcv_empty_history": (),  # frozen record: its writer left with the IBKR fetcher (todo 613)
    "bar_quality_flag": (
        Writer(
            "services/bar_scrub.py",
            _segment("rule", *_SCRUB_RULES, "split_seam"),
            "the scrub's flag writer (write_flags); split_seam rows came through it from the "
            "plan 15 seam audit (deleted in 185-42)",
        ),
        Writer(
            "services/bar_derivation.py",
            _segment(
                "rule",
                "constituent_flag",
                "partial_constituents",
                "fallback_seam",
                "pre_split_unrefetched",
                "no_provider_volume",
            ),
            "the grid stage's derived-bar flags, and the daily stage's d2-v2 flags (plan "
            "185-36), which it decides and writes through bar_scrub.write_flags",
        ),
    ),
    "corporate_action": (
        Writer(
            "scripts/ops/bars/ops_split_detect.py",
            _segment("inferred_by", "nightly_overlap", "operator"),
            "the overlap split detector (migration 406) and its sanctioned corrections: "
            "--supersede, --void, --hold-rescale (migration 461, plan 185-51)",
        ),
        Writer(
            "scripts/ops/bars/ops_split_calendar_audit.py",
            _segment("inferred_by", "calendar_audit", "massive_reference"),
            "splits canonical 1d carries unadjusted, confirmed from the external split calendar "
            "(migration 567, todo 587); Massive splits missing from corporate_action, confirmed "
            "by the vendor's own tape (migration 586, todo 600 step 4)",
        ),
        Writer(
            "scripts/ops/bars/ops_sip_raw_landing.py",
            reason="the ex_date landing (migration 687, todo 770): a superseding market row that "
            "keeps the old row's source, and the void rows of its sip_rth route rows",
        ),
    ),
    # Held names (migration 461, plan 185-51): record_hold and release_hold only.
    "bar_hold": (
        Writer(
            "services/bar_hold.py",
            reason="the one writer of held names; the fetcher's overlap judge, "
            "ops_split_detect.py and the Massive loader call it",
        ),
    ),
    "integrity_monitor": (
        Writer(
            "src/core/integrity_monitor.py",
            None,
            "the shared writer: every monitor_type not declared below goes through it",
        ),
        Writer(
            "scripts/ops/alpha/ops_dependence_length_diagnostic.py",
            _segment("monitor_type", "ic_bootstrap"),
            "raw INSERT of its own monitor_type",
        ),
    ),
    "listing_venue": (
        Writer("services/listing_venue_writer.py", reason="the venue history writer (D-19)"),
    ),
    "bar_derivation_batch": (
        Writer("services/bar_derivation_batch.py", reason="provenance batches for every stage"),
    ),
    "short_interest": (
        Writer(
            "services/short_interest_writer.py",
            reason="Massive short interest versions, point in time (migration 660)",
        ),
    ),
    "short_interest_publication": (
        Writer(
            "services/short_interest_writer.py",
            reason="FINRA publication calendar (migration 660)",
        ),
    ),
    "dividend_events": (
        Writer(
            "services/dividend_event_writer.py",
            reason="Yahoo and Massive dividends (todo 428, migration 608; the IBKR-derived source retired 2026-12-05)",
        ),
        Writer(
            "scripts/ops/ops_dividend_narrow_load.py",
            reason="TEMPORARY: the one-time narrow Massive load and its restore (todo 846, ledger 2026-12-25c)",
        ),
    ),
    "dividend_event_coverage": (
        Writer("services/dividend_event_writer.py", reason="dividend coverage windows"),
        Writer(
            "scripts/ops/ops_dividend_narrow_load.py",
            reason="TEMPORARY: the one-time narrow Massive load and its restore (todo 846, ledger 2026-12-25c)",
        ),
    ),
    "dividend_event_coverage_gap": (
        Writer("services/dividend_event_writer.py", reason="holes in a coverage window (608)"),
        Writer(
            "scripts/ops/ops_dividend_narrow_load.py",
            reason="TEMPORARY: the one-time narrow Massive load and its restore (todo 846, ledger 2026-12-25c)",
        ),
    ),
    # nothing writes dividend_date_dispute since 2026-12-05: the two-source reconciliation
    # retired with the IBKR dividend source (todo 504); its historical rows stand.
    "dividend_date_dispute": (),
    # Massive admission schema (migration 586, todo 600). Nothing may write the reference and
    # identity tables until the admission loaders register here as their one writer;
    # definition_epoch is written by migrations only, for good.
    "reference_raw": (
        Writer(
            "services/reference_raw_writer.py",
            reason="reference captures: Massive, IBKR, OpenFIGI (todo 600)",
        ),
    ),
    "security_identifier": (
        Writer(
            "services/ticker_entity_map_writer.py",
            reason="ticker-entity map stage 1 (todo 600 step 3b)",
        ),
    ),
    "ticker_event": (
        Writer(
            "services/ticker_entity_map_writer.py",
            reason="ticker-entity map stage 1 (todo 600 step 3b)",
        ),
    ),
    "definition_epoch": (),
}


def writer_pattern(table: str) -> re.Pattern[str]:
    name = re.escape(table)
    return re.compile(
        r"\b(?:INSERT\s+INTO|UPDATE|DELETE\s+FROM|COPY|TRUNCATE(?:\s+TABLE)?|MERGE\s+INTO)\s+"
        rf"(?:ONLY\s+)?(?:public\.)?{name}\b"
        rf"|\bcopy_(?:records_)?to_table\(\s*[\"']{name}[\"']"
    )


def scan_writers(repo_root: Path, tables: Iterable[str]) -> dict[str, set[str]]:
    patterns = {table: writer_pattern(table) for table in tables}
    writers: dict[str, set[str]] = {table: set() for table in patterns}
    for directory in _SEARCH_DIRS:
        for glob in _FILE_GLOBS:
            for path in (repo_root / directory).rglob(glob):
                if "__pycache__" in path.parts:
                    continue
                text = path.read_text(encoding="utf-8", errors="ignore")
                for table, pattern in patterns.items():
                    if table in text and pattern.search(text):
                        writers[table].add(str(path.relative_to(repo_root)))
    return writers


def _segment_problems(table: str, entries: tuple[Writer, ...]) -> list[str]:
    owned = [entry for entry in entries if "TEMPORARY" not in entry.reason]
    if len(owned) <= 1:
        return []
    problems: list[str] = []
    complements = [entry.module for entry in owned if entry.segment is None]
    if len(complements) > 1:
        problems.append(
            f"{table}: {len(complements)} writers claim the whole table ({complements}); "
            "declare a segment for each, or mark the extra writer TEMPORARY with a retire clause"
        )
    declared = [entry for entry in owned if entry.segment is not None]
    dimensions = {entry.segment[0] for entry in declared if entry.segment}
    if len(dimensions) > 1:
        problems.append(f"{table}: segments on more than one dimension {sorted(dimensions)}")
    for i, first in enumerate(declared):
        for second in declared[i + 1 :]:
            assert first.segment and second.segment
            overlap = first.segment[1] & second.segment[1]
            if overlap:
                problems.append(
                    f"{table}: {first.module} and {second.module} overlap on "
                    f"{first.segment[0]} {sorted(overlap)}"
                )
    for entry in declared:
        if entry.segment and not entry.segment[1]:
            problems.append(f"{table}: {entry.module} declares an empty segment")
    return problems


def registry_violations(
    canonical: Iterable[str],
    registry: Mapping[str, Covered | tuple[Writer, ...]],
    writers: Mapping[str, set[str]],
    repo_root: Path,
) -> list[str]:
    canonical = set(canonical)
    problems = [
        f"{table}: canonical table with no _REGISTRY entry (register its single writer)"
        for table in sorted(canonical - set(registry))
    ]
    problems += [
        f"{table}: registered but no longer created by the migrations; remove the entry"
        for table in sorted(set(registry) - canonical)
    ]
    for table in sorted(canonical & set(registry)):
        entry = registry[table]
        if isinstance(entry, Covered):
            path = repo_root / entry.test_file
            if not path.exists():
                problems.append(f"{table}: dedicated test {entry.test_file} does not exist")
            elif not re.search(rf"\b{re.escape(table)}\b", path.read_text()):
                problems.append(f"{table}: dedicated test {entry.test_file} never names it")
            continue
        registered = {writer.module for writer in entry}
        found = writers.get(table, set())
        problems += [
            f"{table}: {module} writes it outside the registered writers "
            f"{sorted(registered) or '(none)'} (single_writer)"
            for module in sorted(found - registered)
        ]
        problems += [
            f"{table}: registered writer {module} no longer writes it; remove it"
            for module in sorted(registered - found)
        ]
        problems += _segment_problems(table, entry)
    return problems


def _canonical_tables(tables: Iterable[str]) -> set[str]:
    return {table for table in tables if _CANONICAL_TABLE.match(table)}


def test_every_canonical_table_has_a_single_registered_writer():
    tables, _ = migration_catalog()
    canonical = _canonical_tables(tables)
    scanned = [table for table in canonical if not isinstance(_REGISTRY.get(table), Covered)]
    assert_scanned(  # the writer scan walks these; 415 files on 2026-11-26
        (
            p
            for d in _SEARCH_DIRS
            for g in _FILE_GLOBS
            for p in (REPO_ROOT / d).rglob(g)
            if "__pycache__" not in p.parts
        ),
        330,
        "services, src and scripts files",
    )
    problems = registry_violations(
        canonical, _REGISTRY, scan_writers(REPO_ROOT, scanned), REPO_ROOT
    )
    assert not problems, "\n".join(problems)


# ---------------------------------------------------------------------------------------------
# the guard's own behavior, on fakes


def _tree(tmp_path: Path, files: dict[str, str]) -> Path:
    for relative, text in files.items():
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return tmp_path


def _violations(tmp_path: Path, files: dict[str, str], registry, canonical=("ohlcv_x",)):
    root = _tree(tmp_path, files)
    scanned = [t for t in canonical if not isinstance(registry.get(t), Covered)]
    return registry_violations(canonical, registry, scan_writers(root, scanned), root)


def test_fake_writer_outside_the_registered_writer_fails(tmp_path):
    files = {
        "services/owner.py": 'SQL = "INSERT INTO ohlcv_x (a) VALUES (1)"',
        "scripts/rogue.py": 'conn.execute("DELETE FROM ohlcv_x WHERE a = 1")',
        "scripts/reader.py": 'conn.execute("SELECT * FROM ohlcv_x")',
    }
    registry = {"ohlcv_x": (Writer("services/owner.py"),)}
    assert _violations(tmp_path, files, registry) == [
        "ohlcv_x: scripts/rogue.py writes it outside the registered writers "
        "['services/owner.py'] (single_writer)"
    ]


def test_fake_asyncpg_copy_counts_as_a_write(tmp_path):
    files = {"services/a.py": 'await conn.copy_records_to_table(\n    "ohlcv_x", records=r)'}
    assert _violations(tmp_path, files, {"ohlcv_x": ()}) == [
        "ohlcv_x: services/a.py writes it outside the registered writers (none) (single_writer)"
    ]


def test_fake_two_writers_pass_only_with_disjoint_segments(tmp_path):
    files = {
        "services/a.py": 'SQL = "INSERT INTO ohlcv_x VALUES (1)"',
        "services/b.py": 'SQL = "UPDATE ohlcv_x SET a = 1"',
    }
    unsegmented = {"ohlcv_x": (Writer("services/a.py"), Writer("services/b.py"))}
    assert len(_violations(tmp_path, files, unsegmented)) == 1
    disjoint = {
        "ohlcv_x": (
            Writer("services/a.py", _segment("timeframe", "1d")),
            Writer("services/b.py", _segment("timeframe", "5m", "1m")),
        )
    }
    assert _violations(tmp_path, files, disjoint) == []
    overlapping = {
        "ohlcv_x": (
            Writer("services/a.py", _segment("timeframe", "1d", "5m")),
            Writer("services/b.py", _segment("timeframe", "5m")),
        )
    }
    assert _violations(tmp_path, files, overlapping) == [
        "ohlcv_x: services/a.py and services/b.py overlap on timeframe ['5m']"
    ]
    complement = {
        "ohlcv_x": (
            Writer("services/a.py", None),
            Writer("services/b.py", _segment("timeframe", "5m")),
        )
    }
    assert _violations(tmp_path, files, complement) == []
    temporary = {
        "ohlcv_x": (
            Writer("services/a.py"),
            Writer("services/b.py", reason="TEMPORARY: second writer (retire: 185-99)"),
        )
    }
    assert _violations(tmp_path, files, temporary) == []


def test_fake_canonical_table_missing_from_registry_fails(tmp_path):
    assert _violations(tmp_path, {}, {}, canonical=("ohlcv_x",)) == [
        "ohlcv_x: canonical table with no _REGISTRY entry (register its single writer)"
    ]
    assert _violations(tmp_path, {}, {"ohlcv_gone": ()}, canonical=()) == [
        "ohlcv_gone: registered but no longer created by the migrations; remove the entry"
    ]


def test_fake_registered_writer_that_stopped_writing_is_stale(tmp_path):
    files = {"services/a.py": 'SQL = "SELECT 1 FROM ohlcv_x"'}
    assert _violations(tmp_path, files, {"ohlcv_x": (Writer("services/a.py"),)}) == [
        "ohlcv_x: registered writer services/a.py no longer writes it; remove it"
    ]


def test_fake_covered_entry_needs_its_dedicated_test(tmp_path):
    registry = {"ohlcv_x": Covered("tests/unit/test_ohlcv_x_writer_boundary.py")}
    assert _violations(tmp_path, {}, registry) == [
        "ohlcv_x: dedicated test tests/unit/test_ohlcv_x_writer_boundary.py does not exist"
    ]
    files = {"tests/unit/test_ohlcv_x_writer_boundary.py": "# guards nothing"}
    assert _violations(tmp_path, files, registry) == [
        "ohlcv_x: dedicated test tests/unit/test_ohlcv_x_writer_boundary.py never names it"
    ]
    files = {"tests/unit/test_ohlcv_x_writer_boundary.py": '_TABLE = "ohlcv_x"'}
    assert _violations(tmp_path, files, registry) == []


def test_canonical_table_rule_matches_the_data_layer_names():
    assert _canonical_tables(
        ["ohlcv_load", "bar_source_policy", "market_data_ohlcv", "feature_vectors", "instruments"]
    ) == {"ohlcv_load", "bar_source_policy", "market_data_ohlcv"}
    assert _canonical_tables(["reference_raw", "ticker_event", "issuer"]) == {
        "reference_raw",
        "ticker_event",
    }
