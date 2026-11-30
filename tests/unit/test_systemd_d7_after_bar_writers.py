"""D7 starts only after the bar writers have finished (todo 707).

On 2026-11-28 the Persistent=true catch-up started the Alpaca nightly and D7 in the same second; the
derivations, ordered After= the nightly, waited for it, while D7, unordered, judged 1d names as the
1d derivation rewrote their digests (1,170 transient digest_fresh failures). The fix is ordering in
the unit files; this test holds it. Ordering only: a Requires= or Wants= on a writer would let a
failed writer skip the audit or a manual audit start a writer.
"""

from __future__ import annotations

from pathlib import Path

import pytest

UNIT_DIR = Path(__file__).resolve().parents[2] / "production" / "systemd"
D7 = "indicagent-bar-reconciliation-audit.service"
# Every unit that writes ohlcv_raw, canonical bars or their digests and lineage.
BAR_WRITERS = (
    "indicagent-alpaca-nightly.service",
    "indicagent-bar-derivation-daily.service",
    "indicagent-bar-derivation-grid.service",
    "indicagent-bar-derivation.service",
)


def _directive(unit: str, key: str) -> set[str]:
    """Every value of a [Unit] directive, across repeated lines (systemd accumulates them)."""
    values: set[str] = set()
    section = None
    for line in (UNIT_DIR / unit).read_text().splitlines():
        line = line.strip()
        if line.startswith("["):
            section = line
        elif section == "[Unit]" and line.startswith(f"{key}="):
            values.update(line.split("=", 1)[1].split())
    return values


@pytest.mark.parametrize("writer", BAR_WRITERS)
def test_every_bar_writer_unit_exists(writer: str) -> None:
    assert (UNIT_DIR / writer).is_file(), f"{writer} is gone: update BAR_WRITERS and D7's After="


@pytest.mark.parametrize("writer", BAR_WRITERS)
def test_d7_starts_after_each_bar_writer(writer: str) -> None:
    assert writer in _directive(D7, "After")


@pytest.mark.parametrize("key", ["Requires", "Wants", "BindsTo", "Requisite"])
def test_d7_only_orders_after_the_writers_and_never_depends_on_them(key: str) -> None:
    assert not _directive(D7, key) & set(BAR_WRITERS)


def test_the_derivations_still_start_after_the_nightly() -> None:
    for derivation in BAR_WRITERS[1:3]:
        assert "indicagent-alpaca-nightly.service" in _directive(derivation, "After")


def test_no_other_unit_runs_a_bar_writer_command() -> None:
    """A new unit that runs ops_bar_nightly or bar_derivation must join BAR_WRITERS."""
    commands = ("scripts.ops.bars.ops_bar_nightly", "bar_derivation")
    for unit in UNIT_DIR.glob("*.service"):
        exec_lines = [ln for ln in unit.read_text().splitlines() if ln.startswith("ExecStart=")]
        if any(c in ln for c in commands for ln in exec_lines):
            assert unit.name in BAR_WRITERS, f"{unit.name} writes bars but D7 does not wait for it"
