"""CI guard: docs/foundation/layer-map.md places every table in exactly one layer, with true writers.

The layer map is the pipeline as built, layer by layer (todo 711). It rots silently when a
migration adds a table nobody places, when a table is dropped but its row stays, when one table
is filed under two layers, or when a writer is added or removed and the page still names the old
set. Each layer is a `## ` section; a table row is a markdown table line whose first cell is a
backticked name and whose second cell lists the writer modules in backticks ("no writer" when
none). For the data-layer tables the writer set must equal test_single_writer_registry.py's
registry (the scanned truth); the module paths of every row are checked to exist by
test_no_dangling_references.py, which scans docs/foundation.

CI-clean: filesystem only.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass

from tests.unit._migration_catalog import REPO_ROOT, migration_catalog
from tests.unit.test_single_writer_registry import _REGISTRY, Covered

LAYER_MAP = REPO_ROOT / "docs" / "foundation" / "layer-map.md"
_ROW = re.compile(r"^\|\s*`([a-z0-9_]+)`\s*\|([^|]*)\|")
_MODULE = re.compile(r"`([A-Za-z0-9_./-]+\.(?:py|sh|sql))`")
# Tables built outside the migration DDL the catalog parses, placed on the page all the same.
_OUTSIDE_CATALOG = frozenset({"feature_vectors"})


@dataclass(frozen=True)
class _Row:
    layer: str
    writers: frozenset[str]


def _rows() -> dict[str, list[_Row]]:
    rows: dict[str, list[_Row]] = defaultdict(list)
    layer = None
    for line in LAYER_MAP.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            layer = line[3:].strip()
        elif layer and (match := _ROW.match(line)):
            writers = frozenset(_MODULE.findall(match.group(2)))
            rows[match.group(1)].append(_Row(layer, writers))
    return rows


def test_every_table_is_placed_in_exactly_one_layer():
    tables, _ = migration_catalog()
    assert len(tables) >= 60, f"migration catalog parsed only {len(tables)} tables"
    rows = _rows()
    missing = sorted((tables | _OUTSIDE_CATALOG) - rows.keys())
    doubled = {name: [r.layer for r in found] for name, found in rows.items() if len(found) > 1}
    assert not missing, f"tables with no layer in {LAYER_MAP.name}: {missing}"
    assert not doubled, f"tables placed in more than one layer: {doubled}"


def test_the_map_names_no_table_the_migrations_do_not_create():
    tables, _ = migration_catalog()
    stale = sorted(set(_rows()) - tables - _OUTSIDE_CATALOG)
    assert not stale, f"{LAYER_MAP.name} places tables no migration creates: {stale}"


def test_data_layer_writers_match_the_single_writer_registry():
    rows = _rows()
    checked = 0
    wrong = {}
    for table, entry in _REGISTRY.items():
        if isinstance(entry, Covered) or table not in rows:
            continue
        checked += 1
        registered = frozenset(writer.module for writer in entry)
        if rows[table][0].writers != registered:
            wrong[table] = {"page": sorted(rows[table][0].writers), "registry": sorted(registered)}
    assert checked >= 15, f"only {checked} registry tables compared; the parse or registry moved"
    assert not wrong, f"{LAYER_MAP.name} writers differ from the single-writer registry: {wrong}"
