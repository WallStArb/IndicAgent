"""D7 starts only after the units that write its inputs have finished (todo 707): the bar writers and
the Yahoo dividend writer.

On 2026-11-28 the Persistent=true catch-up started the Alpaca nightly and D7 in the same second; the
derivations, ordered After= the nightly, waited for it, while D7, unordered, judged 1d names as the
1d derivation rewrote their digests (1,170 transient digest_fresh failures). The fix is ordering in
the unit files; this test holds it. Ordering only: a Requires= or Wants= on a writer would let a
failed writer skip the audit or a manual audit start a writer.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

UNIT_DIR = Path(__file__).resolve().parents[2] / "production" / "systemd"
D7 = "indicagent-bar-reconciliation-audit.service"
# Every unit that writes ohlcv_raw, canonical bars or their digests and lineage, and the other inputs D7 reads
# (the Yahoo dividend events behind its explained dates). The dormant streaming units (bar-aggregator and
# bar-replay publish to Kafka) and the disabled bar-auditor write none of these.
BAR_WRITERS = (
    "indicagent-alpaca-nightly.service",
    "indicagent-massive-nightly.service",
    "indicagent-bar-derivation-daily.service",
    "indicagent-bar-derivation-grid.service",
    "indicagent-bar-derivation.service",
    "indicagent-split-hold.service",  # writes the 5m split holds D7 reports
)
D7_INPUTS = (*BAR_WRITERS, "indicagent-dividend-event-writer@yahoo.service")
# A command that writes bars: any scripts/ops/bars nightly (a vendor leaf through the load engine) or the derivation.
_WRITER_COMMAND = re.compile(r"scripts\.ops\.bars\.ops_\w*nightly|bar_derivation")


def _directive(unit: str, key: str) -> set[str]:
    """Every value of a [Unit] directive, across repeated lines (systemd accumulates them, and an
    empty assignment resets the list). A template instance reads its template's file."""
    name = re.sub(r"@[^.]+\.", "@.", unit)
    values: set[str] = set()
    section = None
    text = (UNIT_DIR / name).read_text().replace("\\\n", " ")  # backslash continuation lines
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("["):
            section = line
        elif section == "[Unit]" and line.startswith(f"{key}="):
            value = line.split("=", 1)[1].split()
            values = values | set(value) if value else set()
    return values


@pytest.mark.parametrize("unit", D7_INPUTS)
def test_every_input_unit_exists_and_is_a_oneshot(unit: str) -> None:
    """After= holds D7 while a writer runs only because a oneshot's start job lasts until it exits."""
    text = (UNIT_DIR / re.sub(r"@[^.]+\.", "@.", unit)).read_text()
    assert re.search(r"^Type=oneshot$", text, re.MULTILINE), f"{unit}: not a oneshot, or gone"


@pytest.mark.parametrize("unit", D7_INPUTS)
def test_d7_starts_after_each_input_unit(unit: str) -> None:
    assert unit in _directive(D7, "After")


@pytest.mark.parametrize("key", ["Requires", "Wants", "BindsTo", "Requisite"])
def test_d7_only_orders_after_its_inputs_and_never_depends_on_them(key: str) -> None:
    assert not _directive(D7, key) & set(D7_INPUTS)


def test_the_derivations_still_start_after_the_nightly() -> None:
    for derivation in (
        "indicagent-bar-derivation-daily.service",
        "indicagent-bar-derivation-grid.service",
    ):
        assert "indicagent-alpaca-nightly.service" in _directive(derivation, "After")


def test_the_daily_derivation_runs_after_the_massive_load() -> None:
    """Todo 650: the vendor posts a day's file the next day, loaded at 12:00 UTC."""
    unit = "indicagent-bar-derivation-daily"
    assert "indicagent-massive-nightly.service" in _directive(f"{unit}.service", "After")
    timer = (UNIT_DIR / f"{unit}.timer").read_text()
    assert re.search(r"^OnCalendar=\*-\*-\* 12:30:00 UTC$", timer, re.MULTILINE)


def test_no_audit_start_precedes_the_daily_derivation() -> None:
    """A verdict older than a derivation reads as stale (verdict_gate), and an audit that runs
    across one fails digest checks falsely."""

    def starts(name: str) -> list[tuple[int, int]]:
        found = re.findall(
            r"^OnCalendar=\*-\*-\* ([\d,]+):(\d\d):00 UTC$",
            (UNIT_DIR / f"{name}.timer").read_text(),
            re.MULTILINE,
        )
        return [(int(hour), int(minute)) for hours, minute in found for hour in hours.split(",")]

    [derivation] = starts("indicagent-bar-derivation-daily")
    audits = starts("indicagent-bar-reconciliation-audit")
    assert audits and min(audits) > derivation


def test_no_other_unit_runs_a_bar_writer_command() -> None:
    """A new unit that runs a bars nightly or the derivation must join BAR_WRITERS."""
    for unit in UNIT_DIR.glob("*.service"):
        exec_lines = [ln for ln in unit.read_text().splitlines() if ln.startswith("ExecStart=")]
        if any(_WRITER_COMMAND.search(ln) for ln in exec_lines):
            assert unit.name in BAR_WRITERS, f"{unit.name} writes bars but D7 does not wait for it"


def test_the_writer_pattern_matches_every_listed_writer() -> None:
    for unit in BAR_WRITERS:
        assert _WRITER_COMMAND.search((UNIT_DIR / unit).read_text()), unit
